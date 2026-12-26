"""
Onboarding checklists (migration 024): what a new colleague goes through in their first weeks.

HR and the IT department write the steps, for everyone or only for one body, department or role.
A checklist is not a copy: it is the steps that fit the person now, so a step that is added or
changed reaches everyone who is still busy. Once finished, only what they ticked stays on it.

It starts by itself for those who start soon or started in the last 30 days. HR can start it for
others, and remove it. Who ticks a step:

  person     the new colleague
  lead       their lead
  hr         HR
  signed_in  VOCHE: they have chosen a password
  details    VOCHE: their location, working days and skills are filled in
  agreement  VOCHE: their goals and learning agreement is approved. Management doesn't need one

HR can tick every step. The person, their lead, HR and management see the checklist, and the IT
department only sees the steps.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff
from app.services.staff_task_service import _today

RECENTLY = timedelta(days=30)
WHO_TICKS = {
    "person": "Only the person and HR can tick this step.",
    "lead": "Only the person's lead and HR can tick this step.",
    "hr": "Only HR can tick this step.",
}

# A step for someone in staff_access s
_FITS = """
    step.removed_at IS NULL
    AND (step.org_id IS NULL OR step.org_id = COALESCE(s.org_id, d.org_id))
    AND (step.department_id IS NULL OR step.department_id = d.id)
    AND (step.role IS NULL OR step.role = s.role)
    AND NOT (step.ticked_by = 'agreement' AND s.role = 'management')
"""
# Every step on every checklist, ticked or not
_CHECKLISTS = f"""
    FROM staff_onboarding c
    JOIN staff_access s ON s.id = c.staff_id AND s.is_active
    {WORKPLACE}
    CROSS JOIN staff_onboarding_steps step
    LEFT JOIN staff_onboarding_ticks tick ON tick.staff_id = s.id AND tick.step_id = step.id
    WHERE c.is_active AND (tick.step_id IS NOT NULL OR (c.finished_at IS NULL AND {_FITS}))
"""
# In the order in which they are due
_ORDER = "step.days, LOWER(step.title), step.id"
_STEP = f"""
    SELECT step.id, step.title, step.details, step.link, step.days, step.org_id, step.department_id, step.role, step.ticked_by,
           COALESCE(o.short_name, o.org_name) AS body_name, d.name AS department_name
    FROM staff_onboarding_steps step
    LEFT JOIN organizations o ON o.org_id = step.org_id
    LEFT JOIN staff_departments d ON d.id = step.department_id
    WHERE step.removed_at IS NULL
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


async def catch_up(conn) -> None:
    """Start, tick and finish what VOCHE does by itself. Called whenever someone looks, so nothing else has to think of it."""
    today = datetime.now(timezone.utc).date()
    await conn.execute(
        f"INSERT INTO staff_onboarding (staff_id) SELECT s.id FROM staff_access s {WORKPLACE} "
        f"WHERE s.is_active AND p.start_date >= $1 AND EXISTS (SELECT 1 FROM staff_onboarding_steps step WHERE {_FITS}) "
        "ORDER BY s.id ON CONFLICT DO NOTHING", today - RECENTLY)
    await conn.execute(
        f"""
        INSERT INTO staff_onboarding_ticks (staff_id, step_id)
        SELECT s.id, step.id {_CHECKLISTS} AND tick.step_id IS NULL AND CASE step.ticked_by
            WHEN 'signed_in' THEN EXISTS (SELECT 1 FROM staff_logins l WHERE l.email = s.email AND l.password_hash IS NOT NULL)
            WHEN 'details' THEN p.location IS NOT NULL AND p.working_days IS NOT NULL AND CARDINALITY(p.skills) > 0
            WHEN 'agreement' THEN EXISTS (SELECT 1 FROM staff_agreements a WHERE a.staff_id = s.id AND a.status = 'approved')
            ELSE FALSE END
        ORDER BY s.id, step.id ON CONFLICT DO NOTHING
        """)
    await conn.execute(
        f"""
        UPDATE staff_onboarding SET finished_at = NOW()
        WHERE finished_at IS NULL AND is_active
          AND staff_id IN (SELECT s.id {_CHECKLISTS}) AND staff_id NOT IN (SELECT s.id {_CHECKLISTS} AND tick.step_id IS NULL)
        """)


# ----------------------------------------------------------------------
# The checklists
# ----------------------------------------------------------------------
def _step(row, staff: Staff, *, mine: bool, leads: bool, for_hr: bool, starts_on, today) -> Dict[str, Any]:
    by, done = row["ticked_by"], row["done_at"] is not None
    due = starts_on + timedelta(days=row["days"])
    may = staff.hr or (by == "person" and mine) or (by == "lead" and leads)
    # The agreement has a number of its own, on its own tab
    waits_for_me = (mine and by in ("person", "details")) or (by == "lead" and leads) \
        or (for_hr and not mine and (by == "hr" or (by == "lead" and not row["lead_email"])))
    return {
        **{name: row[name] for name in ("id", "title", "details", "link", "ticked_by", "done_at", "done_by_name")},
        "due_date": due, "overdue": not done and due < _today(),
        "can_tick": may and not done, "can_untick": may and done and row["done_by"] is not None,
        "my_turn": waits_for_me and not done and starts_on <= today,
    }


async def overview(conn, staff: Staff) -> List[Dict[str, Any]]:
    """My own checklist, those of the people I lead, and everyone's for HR and management."""
    await catch_up(conn)
    me, today = own_address(staff), datetime.now(timezone.utc).date()
    rows = await conn.fetch(
        f"""
        SELECT s.id AS staff_id, s.full_name, s.email, COALESCE(o.short_name, o.org_name) AS body_name, d.name AS department_name,
               p.job_title, p.start_date, COALESCE(boss.full_name, lead.full_name) AS lead_name,
               COALESCE(boss.email, lead.email) AS lead_email, hr.email AS hr_email, c.started_at, c.finished_at,
               step.id, step.title, step.details, step.link, step.days, step.ticked_by, tick.done_at, tick.done_by,
               (SELECT a.full_name FROM staff_access a WHERE a.id = tick.done_by) AS done_by_name
        {_CHECKLISTS} AND ($1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2)
        ORDER BY LOWER(s.full_name), s.id, {_ORDER}
        """, staff.sees_records, me)
    found: Dict[Any, Dict[str, Any]] = {}
    for row in rows:
        mine, leads = row["email"] == me, row["lead_email"] == me
        begun = row["started_at"].date()
        # From the start date, but for someone who has been here for long from the day they got the checklist
        starts_on = row["start_date"] if row["start_date"] and row["start_date"] >= begun - RECENTLY else begun
        person = found.setdefault(row["staff_id"], {
            **{name: row[name] for name in ("staff_id", "full_name", "body_name", "department_name", "job_title", "lead_name", "finished_at")},
            "is_mine": mine, "is_lead": leads, "starts_on": starts_on, "steps": [],
        })
        person["steps"].append(_step(row, staff, mine=mine, leads=leads, starts_on=starts_on, today=today,
                                     for_hr=staff.hr and row["hr_email"] in (None, me, row["email"])))
    for person in found.values():
        late = any(step["overdue"] for step in person["steps"])
        person["status"] = "finished" if person["finished_at"] else "late" if late else "in_progress"
    return list(found.values())


async def for_me(conn, staff: Staff) -> Dict[str, Any]:
    """What the menu needs: is there anything to see, am I still busy with my own, and how many steps wait for me."""
    seen = await overview(conn, staff)
    return {
        "sees_onboarding": bool(seen) or staff.sees_records or staff.runs_all,
        "onboarding_open": any(person["is_mine"] and not person["finished_at"] for person in seen),
        "onboarding_waiting": sum(step["my_turn"] for person in seen for step in person["steps"]),
    }


async def checklists(conn, staff: Staff) -> Dict[str, Any]:
    """With the people who have none, for HR to start one."""
    people = await overview(conn, staff)
    without = []
    if staff.hr:
        without = await conn.fetch(
            f"SELECT s.id AS staff_id, s.full_name, COALESCE(o.short_name, o.org_name) AS body_name FROM staff_access s {WORKPLACE} "
            "WHERE s.is_active AND NOT EXISTS (SELECT 1 FROM staff_onboarding c WHERE c.staff_id = s.id AND c.is_active) "
            "ORDER BY LOWER(s.full_name), s.id")
    return {"people": people, "without": [dict(row) for row in without]}


async def _checklist(conn, staff: Staff, staff_id: str) -> Dict[str, Any]:
    found = next((person for person in await overview(conn, staff) if str(person["staff_id"]) == staff_id), None)
    if not found:
        raise _refuse(404, "This checklist was not found. It may have been removed, or it is not yours to see.")
    return found


async def tick(conn, staff: Staff, staff_id: str, step_id: str, done: bool) -> Dict[str, Any]:
    async with conn.transaction():
        await conn.execute("SELECT 1 FROM staff_onboarding WHERE staff_id = $1 FOR UPDATE", staff_id)
        person = await _checklist(conn, staff, staff_id)
        step = next((step for step in person["steps"] if str(step["id"]) == step_id), None)
        if not step:
            raise _refuse(404, "This step is not on the checklist any more. Load the page again.")
        if done == (step["done_at"] is not None):
            return person  # someone else was first
        if not step["can_tick" if done else "can_untick"]:
            raise _refuse(403, WHO_TICKS.get(step["ticked_by"], "VOCHE ticks this step by itself. Only HR can do it by hand.")
                          if done or not staff.hr else "VOCHE ticked this step by itself, so it can't be unticked.")
        if done:
            await conn.execute(
                "INSERT INTO staff_onboarding_ticks (staff_id, step_id, done_by) VALUES ($1, $2, "
                "(SELECT id FROM staff_access WHERE email = $3 AND is_active ORDER BY created_at LIMIT 1))", staff_id, step_id, own_address(staff))
        else:
            await conn.execute("DELETE FROM staff_onboarding_ticks WHERE staff_id = $1 AND step_id = $2", staff_id, step_id)
            await conn.execute("UPDATE staff_onboarding SET finished_at = NULL WHERE staff_id = $1", staff_id)
        return await _checklist(conn, staff, staff_id)


async def _someone(conn, staff: Staff, staff_id: str):
    if not staff.hr:
        raise _refuse(403, "Only HR can start and remove checklists.")
    row = await conn.fetchrow(
        f"SELECT s.full_name, COALESCE(o.short_name, o.org_name) AS body_name, EXISTS (SELECT 1 FROM staff_onboarding_steps step WHERE {_FITS}) "
        f"AS has_steps FROM staff_access s {WORKPLACE} WHERE s.id = $1 AND s.is_active", staff_id)
    if not row:
        raise _refuse(404, "This person is not on the staff list any more.")
    return row


async def _log_person(conn, staff: Staff, action: str, person, staff_id: str) -> None:
    await area.log(conn, staff, action, {"body": person["body_name"] or "All bodies"}, target_type="staff_access", target_id=staff_id)


async def start(conn, staff: Staff, staff_id: str) -> Dict[str, Any]:
    """For someone who is already here for longer, or again after it was removed. What was ticked before still counts."""
    person = await _someone(conn, staff, staff_id)
    if not person["has_steps"]:
        raise _refuse(409, f"There are no steps for {person['full_name']} yet. Add them first.")
    async with conn.transaction():
        started = await conn.fetchval(
            "INSERT INTO staff_onboarding (staff_id) VALUES ($1) ON CONFLICT (staff_id) DO UPDATE "
            "SET is_active = TRUE, started_at = NOW(), finished_at = NULL WHERE NOT staff_onboarding.is_active RETURNING staff_id", staff_id)
        if started:
            await _log_person(conn, staff, "staff.onboarding_started", person, staff_id)
        return await _checklist(conn, staff, staff_id)


async def remove(conn, staff: Staff, staff_id: str) -> None:
    person = await _someone(conn, staff, staff_id)
    async with conn.transaction():
        removed = await conn.fetchval(
            "UPDATE staff_onboarding SET is_active = FALSE WHERE staff_id = $1 AND is_active RETURNING staff_id", staff_id)
        if removed:
            await _log_person(conn, staff, "staff.onboarding_removed", person, staff_id)


# ----------------------------------------------------------------------
# The steps
# ----------------------------------------------------------------------
def _step_writers_only(staff: Staff) -> None:
    if not staff.runs_all:
        raise _refuse(403, "Only HR and the IT department can change the steps.")


async def steps(conn, staff: Staff) -> List[Dict[str, Any]]:
    if not (staff.runs_all or staff.sees_records):
        raise _refuse(403, "Only HR, management and the IT department see all the steps.")
    return [dict(row) for row in await conn.fetch(f"{_STEP} ORDER BY {_ORDER}")]


async def _one_step(conn, step_id: Any) -> Dict[str, Any]:
    row = await conn.fetchrow(f"{_STEP} AND step.id = $1", step_id)
    if not row:
        raise _refuse(404, "This step was not found. It may have been removed.")
    return dict(row)


async def _check_place(conn, staff: Staff, org_id: Any, department_id: Any) -> None:
    if org_id:
        await area.body(conn, staff, str(org_id))
    if department_id and await conn.fetchval("SELECT org_id FROM staff_departments WHERE id = $1", department_id) != org_id:
        raise _refuse(400, "This department was not found in the body you chose.")


async def _log_step(conn, staff: Staff, action: str, step: Dict[str, Any]) -> None:
    await area.log(conn, staff, action, {"body": step["body_name"] or "All bodies", "step": step["title"]},
                   target_type="staff_onboarding_step", target_id=str(step["id"]))


async def add_step(conn, staff: Staff, values: Dict[str, Any]) -> Dict[str, Any]:
    _step_writers_only(staff)
    await _check_place(conn, staff, values["org_id"], values["department_id"])
    async with conn.transaction():
        step_id = await conn.fetchval(
            f"INSERT INTO staff_onboarding_steps ({', '.join(values)}) VALUES ({', '.join(f'${i}' for i in range(1, len(values) + 1))}) RETURNING id",
            *values.values())
        added = await _one_step(conn, step_id)
        await _log_step(conn, staff, "staff.onboarding_step_added", added)
    return added


async def edit_step(conn, staff: Staff, step_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    _step_writers_only(staff)
    before = await _one_step(conn, step_id)
    changes = {name: value for name, value in values.items() if value != before[name]}
    if not changes:
        return before
    await _check_place(conn, staff, values["org_id"], values["department_id"])
    async with conn.transaction():
        columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
        await conn.execute(f"UPDATE staff_onboarding_steps SET {columns}, updated_at = NOW() WHERE id = $1", step_id, *changes.values())
        after = await _one_step(conn, step_id)
        await _log_step(conn, staff, "staff.onboarding_step_changed", after)
    return after


async def remove_step(conn, staff: Staff, step_id: str) -> None:
    """Off every checklist where it isn't ticked yet."""
    _step_writers_only(staff)
    step = await _one_step(conn, step_id)
    async with conn.transaction():
        await conn.execute("UPDATE staff_onboarding_steps SET removed_at = NOW() WHERE id = $1", step_id)
        await _log_step(conn, staff, "staff.onboarding_step_removed", step)
