"""
Leaving (migration 025): what has to happen when someone's contract ends.

The end date in staff_profiles is their last day. 30 days before it a checklist starts by itself, and
when the day is over their access to the staff area ends (staff_login_service.end_access). HR changes
the last day, here or in the directory: later or none stops the checklist, and gives the access back
if it was VOCHE that ended it.

Who does which step:

  person  writes the handover, moves their files and answers the exit survey
  lead    checks the handover
  hr      makes the certificate, and finds someone for the departments, projects and people they leave behind.
          HR can also tick everyone's steps, also when one isn't needed
  it      removes them from Slack and Google Drive. VOCHE can't do that by itself
  voche   ends their access

The person, their lead, HR and management see the checklist and the handover. Only the person and HR see
the exit survey. The IT department sees who has left and only its own steps, because the end of a
contract is not theirs to know before that. Everyone sees the alumni who agreed to it.
"""
import asyncio
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import asyncpg
from fastapi import HTTPException

from app.services import staff_service as area
from app.services.certificate_pdf import certificate_pdf
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff
from app.services.staff_task_service import ENDS_WHEN_DONE, _today

NOTICE = timedelta(days=30)
A_WEEK = timedelta(days=7)  # a step waits for someone from a week before it is due
AT_LEAST = timedelta(days=3)  # to do a step in, also when HR only hears of it on the last day
SURVEY = ("reason", "rating", "went_well", "could_be_better")

# step: who does it, when it is due counted from the last day, title, details
STEPS = {
    "handover": ("person", -7, "Write the handover", "Where the work stands, who takes it over, and where the files are."),
    "files": ("person", -3, "Move the files to the shared Google Drive", "Nothing the team still needs should only be in a personal account."),
    "handover_checked": ("lead", -1, "Check the handover", "Read it, talk it through, and confirm the tasks that are done: the certificate lists the confirmed work."),
    "successor": ("hr", 0, "Choose who takes over", None),
    "survey": ("person", 0, "Answer the exit survey", "Four short questions. Only HR reads the answers."),
    "certificate": ("hr", 0, "Make the certificate", "It says what the work was, and lists the deliverables that are confirmed."),
    "access": ("voche", 1, "End the access to the staff area", "VOCHE does this by itself when the last day is over."),
    "slack": ("it", 2, "Remove the Slack account", None),
    "drive": ("it", 2, "Remove the access to the shared Google Drive", None),
}
# Done by doing it, not by ticking. HR can tick the first three when they aren't needed
BY_DOING = {"handover": "Write the handover first, then this step is done.", "survey": "Answer the questions first, then this step is done.",
            "certificate": "Only HR can say that no certificate is needed.", "successor": "This step is done once someone else is chosen for all of them.",
            "access": "VOCHE does this by itself when the last day is over."}
WHO_TICKS = {"person": "Only the person and HR can tick this step.", "lead": "Only the person's lead and HR can tick this step.",
             "it": "Only the IT department and HR can tick this step."}
NO_HANDOVER_YET = "There is no handover to check yet."

# $1 sees everyone, $2 my address, $3 the IT department
_LEAVING = f"""
    SELECT l.staff_id, l.started_at, s.full_name, s.email, s.is_active, COALESCE(o.short_name, o.org_name) AS body_name, o.org_name AS body_full_name,
           d.name AS department_name, p.job_title, p.contract_type, p.start_date, p.end_date AS last_day,
           COALESCE(boss.full_name, lead.full_name) AS lead_name, COALESCE(boss.email, lead.email) AS lead_email, hr.email AS hr_email,
           l.handover, l.handover_at, l.survey, l.survey_at, l.show_as_alumni, l.contact, l.certificate_at, maker.full_name AS certificate_by_name,
           CASE WHEN NOT s.is_active THEN COALESCE(l.access_ended_at, s.updated_at) END AS access_at,
           EXISTS (SELECT 1 FROM staff_access x WHERE x.email = s.email AND x.is_active AND x.id <> s.id) AS works_elsewhere,
           ARRAY(SELECT x.name FROM staff_departments x WHERE s.id IN (x.lead_id, x.hr_id) ORDER BY LOWER(x.name)) AS departments,
           ARRAY(SELECT x.title FROM staff_projects x JOIN staff_project_people w ON w.project_id = x.id AND w.staff_id = s.id AND w.leads
                 WHERE x.stage NOT IN ('finished', 'stopped') AND NOT EXISTS (
                       SELECT 1 FROM staff_project_people other JOIN staff_access a ON a.id = other.staff_id AND a.is_active
                       WHERE other.project_id = x.id AND other.leads AND a.id <> s.id) ORDER BY LOWER(x.title)) AS projects,
           (SELECT COUNT(*) FROM staff_profiles r JOIN staff_access a ON a.id = r.staff_id AND a.is_active WHERE r.reports_to = s.id) AS reports
    FROM staff_leaving l
    JOIN staff_access s ON s.id = l.staff_id
    {WORKPLACE}
    LEFT JOIN staff_access maker ON maker.id = l.certificate_by
    WHERE l.stopped_at IS NULL AND ($1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2 OR ($3 AND NOT s.is_active))
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


async def catch_up(conn) -> None:
    """Start and stop the checklists. Called whenever someone looks, like the onboarding."""
    from_then = datetime.now(timezone.utc).date() + NOTICE
    await conn.execute(
        "UPDATE staff_leaving l SET stopped_at = NOW() FROM staff_profiles p "
        "WHERE p.staff_id = l.staff_id AND l.stopped_at IS NULL AND (p.end_date IS NULL OR p.end_date > $1)", from_then)
    # What someone wrote when they thought they would leave is of no use to anyone by then
    await conn.execute("DELETE FROM staff_leaving WHERE stopped_at < NOW() - INTERVAL '30 days'")
    await conn.execute(
        "INSERT INTO staff_leaving (staff_id) SELECT staff_id FROM staff_profiles WHERE end_date <= $1 ORDER BY staff_id "
        "ON CONFLICT (staff_id) DO UPDATE SET stopped_at = NULL, started_at = NOW() WHERE staff_leaving.stopped_at IS NOT NULL", from_then)


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _left_behind(row) -> Optional[str]:
    """The departments, projects and people that need someone else."""
    parts = [f"the {what}{'s' if len(row[f'{what}s']) > 1 else ''} {', '.join(row[f'{what}s'])}" for what in ("department", "project") if row[f"{what}s"]]
    if row["reports"]:
        parts.append(f"{'1 person who reports' if row['reports'] == 1 else str(row['reports']) + ' people who report'} to {row['full_name']}")
    return f"Someone else is needed for {', '.join(parts[:-1])}{' and ' if parts[1:] else ''}{parts[-1]}." if parts else None


def _due(row, days: int) -> date:
    due, started = row["last_day"] + timedelta(days=days), row["started_at"].date()
    if due >= started + AT_LEAST:
        return due
    in_time = days <= 0 and started <= row["last_day"]  # what has to be done before they go
    return min(started + AT_LEAST, row["last_day"]) if in_time else started + AT_LEAST


def _steps(row, ticks: Dict[str, Any], staff: Staff, *, mine: bool, leads: bool, only_it: bool) -> List[Dict[str, Any]]:
    """In the order in which they are due."""
    me, now_on = own_address(staff), datetime.now(timezone.utc).date() + A_WEEK
    for_hr = staff.hr and not mine and row["hr_email"] in (None, me, row["email"])
    left_behind = _left_behind(row)
    can_check = row["handover_at"] or "handover" in ticks or not row["is_active"]
    seen = {"handover": row["handover_at"], "survey": row["survey_at"], "certificate": row["certificate_at"], "access": row["access_at"]}
    steps = []
    for key, (by, days, title, details) in STEPS.items():
        if (only_it and by not in ("it", "voche")) or (by == "it" and row["works_elsewhere"]) or (key == "successor" and not left_behind):
            continue
        tick = ticks.get(key)
        done_at = seen.get(key) or (tick and tick["done_at"])
        due = _due(row, days)
        may = key not in ("successor", "access") and (
            staff.hr or (key not in BY_DOING and ((by == "person" and mine) or (by == "lead" and leads and can_check) or (by == "it" and staff.superadmin))))
        my_step = (by == "person" and mine) or (by == "lead" and leads and can_check) \
            or (by == "it" and staff.superadmin and not row["is_active"]) or (for_hr and (by == "hr" or (by == "lead" and not row["lead_email"])))
        steps.append({
            "key": key, "by": by, "title": title, "details": left_behind if key == "successor" else details,
            "due_date": due, "overdue": not done_at and due < _today(), "done_at": done_at,
            "done_by_name": None if seen.get(key) or not tick else tick["full_name"] or "the IT department",
            "can_tick": may and not done_at, "can_untick": may and not seen.get(key) and tick is not None,
            "my_turn": bool(my_step) and not done_at and due <= now_on,
        })
    return steps


async def overview(conn, staff: Staff) -> List[Dict[str, Any]]:
    """Me, the people I lead, everyone for HR and management, and those who have left for the IT department. By last day."""
    await catch_up(conn)
    me = own_address(staff)
    rows = await conn.fetch(f"{_LEAVING} ORDER BY p.end_date, LOWER(s.full_name), s.id", staff.sees_records, me, staff.superadmin)
    ids = [row["staff_id"] for row in rows]
    ticks, work = defaultdict(dict), defaultdict(list)
    for tick in await conn.fetch("SELECT t.*, a.full_name FROM staff_leaving_ticks t LEFT JOIN staff_access a ON a.id = t.done_by "
                                 "WHERE t.staff_id = ANY($1::uuid[])", ids):
        ticks[tick["staff_id"]][tick["step"]] = tick
    for task in await conn.fetch("SELECT id, staff_id, kind, title, due_date, status FROM staff_tasks WHERE staff_id = ANY($1::uuid[]) "
                                 "AND NOT (kind = ANY($2::text[]) AND status = 'done') ORDER BY due_date, created_at, number, id", ids, list(ENDS_WHEN_DONE)):
        work[task["staff_id"]].append(task)

    people = []
    for row in rows:
        mine, leads = me is not None and row["email"] == me, me is not None and row["lead_email"] == me
        only_it = not (mine or leads or staff.sees_records)
        steps = _steps(row, ticks[row["staff_id"]], staff, mine=mine, leads=leads, only_it=only_it)
        person = {
            **{name: row[name] for name in ("staff_id", "full_name", "body_name", "department_name", "job_title", "last_day")},
            "email": row["email"] if staff.sees_all or mine or leads else None,
            "is_mine": mine, "is_lead": leads, "has_left": not row["is_active"], "steps": steps,
            "status": "finished" if all(step["done_at"] for step in steps) else "late" if any(step["overdue"] for step in steps) else "in_progress",
            "handover": None, "survey": None, "open_tasks": [], "delivered": [], "has_certificate": False,
            "can_set_last_day": staff.hr, "can_make_certificate": staff.hr and not mine,
        }
        if not only_it:
            theirs = work[row["staff_id"]]
            person.update(
                {name: row[name] for name in ("lead_name", "contract_type", "start_date", "handover", "handover_at", "certificate_at", "certificate_by_name")},
                open_tasks=[dict(task) for task in theirs if task["status"] != "confirmed"],
                delivered=[task["title"] for task in theirs if task["kind"] == "deliverable" and task["status"] == "confirmed"],
                has_certificate=row["certificate_at"] is not None and (mine or staff.sees_records),
            )
        if mine or staff.hr:
            person.update(survey=json.loads(row["survey"]) if row["survey"] else None, show_as_alumni=row["show_as_alumni"], contact=row["contact"])
        people.append(person)
    return people


async def for_me(conn, staff: Staff) -> Dict[str, Any]:
    """What the menu needs: is there anything to see, do I leave myself, and how many steps wait for me."""
    seen = await overview(conn, staff)
    return {
        "sees_leaving": bool(seen) or staff.sees_records,
        "leaving_myself": any(person["is_mine"] for person in seen),
        "leaving_waiting": sum(step["my_turn"] for person in seen for step in person["steps"]),
    }


async def leaving(conn, staff: Staff) -> Dict[str, Any]:
    """With the others on the staff list, for HR to say that one of them leaves."""
    people = await overview(conn, staff)
    others = []
    if staff.hr:
        others = await conn.fetch(
            f"SELECT s.id AS staff_id, s.full_name, COALESCE(o.short_name, o.org_name) AS body_name, p.end_date AS last_day, s.is_active "
            f"FROM staff_access s {WORKPLACE} WHERE NOT s.id = ANY($1::uuid[]) ORDER BY LOWER(s.full_name), s.id",
            [person["staff_id"] for person in people])
    return {"people": people, "others": [dict(row) for row in others]}


async def _person(conn, staff: Staff, staff_id: str) -> Dict[str, Any]:
    found = next((person for person in await overview(conn, staff) if str(person["staff_id"]) == staff_id), None)
    if not found:
        raise _refuse(404, "This person is not leaving any more, or it is not yours to see.")
    return found


async def _lock(conn, staff_id: str) -> None:
    await conn.execute("SELECT 1 FROM staff_leaving WHERE staff_id = $1 FOR UPDATE", staff_id)


async def _me(conn, staff: Staff) -> Optional[Any]:
    """My entry on the staff list. A VOCHE admin with their own account has none."""
    return await conn.fetchval("SELECT id FROM staff_access WHERE email = $1 AND is_active ORDER BY created_at LIMIT 1", own_address(staff))


# ----------------------------------------------------------------------
# The steps
# ----------------------------------------------------------------------
async def tick(conn, staff: Staff, staff_id: str, key: str, done: bool) -> Dict[str, Any]:
    async with conn.transaction():
        await _lock(conn, staff_id)
        person = await _person(conn, staff, staff_id)
        step = next((step for step in person["steps"] if step["key"] == key), None)
        if not step:
            raise _refuse(404, "This step is not on the checklist any more. Load the page again.")
        if done == (step["done_at"] is not None):
            return person  # someone else was first
        if not step["can_tick" if done else "can_untick"]:
            raise _refuse(403, BY_DOING.get(key) or (NO_HANDOVER_YET if step["by"] == "lead" and person["is_lead"] else WHO_TICKS[step["by"]]))
        if done:
            await conn.execute("INSERT INTO staff_leaving_ticks (staff_id, step, done_by) VALUES ($1, $2, $3)", staff_id, key, await _me(conn, staff))
        else:
            await conn.execute("DELETE FROM staff_leaving_ticks WHERE staff_id = $1 AND step = $2", staff_id, key)
        return await _person(conn, staff, staff_id)


async def _mine(conn, staff: Staff, staff_id: str) -> Dict[str, Any]:
    person = await _person(conn, staff, staff_id)
    if not person["is_mine"]:
        raise _refuse(403, "Only the person who leaves can write this.")
    return person


async def write_handover(conn, staff: Staff, staff_id: str, text: str) -> Dict[str, Any]:
    """It can still change until their last day. Their lead then has to check it again."""
    async with conn.transaction():
        await _lock(conn, staff_id)
        person = await _mine(conn, staff, staff_id)
        if text != person["handover"]:
            await conn.execute("UPDATE staff_leaving SET handover = $2, handover_at = NOW() WHERE staff_id = $1", staff_id, text)
            await conn.execute("DELETE FROM staff_leaving_ticks WHERE staff_id = $1 AND step IN ('handover', 'handover_checked')", staff_id)
        return await _person(conn, staff, staff_id)


async def answer_survey(conn, staff: Staff, staff_id: str, answers: Dict[str, Any]) -> Dict[str, Any]:
    async with conn.transaction():
        await _lock(conn, staff_id)
        await _mine(conn, staff, staff_id)
        await conn.execute("UPDATE staff_leaving SET survey = $2, survey_at = NOW() WHERE staff_id = $1",
                           staff_id, json.dumps({name: answers[name] for name in SURVEY}))
        await conn.execute("DELETE FROM staff_leaving_ticks WHERE staff_id = $1 AND step = 'survey'", staff_id)
        return await _person(conn, staff, staff_id)


async def set_alumni(conn, staff: Staff, staff_id: str, *, show_as_alumni: bool, contact: Optional[str]) -> Dict[str, Any]:
    """The person decides. HR can change it when they ask for it later, when they can't sign in any more."""
    person = await _person(conn, staff, staff_id)
    if not (person["is_mine"] or staff.hr):
        raise _refuse(403, "Only the person and HR can change this.")
    await conn.execute("UPDATE staff_leaving SET show_as_alumni = $2, contact = $3 WHERE staff_id = $1", staff_id, show_as_alumni, contact)
    if not person["is_mine"] and show_as_alumni != person["show_as_alumni"]:
        await area.log(conn, staff, "staff.alumni_changed", {"body": person["body_name"] or "All bodies", "shown": show_as_alumni},
                       target_type="staff_access", target_id=staff_id)
    return await _person(conn, staff, staff_id)


async def set_last_day(conn, staff: Staff, staff_id: str, last_day: Optional[date]) -> Dict[str, Any]:
    """HR: someone leaves, leaves later, or stays after all (no last day). Also for someone who has already left."""
    if not staff.hr:
        raise _refuse(403, "Only HR can change someone's last day.")
    async with conn.transaction():
        person = await conn.fetchrow(
            f"SELECT s.id, COALESCE(o.short_name, o.org_name) AS body_name, p.end_date FROM staff_access s {WORKPLACE} WHERE s.id = $1 FOR UPDATE OF s", staff_id)
        if not person:
            raise _refuse(404, "This person is not on the staff list.")
        about = {"target_type": "staff_access", "target_id": staff_id}
        where = {"body": person["body_name"] or "All bodies"}
        if last_day != person["end_date"]:
            try:
                async with conn.transaction():
                    await conn.execute("INSERT INTO staff_profiles (staff_id, end_date) VALUES ($1, $2) "
                                       "ON CONFLICT (staff_id) DO UPDATE SET end_date = EXCLUDED.end_date, updated_at = NOW()", staff_id, last_day)
            except asyncpg.CheckViolationError:
                raise _refuse(400, "The last day can't be before the start date.")
            await area.log(conn, staff, "staff.details_changed", {**where, "fields": ["end_date"]}, **about)
        if last_day is None or last_day >= _today():
            # Only what VOCHE ended itself: someone whom the IT department switched off stays off
            back = await conn.fetchval("UPDATE staff_leaving SET access_ended_at = NULL WHERE staff_id = $1 AND access_ended_at IS NOT NULL RETURNING staff_id", staff_id)
            if back:
                await conn.execute("UPDATE staff_access SET is_active = TRUE, updated_at = NOW() WHERE id = $1", staff_id)
                await area.log(conn, staff, "staff.access_given_back", where, **about)
    return await leaving(conn, staff)


# ----------------------------------------------------------------------
# The certificate
# ----------------------------------------------------------------------
async def make_certificate(conn, staff: Staff, staff_id: str, *, job_title: str, start_date: date) -> Dict[str, Any]:
    """HR makes it, and again when something on it has changed. It lists the deliverables that are confirmed now.
    The job title and start date are kept: the directory no longer shows someone who has left."""
    if not staff.hr:
        raise _refuse(403, "Only HR can make a certificate.")
    async with conn.transaction():
        await _lock(conn, staff_id)
        person = await _person(conn, staff, staff_id)
        if person["is_mine"]:
            raise _refuse(403, "Someone else from HR has to make your certificate.")
        if start_date > person["last_day"]:
            raise _refuse(400, "The start date can't be after the last day.")
        about = {"target_type": "staff_access", "target_id": staff_id}
        where = {"body": person["body_name"] or "All bodies"}
        details = {"job_title": job_title, "start_date": start_date}
        changed = sorted(name for name, value in details.items() if value != person[name])
        if changed:
            await conn.execute("UPDATE staff_profiles SET job_title = $2, start_date = $3, updated_at = NOW() WHERE staff_id = $1",
                               staff_id, job_title, start_date)
            await area.log(conn, staff, "staff.details_changed", {**where, "fields": changed}, **about)
        now = datetime.now(timezone.utc)
        body_full_name = await conn.fetchval(
            f"SELECT o.org_name FROM staff_access s {WORKPLACE} WHERE s.id = $1", staff_id)
        document = await asyncio.to_thread(certificate_pdf, {**person, **details, "body_full_name": body_full_name},
                                           delivered=person["delivered"], made_by=staff.full_name, made_at=now)
        await conn.execute("UPDATE staff_leaving SET certificate = $2, certificate_at = $3, certificate_by = $4 WHERE staff_id = $1",
                           staff_id, document, now, await _me(conn, staff))
        await conn.execute("DELETE FROM staff_leaving_ticks WHERE staff_id = $1 AND step = 'certificate'", staff_id)
        await area.log(conn, staff, "staff.certificate_made", where, **about)
        return await _person(conn, staff, staff_id)


async def certificate(conn, staff: Staff, staff_id: str) -> tuple[str, bytes]:
    person = await _person(conn, staff, staff_id)
    if not person["has_certificate"]:
        raise _refuse(404, "There is no certificate yet, or it is not yours to see.")
    return (f"Certificate - {person['full_name']}.pdf",
            await conn.fetchval("SELECT certificate FROM staff_leaving WHERE staff_id = $1", staff_id))


# ----------------------------------------------------------------------
# Alumni
# ----------------------------------------------------------------------
async def alumni(conn, staff: Staff) -> List[Dict[str, Any]]:
    """Who has left. HR and management see everyone, others who agreed to be found, of their own bodies. The last to leave first."""
    await catch_up(conn)
    rows = await conn.fetch(
        f"""
        SELECT s.id AS staff_id, s.full_name, p.job_title, COALESCE(o.short_name, o.org_name) AS body_name, d.name AS department_name,
               LEAST(p.end_date, s.updated_at::date) AS left_on, l.show_as_alumni, l.contact
        FROM staff_leaving l
        JOIN staff_access s ON s.id = l.staff_id AND NOT s.is_active
        {WORKPLACE}
        WHERE l.stopped_at IS NULL AND ($1 OR (l.show_as_alumni AND ($2 OR o.org_id = ANY($3::uuid[]))))
          AND NOT EXISTS (SELECT 1 FROM staff_access x WHERE x.email = s.email AND x.is_active)
        ORDER BY left_on DESC, LOWER(s.full_name), s.id
        """, staff.sees_records, staff.sees_all, list(staff.bodies))
    return [dict(row) for row in rows]
