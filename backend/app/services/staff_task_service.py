"""
Tasks and check-ins (migration 022): what someone in the staff area has to do, and how far it is.

  deliverable  from their agreement, added when HR approves it. Its text is what was signed
  assigned     given to them by their lead or HR
  own          written by the person, for themselves
  meeting      an action item, given to them in the notes of a meeting (staff_meeting_service.py)
  project      their part of a project (staff_project_service.py)

  not_started, in_progress, blocked  the person says how it is going
  done         the person says it is finished. Of the last three kinds that is the end of it
  confirmed    their lead or HR agrees. Until then they can also send it back

The person, their lead, HR and management see a task. Management can leave a comment too, but not confirm it or
change it, unless they are the person's lead. If it is shared, their team can read it too and leave a
comment: the people of the same department, and those with the same lead. Deliverables always are. A task of a
project can be opened from there by everyone who works on it, and they can comment too.
The lead is looked up each time, like for an agreement. Of someone who has left, only what still has to be confirmed is
in the list; the rest can be opened from their handover (staff_leaving_service.py).

A check-in is going through all your open tasks: every two weeks or once a month, as HR chose for
the body. Nobody is asked to while they have no open tasks.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff

OPEN = ("not_started", "in_progress", "blocked")
WRITTEN_DOWN = {"meeting": "meeting_id", "project": "project_id"}  # these come from somewhere else, and from where
ENDS_WHEN_DONE = ("own", *WRITTEN_DOWN)  # nobody confirms these

_FIELDS = f"""
    SELECT t.id, t.staff_id, t.kind, t.title, t.details, t.due_date, t.status, t.shared, t.done_at, t.confirmed_at,
           s.full_name, s.email, COALESCE(o.short_name, o.org_name) AS body_name, d.name AS department_name,
           COALESCE(boss.full_name, lead.full_name) AS lead_name, COALESCE(boss.email, lead.email) AS lead_email,
           hr.full_name AS hr_name, hr.email AS hr_email,
           giver.full_name AS assigned_by_name, confirmer.full_name AS confirmed_by_name,
           t.meeting_id, meeting.title AS meeting_title, meeting.held_on AS meeting_on, t.project_id, project.title AS project_title,
           (SELECT COUNT(*) FROM staff_task_notes n WHERE n.task_id = t.id AND n.text IS NOT NULL) AS comments
    FROM staff_tasks t
    JOIN staff_access s ON s.id = t.staff_id
    {WORKPLACE}
    LEFT JOIN staff_access giver ON giver.id = t.assigned_by
    LEFT JOIN staff_access confirmer ON confirmer.id = t.confirmed_by
    LEFT JOIN staff_meetings meeting ON meeting.id = t.meeting_id
    LEFT JOIN staff_projects project ON project.id = t.project_id
"""
# $1 sees everyone's, $2 my address, $3 my departments, $4 my leads
_SEEN = """
    $1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2
    OR (t.shared AND (d.id = ANY($3::uuid[]) OR COALESCE(boss.id, lead.id) = ANY($4::uuid[])))
"""
_TASK = f"{_FIELDS} WHERE ({_SEEN})"
# Not in my list, but I can open them: the tasks of the others in my projects
_ANY_TASK = f"""
    {_FIELDS} WHERE ({_SEEN} OR EXISTS (SELECT 1 FROM staff_project_people w JOIN staff_access x ON x.id = w.staff_id
                                        WHERE w.project_id = t.project_id AND x.is_active AND x.email = $2))
"""
_PERSON = f"""
    SELECT s.id AS staff_id, s.full_name, s.email, COALESCE(o.short_name, o.org_name) AS body_name,
           d.name AS department_name, p.job_title,
           COALESCE(boss.full_name, lead.full_name) AS lead_name, COALESCE(boss.email, lead.email) AS lead_email,
           COALESCE(o.checkin_every, 'two_weeks') AS checkin_every,
           (SELECT MAX(c.created_at) FROM staff_checkins c WHERE c.staff_id = s.id) AS last_checkin_at,
           (SELECT MIN(t.created_at) FROM staff_tasks t WHERE t.staff_id = s.id AND t.status = ANY($3::text[])) AS open_since
    FROM staff_access s
    {WORKPLACE}
    WHERE s.is_active AND ($1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2)
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def _today() -> date:
    """A day has only passed when it is over in every time zone."""
    return (datetime.now(timezone.utc) - timedelta(hours=12)).date()


def is_late(row) -> bool:
    return row["status"] in OPEN and row["due_date"] < _today()


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _entry(row, staff: Staff) -> Dict[str, Any]:
    me = own_address(staff)
    mine, leads = row["email"] == me, row["lead_email"] == me
    manages = not mine and (leads or staff.hr)  # so HR and leads never confirm their own work
    confirmed, ends_when_done = row["status"] == "confirmed", row["kind"] in ENDS_WHEN_DONE
    entry = {
        **dict(row), "is_mine": mine, "is_lead": leads,
        "overdue": is_late(row), "finished": confirmed or (ends_when_done and row["status"] == "done"),
        "can_update": mine and not confirmed,
        "can_confirm": manages and row["status"] == "done" and not ends_when_done,
        "can_reopen": manages and confirmed,
        "can_edit": not confirmed and (mine if row["kind"] == "own" else manages),
    }
    # HR can always confirm, but it only waits for them when there is no lead to do it
    for_hr = staff.hr and not row["lead_email"] and row["hr_email"] in (None, me, row["email"])
    entry["my_turn"] = entry["can_confirm"] and (leads or for_hr)
    return entry


async def _reader(conn, staff: Staff) -> tuple:
    """The first four arguments of _TASK."""
    me = own_address(staff)
    places = await conn.fetch(
        f"SELECT d.id AS department_id, COALESCE(boss.id, lead.id) AS lead_id FROM staff_access s {WORKPLACE} "
        "WHERE s.email = $1 AND s.is_active", me)
    return (staff.sees_records, me, [p["department_id"] for p in places if p["department_id"]], [p["lead_id"] for p in places if p["lead_id"]])


def _next_checkin(row) -> Optional[date]:
    """None without open tasks. It counts from the last check-in, or from the first task if that came later."""
    if not row["open_since"]:
        return None
    since = max(filter(None, (row["last_checkin_at"], row["open_since"]))).date()
    if row["checkin_every"] == "month":
        return (since.replace(day=1) + timedelta(days=32)).replace(day=1)
    return since + timedelta(days=14)


def _person(row, staff: Staff) -> Dict[str, Any]:
    me, next_on = own_address(staff), _next_checkin(row)
    return {**dict(row), "is_mine": row["email"] == me, "is_lead": row["lead_email"] == me,
            "next_checkin_on": next_on, "checkin_due": next_on is not None and next_on <= datetime.now(timezone.utc).date()}


async def overview(conn, staff: Staff) -> Dict[str, Any]:
    """The tasks I may see, and the people whose tasks are my business: me, those I lead, and everyone for HR and management."""
    tasks = await conn.fetch(f"{_TASK} AND (s.is_active OR (t.status = 'done' AND t.kind <> ALL($5::text[]))) ORDER BY t.due_date, t.created_at, t.number, t.id",
                             *await _reader(conn, staff), list(ENDS_WHEN_DONE))
    people = await conn.fetch(f"{_PERSON} ORDER BY LOWER(s.full_name), s.id", staff.sees_records, own_address(staff), list(OPEN))
    return {"tasks": [_entry(row, staff) for row in tasks], "people": [_person(row, staff) for row in people]}


async def due(conn, staff: Staff, first: date, last: date) -> List[Dict[str, Any]]:
    """What is still open and due on these days, of mine and of the people I lead: for the calendar."""
    rows = await conn.fetch(
        f"{_TASK} AND (s.email = $2 OR COALESCE(boss.email, lead.email) = $2) AND s.is_active AND t.status = ANY($5::text[]) "
        "AND t.due_date BETWEEN $6 AND $7 ORDER BY t.due_date, t.created_at, t.number, t.id",
        *await _reader(conn, staff), list(OPEN), first, last)
    return [_entry(row, staff) for row in rows]


async def can_open(conn, staff: Staff, task_ids: List[Any]) -> set:
    """Which of these I may see."""
    return {row["id"] for row in await conn.fetch(f"{_ANY_TASK} AND t.id = ANY($5::uuid[])", *await _reader(conn, staff), task_ids)}


async def waiting_for_me(conn, staff: Staff) -> int:
    """My tasks that are late, what I have to confirm, and one for a check-in."""
    seen = await overview(conn, staff)
    return (sum((task["is_mine"] and task["overdue"]) or task["my_turn"] for task in seen["tasks"])
            + any(person["is_mine"] and person["checkin_due"] for person in seen["people"]))


async def _task(conn, staff: Staff, task_id: str, *, lock: bool = False) -> Dict[str, Any]:
    row = await conn.fetchrow(f"{_ANY_TASK} AND t.id = $5 {'FOR UPDATE OF t' if lock else ''}", *await _reader(conn, staff), task_id)
    if not row:
        raise _refuse(404, "This task was not found. It may have been removed, or it is not yours to see.")
    return _entry(row, staff)


async def task(conn, staff: Staff, task_id: str) -> Dict[str, Any]:
    """With everything that was said about it, oldest first."""
    entry = await _task(conn, staff, task_id)
    notes = await conn.fetch(
        "SELECT n.id, a.full_name AS author_name, n.status, n.text, n.created_at FROM staff_task_notes n "
        "LEFT JOIN staff_access a ON a.id = n.author_id WHERE n.task_id = $1 ORDER BY n.created_at, n.id", task_id)
    return {**entry, "notes": [dict(note) for note in notes]}


# ----------------------------------------------------------------------
# Adding, changing and removing
# ----------------------------------------------------------------------
def _my_address(staff: Staff) -> str:
    me = own_address(staff)
    if not me:
        raise _refuse(403, "Sign in with your own staff login to work with tasks.")
    return me


async def _log(conn, staff: Staff, action: str, body_name: Optional[str], task_id: Any, **more) -> None:
    """Never what the task says: more people read the audit log than may see it."""
    await area.log(conn, staff, action, {"body": body_name or "All bodies", **more}, target_type="staff_task", target_id=str(task_id))


async def _note(conn, staff: Staff, task_id: Any, *, status: Optional[str] = None, text: Optional[str] = None) -> None:
    await conn.execute(
        "INSERT INTO staff_task_notes (task_id, author_id, status, text) VALUES "
        "($1, (SELECT id FROM staff_access WHERE email = $2 AND is_active ORDER BY created_at LIMIT 1), $3, $4)",
        task_id, own_address(staff), status, text)


def _not_passed(day: date) -> None:
    if day < _today():
        raise _refuse(400, "This day has passed. Choose a later one.")


async def add(conn, staff: Staff, *, staff_id: Any, title: str, details: Optional[str], due_date: date, shared: bool) -> Dict[str, Any]:
    me = _my_address(staff)
    person = await conn.fetchrow(f"{_PERSON} AND s.id = $4", staff.hr, me, list(OPEN), staff_id)
    if not person:
        raise _refuse(403, "You can give tasks to yourself and to the people who report to you.")
    _not_passed(due_date)
    own = person["email"] == me
    async with conn.transaction():
        task_id = await conn.fetchval(
            "INSERT INTO staff_tasks (staff_id, kind, assigned_by, title, details, due_date, shared) VALUES ($1, $2, "
            "(SELECT id FROM staff_access WHERE email = $3 AND is_active ORDER BY created_at LIMIT 1), $4, $5, $6, $7) RETURNING id",
            staff_id, "own" if own else "assigned", None if own else me, title, details, due_date, shared)
        if not own:
            await _log(conn, staff, "staff.task_assigned", person["body_name"], task_id)
    return await task(conn, staff, str(task_id))


async def from_agreement(conn, agreement_id: Any) -> None:
    """Its deliverables become tasks. Called when HR approves it."""
    await conn.execute(
        "INSERT INTO staff_tasks (staff_id, kind, agreement_id, number, title, details, due_date, shared) "
        "SELECT a.staff_id, 'deliverable', a.id, d.number, d.item->>'what', d.item->>'done_when', (d.item->>'target_date')::date, TRUE "
        "FROM staff_agreements a, JSONB_ARRAY_ELEMENTS(a.deliverables) WITH ORDINALITY AS d(item, number) WHERE a.id = $1", agreement_id)


async def _note_new_date(conn, staff: Staff, before: Any, due_date: date) -> None:
    await _note(conn, staff, before["id"], text=f"New due date: {due_date:%d %b %Y} (it was {before['due_date']:%d %b %Y})")
    await _log(conn, staff, "staff.task_date_changed", before["body_name"], before["id"])


async def _to_edit(conn, staff: Staff, task_id: str) -> Dict[str, Any]:
    found = await _task(conn, staff, task_id, lock=True)
    if not found["can_edit"]:
        if found["status"] == "confirmed":
            raise _refuse(409, "This task is confirmed, so it can't change any more.")
        raise _refuse(403, "Only the person can change their own task." if found["kind"] == "own"
                      else "Only the lead and HR can change this task. You can write a comment.")
    return found


async def edit(conn, staff: Staff, task_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    async with conn.transaction():
        before = await _to_edit(conn, staff, task_id)
        # Only the details can be emptied
        changes = {name: value for name, value in changes.items()
                   if value != before[name] and (value is not None or name == "details")}
        if before["kind"] == "deliverable" and set(changes) - {"due_date"}:
            raise _refuse(400, "This is part of a signed agreement. Only its due date can change.")
        if "due_date" in changes:
            _not_passed(changes["due_date"])
        if changes:
            columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
            await conn.execute(f"UPDATE staff_tasks SET {columns}, updated_at = NOW() WHERE id = $1", task_id, *changes.values())
        if "due_date" in changes and not before["is_mine"]:
            await _note_new_date(conn, staff, before, changes["due_date"])
    return await task(conn, staff, task_id)


async def remove(conn, staff: Staff, task_id: str) -> None:
    async with conn.transaction():
        found = await _to_edit(conn, staff, task_id)
        await conn.execute("DELETE FROM staff_tasks WHERE id = $1", task_id)
        if not found["is_mine"]:
            await _log(conn, staff, "staff.task_removed", found["body_name"], task_id, kind=found["kind"])


# ----------------------------------------------------------------------
# The action items of a meeting, and the tasks of a project. Who writes them, and for whom: staff_meeting_service.py
# and staff_project_service.py
# ----------------------------------------------------------------------
async def as_items(conn, staff: Staff, rows: List[Any]) -> List[Dict[str, Any]]:
    """For those who read the notes or see the project: also when they may not open the task itself."""
    mine, open_to_me = own_address(staff), await can_open(conn, staff, [row["id"] for row in rows])
    return [{**row, "is_mine": mine is not None and row["email"] == mine, "overdue": is_late(row), "can_open": row["id"] in open_to_me}
            for row in rows]


async def add_item(conn, staff: Staff, kind: str, source_id: str, *, staff_id: Any, title: str, due_date: date) -> None:
    _not_passed(due_date)
    person = await conn.fetchrow(f"SELECT s.email, COALESCE(o.short_name, o.org_name) AS body_name FROM staff_access s {WORKPLACE} WHERE s.id = $1", staff_id)
    task_id = await conn.fetchval(
        f"INSERT INTO staff_tasks (staff_id, kind, {WRITTEN_DOWN[kind]}, assigned_by, title, due_date) VALUES ($1, $2, $3, "
        "(SELECT id FROM staff_access WHERE email = $4 AND is_active ORDER BY created_at LIMIT 1), $5, $6) RETURNING id",
        staff_id, kind, source_id, own_address(staff), title, due_date)
    if person["email"] != own_address(staff):
        await _log(conn, staff, "staff.task_assigned", person["body_name"], task_id)


async def _item(conn, kind: str, source_id: str, task_id: str) -> Any:
    found = await conn.fetchrow(
        f"SELECT t.id, t.kind, t.title, t.due_date, t.status, s.email, COALESCE(o.short_name, o.org_name) AS body_name "
        f"FROM staff_tasks t JOIN staff_access s ON s.id = t.staff_id {WORKPLACE} WHERE t.id = $1 AND t.{WRITTEN_DOWN[kind]} = $2 FOR UPDATE OF t", task_id, source_id)
    if not found:
        raise _refuse(404, f"This {'action item' if kind == 'meeting' else 'task'} is not there any more.")
    if found["status"] == "done":
        raise _refuse(409, "This is done, so it can't change any more.")
    return found


async def edit_item(conn, staff: Staff, kind: str, source_id: str, task_id: str, *, title: str, due_date: date) -> None:
    before = await _item(conn, kind, source_id, task_id)
    if due_date != before["due_date"]:
        _not_passed(due_date)
    await conn.execute("UPDATE staff_tasks SET title = $2, due_date = $3, updated_at = NOW() WHERE id = $1", task_id, title, due_date)
    if due_date != before["due_date"] and before["email"] != own_address(staff):
        await _note_new_date(conn, staff, before, due_date)


async def remove_item(conn, staff: Staff, kind: str, source_id: str, task_id: str) -> None:
    found = await _item(conn, kind, source_id, task_id)
    await conn.execute("DELETE FROM staff_tasks WHERE id = $1", task_id)
    if found["email"] != own_address(staff):
        await _log(conn, staff, "staff.task_removed", found["body_name"], task_id, kind=found["kind"])


# ----------------------------------------------------------------------
# How it is going
# ----------------------------------------------------------------------
async def _move(conn, staff: Staff, found: Dict[str, Any], status: str, text: Optional[str]) -> None:
    if status == found["status"]:
        if text:
            await _note(conn, staff, found["id"], text=text)
        return
    await conn.execute(
        "UPDATE staff_tasks SET status = $2::text, updated_at = NOW(), "
        "done_at = CASE $2::text WHEN 'done' THEN NOW() WHEN 'confirmed' THEN done_at END, "
        "confirmed_at = CASE $2::text WHEN 'confirmed' THEN NOW() END, "
        "confirmed_by = CASE $2::text WHEN 'confirmed' THEN (SELECT id FROM staff_access WHERE email = $3 AND is_active ORDER BY created_at LIMIT 1) END "
        "WHERE id = $1", found["id"], status, own_address(staff))
    await _note(conn, staff, found["id"], status=status, text=text)


async def _update(conn, staff: Staff, task_id: str, status: str, text: Optional[str]) -> None:
    found = await _task(conn, staff, task_id, lock=True)
    if not found["is_mine"]:
        raise _refuse(403, "Only the person can say how their task is going. You can write a comment.")
    if not found["can_update"]:
        raise _refuse(409, f"{found['confirmed_by_name'] or 'HR'} has confirmed \"{found['title']}\", so it can't change any more.")
    if status == "blocked" and found["status"] != "blocked" and not text:
        raise _refuse(400, f"Write what is blocking \"{found['title']}\", so that others can help.")
    await _move(conn, staff, found, status, text)


async def update(conn, staff: Staff, task_id: str, *, status: str, text: Optional[str]) -> Dict[str, Any]:
    """The person says how it is going."""
    async with conn.transaction():
        await _update(conn, staff, task_id, status, text)
    return await task(conn, staff, task_id)


async def decide(conn, staff: Staff, task_id: str, *, confirm: bool, text: Optional[str]) -> Dict[str, Any]:
    """The lead or HR: yes, this is done. Or: not yet, and why. Also when it was confirmed too soon."""
    async with conn.transaction():
        found = await _task(conn, staff, task_id, lock=True)
        if found["is_mine"] or not (found["is_lead"] or staff.hr):
            raise _refuse(403, "Only the person's lead and HR can confirm a task, and nobody confirms their own.")
        if not (found["can_confirm"] or (found["can_reopen"] and not confirm)):
            raise _refuse(409, "This task is not waiting to be confirmed. Load the page again to see where it is.")
        await _move(conn, staff, found, "confirmed" if confirm else "in_progress", text)
        await _log(conn, staff, "staff.task_confirmed" if confirm else "staff.task_sent_back", found["body_name"], task_id)
    return await task(conn, staff, task_id)


async def comment(conn, staff: Staff, task_id: str, text: str) -> Dict[str, Any]:
    """Everyone who can see the task."""
    await _task(conn, staff, task_id)
    await _note(conn, staff, task_id, text=text)
    return await task(conn, staff, task_id)


# ----------------------------------------------------------------------
# Check-ins
# ----------------------------------------------------------------------
async def check_in(conn, staff: Staff, updates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """How all my open tasks are going, at once."""
    me = _my_address(staff)
    async with conn.transaction():
        mine = await conn.fetch(
            "SELECT t.id, t.staff_id FROM staff_tasks t JOIN staff_access s ON s.id = t.staff_id "
            "WHERE s.email = $1 AND s.is_active AND t.status = ANY($2::text[]) ORDER BY t.id FOR UPDATE OF t", me, list(OPEN))
        if not mine:
            raise _refuse(409, "You have no open tasks, so there is nothing to check in.")
        if {row["id"] for row in mine} != {update["id"] for update in updates}:
            raise _refuse(409, "Your tasks have changed since you opened this page. Load it again, so that nothing is left out.")
        for update in updates:
            await _update(conn, staff, str(update["id"]), update["status"], update["text"])
        await conn.executemany("INSERT INTO staff_checkins (staff_id) VALUES ($1)", [(staff_id,) for staff_id in {row["staff_id"] for row in mine}])
    return await overview(conn, staff)


async def set_checkins(conn, staff: Staff, org_id: str, every: str) -> Dict[str, Any]:
    if not staff.runs_all:
        raise _refuse(403, "Only HR and the IT department can change how often people check in.")
    before = await area.body(conn, staff, org_id)
    if before["checkin_every"] != every:
        await conn.execute("UPDATE organizations SET checkin_every = $2, updated_at = NOW() WHERE org_id = $1", org_id, every)
        await area.log(conn, staff, "staff.checkins_changed", {"body": before["short_name"] or before["name"], "every": every},
                       target_type="organisation", target_id=org_id)
    return await area.body(conn, staff, org_id)
