"""
The calendar of the staff (migration 027).

  meeting   from one time to another
  deadline  one day
  event     one day or more
  day_off   one day or more, for all who see it: the office is closed
  away      one day or more, for one person

Who adds the first four for whom, and who sees them: staff_audience_service.py. Whoever added
something changes and removes it, and so do HR and the IT department.

Everyone adds their own time away. The people of their bodies see it, and only that they are
away: it has no place for a reason. HR can change it too.

A meeting is kept on the clock where it was planned, so a weekly one stays at the same hour when
summer time begins. Meetings and deadlines can repeat; those days are worked out here each time.
Each day of a meeting can have its own notes (staff_meeting_service.py).
What is due from the tasks of the reader and of the people they lead is on the calendar as well, and
the deadlines of the calls for proposals they look after and of the projects they work on.
"""
from calendar import monthrange
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_funding_service as funding
from app.services import staff_project_service as projects
from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.staff_audience_service import AUTHOR, FOR_ME, JOINS, audiences, can_post, own_place, own_places, reader
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff

LASTS = ("event", "day_off", "away")  # more than one day
REPEATS = ("meeting", "deadline")
LONGEST = timedelta(days=366)
MOST_DAYS = timedelta(days=100)  # to look at in one go

# What I may see. place is where the person who is away works; none once their access is off
_ENTRY = f"""
    SELECT n.*, COALESCE(body.short_name, body.org_name) AS body_name, team.name AS department_name,
           author.full_name AS author_name, author.email AS author_email, s.full_name AS person_name, s.email AS person_email,
           CASE WHEN n.staff_id IS NULL THEN ARRAY_REMOVE(ARRAY[n.org_id], NULL)
                WHEN place.everywhere THEN '{{}}' ELSE place.org_ids END AS org_ids
    FROM staff_calendar n {JOINS} {AUTHOR}
    LEFT JOIN staff_access s ON s.id = n.staff_id
    LEFT JOIN LATERAL (SELECT BOOL_OR(x.org_id IS NULL) AS everywhere, ARRAY_AGG(x.org_id) AS org_ids
                       FROM staff_access x WHERE x.email = s.email AND x.is_active) place ON TRUE
    WHERE CASE WHEN n.staff_id IS NULL THEN {FOR_ME}
               ELSE place.org_ids IS NOT NULL AND ($1 OR s.email = $3 OR place.everywhere OR place.org_ids && $2::uuid[]) END
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


# ----------------------------------------------------------------------
# On which days
# ----------------------------------------------------------------------
def _same_weekday(year: int, month: int, start: date) -> date:
    """The second Tuesday of this month, if start is a second Tuesday. A fifth one counts as the last."""
    week = (start.day - 1) // 7
    if week == 4:
        last = date(year, month, monthrange(year, month)[1])
        return last - timedelta(days=(last.weekday() - start.weekday()) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(start.weekday() - first.weekday()) % 7 + 7 * week)


def _days(row, first: date, last: date) -> List[date]:
    """When it starts, from first to last. What doesn't repeat starts once, even if that was before."""
    start = row["starts_on"]
    if not row["repeats"]:
        return [start]
    first, last = max(first, start), min(last, row["repeats_until"] or last)
    if row["repeats"] == "month":
        months = range(first.year * 12 + first.month - 1, last.year * 12 + last.month)
        days = [_same_weekday(m // 12, m % 12 + 1, start) for m in months]
    else:
        step = {"week": 7, "two_weeks": 14}[row["repeats"]]
        begin = first + timedelta(days=(start - first).days % step)
        days = [begin + timedelta(days=n) for n in range(0, (last - begin).days + 1, step)]
    return [day for day in days if first <= day <= last and day not in row["skipped"]]


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _entry(row, day: date, staff: Staff) -> Dict[str, Any]:
    me = own_address(staff)
    mine = me is not None and row["person_email"] == me
    may_change = mine or staff.hr if row["staff_id"] else staff.runs_all or (me is not None and row["author_email"] == me)
    return {
        **{name: row[name] for name in ("id", "kind", "org_id", "body_name", "department_id", "department_name", "title", "text", "link",
                                        "starts_on", "start_time", "end_time", "time_zone", "repeats", "repeats_until",
                                        "org_ids", "author_name", "person_name")},
        "day": day, "last_day": day + (row["ends_on"] - row["starts_on"]), "is_mine": mine, "can_edit": may_change,
    }


async def _with_times(conn, entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The moments of the meetings: the database knows the time zones."""
    meetings = [e for e in entries if e["kind"] == "meeting"]
    moments = await conn.fetch(
        "SELECT (day + starts) AT TIME ZONE zone AS starts_at, (day + ends) AT TIME ZONE zone AS ends_at "
        "FROM UNNEST($1::date[], $2::time[], $3::time[], $4::text[]) WITH ORDINALITY AS m(day, starts, ends, zone, i) ORDER BY i",
        *([e[name] for e in meetings] for name in ("day", "start_time", "end_time", "time_zone")))
    for meeting, moment in zip(meetings, moments):
        meeting.update(moment)
    return entries


async def _with_notes(conn, staff: Staff, entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Which meetings have notes, and for which I can start them. Those who see the meeting see its notes too."""
    meetings = [e for e in entries if e["kind"] == "meeting"]
    if meetings:
        places = {(place["org_id"], place["department_id"]) for place in await own_places(conn, staff)}
        notes = {(row["calendar_id"], row["held_on"]): row["id"] for row in await conn.fetch(
            "SELECT id, calendar_id, held_on FROM staff_meetings WHERE calendar_id = ANY($1::uuid[])", list({e["id"] for e in meetings}))}
        for meeting in meetings:
            meeting["notes_id"] = notes.get((meeting["id"], meeting["day"]))
            meeting["can_write_notes"] = not meeting["notes_id"] and (meeting["org_id"], meeting["department_id"]) in places
    return entries


def _task_entry(task: Dict[str, Any]) -> Dict[str, Any]:
    day = task["due_date"]
    return {"id": task["id"], "kind": "task", "title": task["title"], "day": day, "last_day": day, "starts_on": day,
            "person_name": task["full_name"], "is_mine": task["is_mine"], "org_ids": [], "can_edit": False}


def _deadlines(kind: str, about: Dict[str, Any], first: date, last: date) -> List[Dict[str, Any]]:
    """Of a call for proposals that I look after, or a project that I work on."""
    return [{"id": about["id"], "kind": kind, "title": about["title"], "day": day, "last_day": day, "starts_on": day,
             "is_mine": True, "org_ids": [], "can_edit": False}
            for day in (about["deadline"], about.get("second_deadline")) if day and first <= day <= last]


async def calendar(conn, staff: Staff, first: date, last: date) -> Dict[str, Any]:
    if not timedelta(0) <= last - first <= MOST_DAYS:
        raise _refuse(400, "Choose fewer days.")
    # Where the reader is, a meeting can be on the day before or after
    early, late = first - timedelta(days=1), last + timedelta(days=1)
    rows = await conn.fetch(
        f"{_ENTRY} AND n.starts_on <= $6 AND (CASE WHEN n.repeats IS NULL THEN n.ends_on ELSE n.repeats_until END >= $5 OR (n.repeats IS NOT NULL AND n.repeats_until IS NULL)) "
        "ORDER BY n.starts_on, n.start_time NULLS FIRST, LOWER(n.title), n.id", *reader(staff), early, late)
    entries = [_entry(row, day, staff) for row in rows for day in _days(row, early, late)]
    return {
        "entries": [*await _with_notes(conn, staff, await _with_times(conn, entries)), *(_task_entry(t) for t in await tasks.due(conn, staff, first, last)),
                    *(entry for call in await funding.mine_to_submit(conn, staff) for entry in _deadlines("funding", call, first, last)),
                    *(entry for project in await projects.mine(conn, staff) for entry in _deadlines("project", project, first, last))],
        "audiences": await audiences(conn, staff),
        "can_be_away": await own_place(conn, staff) is not None,
    }


async def _row(conn, staff: Staff, entry_id: str) -> Any:
    row = await conn.fetchrow(f"{_ENTRY} AND n.id = $5", *reader(staff), entry_id)
    if not row:
        raise _refuse(404, "This is not on the calendar any more, or it isn't for you.")
    return row


async def meeting_on(conn, staff: Staff, entry_id: Any, day: date) -> Any:
    """The meeting whose notes someone starts."""
    row = await _row(conn, staff, str(entry_id))
    if row["kind"] != "meeting" or day not in _days(row, day, day):
        raise _refuse(404, "There is no such meeting on this day. Load the calendar again.")
    return row


async def is_on(conn, entry_id: Any, day: date) -> bool:
    row = await conn.fetchrow("SELECT * FROM staff_calendar WHERE id = $1", entry_id)
    return row is not None and day in _days(row, day, day)


async def _saved(conn, staff: Staff, entry_id: str) -> Dict[str, Any]:
    """The first one, if it repeats."""
    row = await _row(conn, staff, entry_id)
    return (await _with_times(conn, [_entry(row, row["starts_on"], staff)]))[0]


# ----------------------------------------------------------------------
# Adding, changing and removing
# ----------------------------------------------------------------------
async def _checked(conn, kind: str, values: Dict[str, Any]) -> Dict[str, Any]:
    """Only what belongs to this kind, or a reason why it can't be saved."""
    first, last = values["starts_on"], (values["ends_on"] if kind in LASTS else None) or values["starts_on"]
    checked = {"starts_on": first, "ends_on": last, **dict.fromkeys(("title", "text", "link", "start_time", "end_time", "time_zone", "repeats", "repeats_until"))}
    if last < first:
        raise _refuse(400, "The last day can't be before the first.")
    if last - first > LONGEST:
        raise _refuse(400, "This is longer than a year. Check the last day.")
    if kind != "away":
        checked.update({name: values[name] for name in ("title", "text", "link")})
        if not checked["title"]:
            raise _refuse(400, "Give it a title.")
    if kind == "meeting":
        checked.update({name: values[name] for name in ("start_time", "end_time", "time_zone")})
        if not all(checked[name] is not None for name in ("start_time", "end_time", "time_zone")):
            raise _refuse(400, "A meeting needs a time when it starts and one when it ends.")
        if checked["end_time"] <= checked["start_time"]:
            raise _refuse(400, "The meeting has to end after it starts, on the same day.")
        if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM pg_timezone_names WHERE name = $1)", checked["time_zone"]):
            raise _refuse(400, "VOCHE doesn't know this time zone.")
    if kind in REPEATS and values["repeats"]:
        checked.update({name: values[name] for name in ("repeats", "repeats_until")})
        if checked["repeats_until"] and checked["repeats_until"] < first:
            raise _refuse(400, "It can't stop repeating before the first day.")
    return checked


async def _log(conn, staff: Staff, action: str, row) -> None:
    """What kind it was and for whom, not what it says."""
    about = {"kind": row["kind"], "body": row["body_name"] or ("One person" if row["staff_id"] else "Everyone"),
             **({"department": row["department_name"]} if row["department_name"] else {})}
    await area.log(conn, staff, action, about, target_type="staff_calendar", target_id=str(row["id"]))


async def add(conn, staff: Staff, *, kind: str, org_id: Any, department_id: Any, **values) -> Dict[str, Any]:
    me = await own_place(conn, staff, org_id)
    if kind == "away":
        if not me:
            raise _refuse(403, "Sign in with your own staff login to add when you are away.")
        org_id = department_id = None
    elif not await can_post(conn, staff, org_id, department_id):
        raise _refuse(403, "You can't add this for them.")
    columns = {"kind": kind, "org_id": org_id, "department_id": department_id, "staff_id": me if kind == "away" else None,
               "author_id": me, **await _checked(conn, kind, values)}
    entry_id = await conn.fetchval(
        f"INSERT INTO staff_calendar ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
        *columns.values())
    await _log(conn, staff, "staff.calendar_added", await _row(conn, staff, str(entry_id)))
    return await _saved(conn, staff, str(entry_id))


async def _mine_to_change(conn, staff: Staff, entry_id: str) -> Any:
    row = await _row(conn, staff, entry_id)
    if not _entry(row, row["starts_on"], staff)["can_edit"]:
        raise _refuse(403, "Only this person and HR can change it." if row["staff_id"]
                      else "Only the person who added it, HR and the IT department can change it.")
    return row


async def edit(conn, staff: Staff, entry_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    """All of them, if it repeats. On other days, the ones that were removed count no longer. Of a single meeting, the notes move with it."""
    before = await _mine_to_change(conn, staff, entry_id)
    columns = await _checked(conn, before["kind"], values)
    if any(columns[name] != before[name] for name in ("starts_on", "repeats")):
        columns["skipped"] = []
    await conn.execute(
        f"UPDATE staff_calendar SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}, edited_at = NOW() WHERE id = $1",
        entry_id, *columns.values())
    if not before["repeats"] and not columns["repeats"]:
        await conn.execute("UPDATE staff_meetings SET held_on = $3 WHERE calendar_id = $1 AND held_on = $2 "
                           "AND NOT EXISTS (SELECT 1 FROM staff_meetings other WHERE other.calendar_id = $1 AND other.held_on = $3)",
                           entry_id, before["starts_on"], columns["starts_on"])
    await _log(conn, staff, "staff.calendar_changed", before)
    return await _saved(conn, staff, entry_id)


async def remove(conn, staff: Staff, entry_id: str, day: Optional[date] = None) -> None:
    """Of one that repeats, only the one on this day if it is given."""
    row = await _mine_to_change(conn, staff, entry_id)
    if day and row["repeats"]:
        if day not in _days(row, day, day):
            raise _refuse(404, "It is not on this day any more.")
        await conn.execute("UPDATE staff_calendar SET skipped = ARRAY_APPEND(skipped, $2::date) WHERE id = $1", entry_id, day)
    else:
        await conn.execute("DELETE FROM staff_calendar WHERE id = $1", entry_id)
    await _log(conn, staff, "staff.calendar_removed", row)
