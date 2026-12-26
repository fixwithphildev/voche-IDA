"""
The fundraising list (migration 031): the calls for proposals each body looks at, and how far each one is.

Everyone who works for a body sees its calls and can add one, because anyone can come across a good one.
HR, management and the IT department do it for every body. Who changes a call: its focal points, whoever
added it, the body's admins, editors and leads, and HR, management and the IT department.

A call can have two deadlines: some funders ask for a short proposal first. Until it is submitted, its focal
points see the deadlines in their calendar, and the morning email reminds them two weeks and three days
before (staff_email_service.py). When the last one has passed, it waits for them to say how it went.

Bringing in the list the team kept in a sheet: staff_import_service.py.
"""
import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_audience_service import POSTS_FOR_BODY, own_place
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff

NOT_SUBMITTED = ("forthcoming", "available", "pursuing_coordinator", "coordinator_found", "in_consortium", "writing")

# $1 and $2: all bodies, or mine. A focal point whose access is off doesn't count any more
_CALL = """
    SELECT c.*, COALESCE(o.short_name, o.org_name) AS body_name, author.full_name AS author_name, author.email AS author_email,
           (SELECT COALESCE(JSON_AGG(JSON_BUILD_OBJECT('staff_id', s.id, 'full_name', s.full_name, 'email', s.email)
                                     ORDER BY LOWER(s.full_name), s.id), '[]')
            FROM staff_funding_people f JOIN staff_access s ON s.id = f.staff_id WHERE f.call_id = c.id AND s.is_active) AS people
    FROM staff_funding_calls c
    JOIN organizations o ON o.org_id = c.org_id
    LEFT JOIN staff_access author ON author.id = c.author_id
    WHERE ($1 OR c.org_id = ANY($2::uuid[]))
"""
# Those who work for a body, or in one of its departments
_WORKS_THERE = """
    SELECT s.id AS staff_id, s.full_name, s.email, COALESCE(s.org_id, d.org_id) AS org_id
    FROM staff_access s
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    LEFT JOIN staff_departments d ON d.id = p.department_id
    WHERE s.is_active AND COALESCE(s.org_id, d.org_id) IS NOT NULL
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def manages(staff: Staff, org_id: Any) -> bool:
    """Changes every call of this body, and brings in its old list."""
    return staff.sees_all or staff.bodies.get(str(org_id)) in POSTS_FOR_BODY


def next_deadline(call: Any, today: date) -> Optional[date]:
    """The first one that is still to come. If there is none, the last."""
    days = [day for day in (call["deadline"], call["second_deadline"]) if day]
    return next((day for day in days if day >= today), days[-1] if days else None)


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _entry(row, staff: Staff) -> Dict[str, Any]:
    me, people, today = own_address(staff), json.loads(row["people"]), datetime.now(timezone.utc).date()
    mine, following = me is not None and any(p["email"] == me for p in people), next_deadline(row, today)
    return {
        **row, "people": people, "next_deadline": following, "is_mine": mine,
        "passed": row["stage"] in NOT_SUBMITTED and following is not None and following < today,
        "can_edit": mine or manages(staff, row["org_id"]) or (me is not None and row["author_email"] == me),
    }


async def _calls(conn, staff: Staff, extra: str = "", *args) -> List[Dict[str, Any]]:
    rows = await conn.fetch(f"{_CALL} {extra}", staff.sees_all, list(staff.bodies), *args)
    calls = [_entry(row, staff) for row in rows]
    return sorted(calls, key=lambda c: (c["next_deadline"] is None, c["next_deadline"] or date.min, c["title"].lower(), str(c["id"])))


async def of_body(conn, staff: Staff, org_id: Any) -> List[Dict[str, Any]]:
    return await _calls(conn, staff, "AND c.org_id = $3", org_id)


async def mine_to_submit(conn, staff: Staff) -> List[Dict[str, Any]]:
    """The calls I look after that have a deadline and are not submitted yet."""
    return await _calls(
        conn, staff, "AND c.stage = ANY($3::text[]) AND c.deadline IS NOT NULL AND EXISTS (SELECT 1 FROM staff_funding_people f "
        "JOIN staff_access s ON s.id = f.staff_id WHERE f.call_id = c.id AND s.is_active AND s.email = $4)", list(NOT_SUBMITTED), own_address(staff))


async def waiting_for_me(conn, staff: Staff) -> int:
    return sum(call["passed"] for call in await mine_to_submit(conn, staff))


async def overview(conn, staff: Staff) -> Dict[str, Any]:
    people = await conn.fetch(f"{_WORKS_THERE} AND ($1 OR COALESCE(s.org_id, d.org_id) = ANY($2::uuid[])) ORDER BY LOWER(s.full_name), s.id",
                              staff.sees_all, list(staff.bodies))
    bodies = [body["org_id"] for body in await area.bodies(conn, staff)]
    return {"calls": await _calls(conn, staff), "people": [{**person, "is_me": person["email"] == own_address(staff)} for person in people],
            "can_import": [org_id for org_id in bodies if manages(staff, org_id)]}


async def _one(conn, staff: Staff, call_id: Any, *, to_change: bool = False) -> Dict[str, Any]:
    found = await _calls(conn, staff, "AND c.id = $3", call_id)
    if not found:
        raise _refuse(404, "This call is not on the list any more, or it isn't of your body.")
    if to_change and not found[0]["can_edit"]:
        raise _refuse(403, "Only its focal points, the person who added it, and the admins, editors and leads can change this call.")
    return found[0]


# ----------------------------------------------------------------------
# Adding, changing and removing
# ----------------------------------------------------------------------
def _checked(values: Dict[str, Any]) -> Dict[str, Any]:
    first, second = values["deadline"], values["second_deadline"]
    if second and not first:
        raise _refuse(400, "Fill in the first deadline too. If there is only one, it is the first.")
    if second and second <= first:
        raise _refuse(400, "The second deadline has to be after the first.")
    return values


async def _set_people(conn, call_id: Any, org_id: Any, people: List[Any], before: List[Dict[str, Any]]) -> None:
    """The focal points. Someone who already is one can stay, also when they work for another body now."""
    wanted, known = {str(p) for p in people}, {str(p["staff_id"]) for p in before}
    there = await conn.fetch(f"SELECT staff_id FROM ({_WORKS_THERE}) w WHERE org_id = $1 AND staff_id = ANY($2::uuid[])", org_id, list(wanted))
    if wanted - known - {str(row["staff_id"]) for row in there}:
        raise _refuse(400, "Choose focal points who work for this body.")
    await conn.execute("DELETE FROM staff_funding_people WHERE call_id = $1", call_id)
    await conn.execute("INSERT INTO staff_funding_people (call_id, staff_id) SELECT $1, UNNEST($2::uuid[])", call_id, list(wanted))


async def _log(conn, staff: Staff, action: str, call: Dict[str, Any], **more) -> None:
    await area.log(conn, staff, action, {"call": call["title"], "body": call["body_name"], **more}, target_type="staff_funding_call", target_id=str(call["id"]))


async def add(conn, staff: Staff, *, org_id: Any, people: List[Any], **values) -> Dict[str, Any]:
    await area.body(conn, staff, str(org_id))  # one of the main bodies, and I work for it
    columns = {"org_id": org_id, "author_id": await own_place(conn, staff, org_id), **_checked(values)}
    async with conn.transaction():
        call_id = await conn.fetchval(
            f"INSERT INTO staff_funding_calls ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
            *columns.values())
        await _set_people(conn, call_id, org_id, people, [])
        added = await _one(conn, staff, call_id)
        await _log(conn, staff, "staff.funding_added", added, stage=added["stage"])
    return added


async def edit(conn, staff: Staff, call_id: str, *, people: List[Any], **values) -> Dict[str, Any]:
    """Everything but the stage, so that a form that was open for a while doesn't turn it back."""
    before, columns = await _one(conn, staff, call_id, to_change=True), _checked(values)
    async with conn.transaction():
        await conn.execute(
            f"UPDATE staff_funding_calls SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}, edited_at = NOW() WHERE id = $1",
            call_id, *columns.values())
        await _set_people(conn, call_id, before["org_id"], people, before["people"])
        after = await _one(conn, staff, call_id)
        await _log(conn, staff, "staff.funding_changed", after)
    return after


async def set_stage(conn, staff: Staff, call_id: str, stage: str) -> Dict[str, Any]:
    before = await _one(conn, staff, call_id, to_change=True)
    if before["stage"] == stage:
        return before
    await conn.execute("UPDATE staff_funding_calls SET stage = $2, edited_at = NOW() WHERE id = $1", call_id, stage)
    await _log(conn, staff, "staff.funding_stage", before, stage=stage, before=before["stage"])
    return await _one(conn, staff, call_id)


async def remove(conn, staff: Staff, call_id: str) -> None:
    call = await _one(conn, staff, call_id, to_change=True)
    await conn.execute("DELETE FROM staff_funding_calls WHERE id = $1", call_id)
    await _log(conn, staff, "staff.funding_removed", call)
