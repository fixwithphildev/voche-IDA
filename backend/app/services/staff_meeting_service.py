"""
Meeting notes (migration 032): the agenda, who was there, what was said, what was decided, and who does what.

Everyone in the staff area can write the notes of a meeting of the body and the department they work in, because
often someone other than the lead does it. For everyone, in every body: HR, management and the IT department.
Who the meeting is for reads the notes (staff_audience_service.py). Whoever wrote them changes and removes them, and so
do those who can post news for the same people.

A meeting on the calendar has one set of notes for each day it takes place, also before it, for the agenda.

What someone has to do is an action item: a task in their own list, with a date. They say themselves when it is done, and
nobody has to confirm it. Everyone who reads the notes sees what it is, whose, and how far. What the person writes about
it stays with them, their lead, HR and management, as with every task (staff_task_service.py).
"""
import json
from datetime import date
from typing import Any, Dict, List, Optional

import asyncpg
from fastapi import HTTPException

from app.services import staff_calendar_service as calendars
from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.staff_audience_service import AUTHOR, FOR_ME, JOINS, audiences, own_place, own_places, reader
from app.services.staff_directory_service import own_address
from app.services.staff_service import EDITS_BODY, Staff

MOST = 100  # in the list; a search finds the older ones

# What I may read. $1 to $4 are reader()
_MEETING = f"""
    FROM staff_meetings n {JOINS} {AUTHOR}
    LEFT JOIN staff_access editor ON editor.id = n.edited_by
    WHERE {FOR_ME}
"""
_ABOUT = """
    n.id, n.org_id, n.department_id, n.title, n.held_on, COALESCE(body.short_name, body.org_name) AS body_name,
    team.name AS department_name, author.full_name AS author_name
"""
_ITEM = f"""
    SELECT t.id, t.staff_id, s.full_name, s.email, NOT s.is_active AS has_left, t.title, t.due_date, t.status, t.done_at,
           n.id AS meeting_id, n.title AS meeting_title, n.held_on AS meeting_on
    FROM staff_tasks t
    JOIN staff_access s ON s.id = t.staff_id
    JOIN staff_meetings n ON n.id = t.meeting_id
    {JOINS}
    WHERE {FOR_ME}
"""
# Those who can read the notes of a meeting of $1 and $2: a body and a department, or neither for everyone.
# Someone who works for several bodies is there once
_READERS = """
    SELECT DISTINCT ON (s.email) s.id AS staff_id, s.full_name, s.email,
           $1::uuid IS NULL OR (s.org_id IS NOT DISTINCT FROM $1 AND ($2::uuid IS NULL OR p.department_id IS NOT DISTINCT FROM $2)) AS works_there
    FROM staff_access s
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    WHERE s.is_active AND ($1::uuid IS NULL OR s.org_id IS NULL OR (s.org_id = $1 AND (
          $2::uuid IS NULL OR p.department_id = $2 OR s.role = ANY($3::text[])
          OR EXISTS (SELECT 1 FROM staff_departments team JOIN staff_access lead ON lead.id = team.lead_id
                     WHERE team.id = $2 AND lead.is_active AND lead.email = s.email))))
    ORDER BY s.email, s.org_id IS NOT DISTINCT FROM $1 DESC, s.org_id NULLS FIRST, s.id
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
async def _items(conn, staff: Staff, extra: str, *args) -> List[Dict[str, Any]]:
    rows = await conn.fetch(f"{_ITEM} {extra}", *reader(staff), *args)
    mine, open_to_me = own_address(staff), await tasks.can_open(conn, staff, [row["id"] for row in rows])
    return [{**row, "is_mine": mine is not None and row["email"] == mine, "overdue": tasks.is_late(row), "can_open": row["id"] in open_to_me}
            for row in rows]


async def overview(conn, staff: Staff, search: Optional[str] = None) -> Dict[str, Any]:
    """The meetings I can read about, newest first, what still has to be done after them, and for whom I can write notes."""
    found = "" if not search else """
        AND (STRPOS(LOWER(CONCAT_WS(E'\\n', n.title, n.agenda, n.minutes, n.decisions, n.guests)), LOWER($7::text)) > 0
             OR EXISTS (SELECT 1 FROM staff_tasks t WHERE t.meeting_id = n.id AND STRPOS(LOWER(t.title), LOWER($7)) > 0)
             OR EXISTS (SELECT 1 FROM staff_meeting_people w JOIN staff_access s ON s.id = w.staff_id
                        WHERE w.meeting_id = n.id AND STRPOS(LOWER(s.full_name), LOWER($7)) > 0))"""
    rows = await conn.fetch(
        f"""
        SELECT {_ABOUT}, (n.minutes IS NOT NULL OR n.decisions IS NOT NULL) AS has_minutes,
               (SELECT COUNT(*) FROM staff_tasks t WHERE t.meeting_id = n.id AND t.status = ANY($5::text[])) AS open_items
        {_MEETING} {found}
        ORDER BY n.held_on DESC, n.created_at DESC, n.id LIMIT $6
        """, *reader(staff), list(tasks.OPEN), MOST + 1, *([search] if search else []))
    return {
        "meetings": [dict(row) for row in rows[:MOST]], "more": len(rows) > MOST,
        "items": await _items(conn, staff, "AND t.status = ANY($5::text[]) ORDER BY t.due_date, t.created_at, t.id", list(tasks.OPEN)),
        "places": await own_places(conn, staff),
    }


async def _one(conn, staff: Staff, meeting_id: Any, *, to_change: bool = False) -> Dict[str, Any]:
    row = await conn.fetchrow(
        f"""
        SELECT {_ABOUT}, n.calendar_id, n.link, n.agenda, n.minutes, n.decisions, n.guests, n.version, n.created_at, n.edited_at,
               author.email AS author_email, editor.full_name AS edited_by_name,
               (SELECT COALESCE(JSON_AGG(JSON_BUILD_OBJECT('staff_id', s.id, 'full_name', s.full_name) ORDER BY LOWER(s.full_name), s.id), '[]')
                FROM staff_meeting_people w JOIN staff_access s ON s.id = w.staff_id WHERE w.meeting_id = n.id) AS people
        {_MEETING} AND n.id = $5 {'FOR UPDATE OF n' if to_change else ''}
        """, *reader(staff), meeting_id)
    if not row:
        raise _refuse(404, "These notes were removed, or they are not for you.")
    me = own_address(staff)
    may = (me is not None and row["author_email"] == me) or any(
        (a["org_id"], a["department_id"]) == (row["org_id"], row["department_id"]) for a in await audiences(conn, staff))
    if to_change and not may:
        raise _refuse(403, "Only the person who wrote these notes and those who post news for the same people can change them.")
    return {**row, "people": json.loads(row["people"]), "can_edit": may}


async def meeting(conn, staff: Staff, meeting_id: Any) -> Dict[str, Any]:
    """With its action items, and what is still open from the days before of the same meeting."""
    found = await _one(conn, staff, meeting_id)
    return {
        **found, "items": await _items(conn, staff, "AND n.id = $5 ORDER BY t.created_at, t.id", found["id"]),
        "earlier_items": await _items(
            conn, staff, "AND n.calendar_id = $5 AND n.held_on < $6 AND t.status = ANY($7::text[]) ORDER BY t.due_date, t.created_at, t.id",
            found["calendar_id"], found["held_on"], list(tasks.OPEN)),
    }


async def _readers(conn, org_id: Any, department_id: Any) -> List[Any]:
    """Those who work there first."""
    rows = await conn.fetch(_READERS, org_id, department_id, list(EDITS_BODY))
    return sorted(rows, key=lambda row: (not row["works_there"], row["full_name"].casefold(), str(row["staff_id"])))


async def _check_place(conn, staff: Staff, org_id: Any, department_id: Any) -> None:
    if not any((a["org_id"], a["department_id"]) == (org_id, department_id) for a in await own_places(conn, staff)):
        raise _refuse(403, "You can write notes for the body and the department you work in. For everyone, HR, management and the IT department do it.")


async def people(conn, staff: Staff, org_id: Any, department_id: Any) -> List[Dict[str, Any]]:
    """Who can be there and get action items, for a meeting whose notes I can write."""
    await _check_place(conn, staff, org_id, department_id)
    return [{**row, "is_me": row["email"] == own_address(staff)} for row in await _readers(conn, org_id, department_id)]


# ----------------------------------------------------------------------
# Writing, changing and removing
# ----------------------------------------------------------------------
async def _log(conn, staff: Staff, action: str, notes: Dict[str, Any]) -> None:
    """For whom they are, not what they say: more people read the audit log than may read them."""
    about = {"body": notes["body_name"] or "Everyone", **({"department": notes["department_name"]} if notes["department_name"] else {})}
    await area.log(conn, staff, action, about, target_type="staff_meeting", target_id=str(notes["id"]))


async def _set_people(conn, notes: Dict[str, Any], wanted: List[Any]) -> None:
    """Someone who was there stays, also when they have left or work somewhere else now."""
    chosen, known = {str(staff_id) for staff_id in wanted}, {str(person["staff_id"]) for person in notes["people"]}
    if chosen - known - {str(row["staff_id"]) for row in await _readers(conn, notes["org_id"], notes["department_id"])}:
        raise _refuse(400, "Choose people who can read these notes. Write the names of others under guests.")
    await conn.execute("DELETE FROM staff_meeting_people WHERE meeting_id = $1", notes["id"])
    await conn.execute("INSERT INTO staff_meeting_people (meeting_id, staff_id) SELECT $1, UNNEST($2::uuid[])", notes["id"], list(chosen))


async def add(conn, staff: Staff, *, org_id: Any, department_id: Any, calendar_id: Any, held_on: date, people: List[Any], **values) -> Dict[str, Any]:
    """Of a meeting on the calendar, the people it is for read the notes too."""
    if calendar_id:
        planned = await calendars.meeting_on(conn, staff, calendar_id, held_on)
        org_id, department_id = planned["org_id"], planned["department_id"]
    await _check_place(conn, staff, org_id, department_id)
    columns = {"org_id": org_id, "department_id": department_id, "calendar_id": calendar_id, "held_on": held_on,
               "author_id": await own_place(conn, staff, org_id), **values}
    async with conn.transaction():
        try:
            meeting_id = await conn.fetchval(
                f"INSERT INTO staff_meetings ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
                *columns.values())
        except asyncpg.UniqueViolationError:
            raise _refuse(409, "Someone else has started the notes of this meeting. Open them from the calendar and add your text there.")
        added = await _one(conn, staff, meeting_id)
        await _set_people(conn, added, people)
        await _log(conn, staff, "staff.meeting_added", added)
    return await meeting(conn, staff, meeting_id)


async def edit(conn, staff: Staff, meeting_id: str, *, version: int, held_on: date, people: List[Any], **values) -> Dict[str, Any]:
    """Everything but who reads them."""
    async with conn.transaction():
        before = await _one(conn, staff, meeting_id, to_change=True)
        if before["version"] != version:
            raise _refuse(409, f"{before['edited_by_name'] or 'Someone else'} has changed these notes since you opened them. "
                               "Copy your text, open the notes again and add it there.")
        columns = {"held_on": held_on, **values}
        if held_on != before["held_on"] and before["calendar_id"]:
            if await calendars.is_on(conn, before["calendar_id"], before["held_on"]):
                raise _refuse(400, "This meeting is on the calendar. Change its day there.")
            columns["calendar_id"] = None  # that day was taken off the calendar
        await conn.execute(
            f"UPDATE staff_meetings SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=3))}, "
            "version = version + 1, edited_by = $2, edited_at = NOW() WHERE id = $1",
            meeting_id, await own_place(conn, staff, before["org_id"]), *columns.values())
        await _set_people(conn, before, people)
        await _log(conn, staff, "staff.meeting_changed", before)
    return await meeting(conn, staff, meeting_id)


async def remove(conn, staff: Staff, meeting_id: str) -> None:
    """The action items stay with the people who do them."""
    async with conn.transaction():
        notes = await _one(conn, staff, meeting_id, to_change=True)
        await conn.execute("DELETE FROM staff_meetings WHERE id = $1", meeting_id)
        await _log(conn, staff, "staff.meeting_removed", notes)


# ----------------------------------------------------------------------
# Action items: whoever can change the notes
# ----------------------------------------------------------------------
async def add_item(conn, staff: Staff, meeting_id: str, *, staff_id: Any, title: str, due_date: date) -> Dict[str, Any]:
    async with conn.transaction():
        notes = await _one(conn, staff, meeting_id, to_change=True)
        if str(staff_id) not in {str(row["staff_id"]) for row in await _readers(conn, notes["org_id"], notes["department_id"])}:
            raise _refuse(400, "Choose someone who can read these notes.")
        await tasks.add_item(conn, staff, meeting_id, staff_id=staff_id, title=title, due_date=due_date)
    return await meeting(conn, staff, meeting_id)


async def edit_item(conn, staff: Staff, meeting_id: str, task_id: str, *, title: str, due_date: date) -> Dict[str, Any]:
    async with conn.transaction():
        await _one(conn, staff, meeting_id, to_change=True)
        await tasks.edit_item(conn, staff, meeting_id, task_id, title=title, due_date=due_date)
    return await meeting(conn, staff, meeting_id)


async def remove_item(conn, staff: Staff, meeting_id: str, task_id: str) -> Dict[str, Any]:
    async with conn.transaction():
        await _one(conn, staff, meeting_id, to_change=True)
        await tasks.remove_item(conn, staff, meeting_id, task_id)
    return await meeting(conn, staff, meeting_id)
