"""
What the staff learn (migration 036): the learning goals of someone's agreement, the courses, and what they have finished.

  goals     from their newest approved agreement. They stay there, and here someone says when they reached one
  courses   links of that kind (staff_link_service.py), for those they are for
  records   a goal reached, a course finished, or a training of their own, with the day and the certificate

People keep their own records, and nobody confirms them. Their lead, HR and management can see them.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

import asyncpg
from fastapi import HTTPException

from app.services import staff_link_service as links
from app.services import staff_service as area
from app.services.staff_audience_service import own_place
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


async def _courses(conn, staff: Staff) -> List[Dict[str, Any]]:
    return [link for link in (await links.links(conn, staff))["links"] if link["kind"] == "course"]


async def learning(conn, staff: Staff) -> Dict[str, Any]:
    """My own first, then those whose lead I am, or everyone for HR and management."""
    me = own_address(staff)
    people = await conn.fetch(
        f"""
        SELECT s.id AS staff_id, s.full_name, COALESCE(o.short_name, o.org_name) AS body_name, d.name AS department_name,
               s.email = $2 AS is_mine, a.id AS agreement_id, a.learning_goals
        FROM staff_access s {WORKPLACE}
        LEFT JOIN LATERAL (SELECT id, learning_goals FROM staff_agreements WHERE staff_id = s.id AND status = 'approved'
                           ORDER BY hr_signed_at DESC, id LIMIT 1) a ON TRUE
        WHERE s.is_active AND ($1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2)
        ORDER BY s.email IS NOT DISTINCT FROM $2 DESC, LOWER(s.full_name), s.id
        """, staff.sees_records, me)
    records: Dict[Any, List[Dict[str, Any]]] = {}
    for row in await conn.fetch(
            "SELECT id, staff_id, agreement_id, goal, course_id, title, finished_on, text, link FROM staff_learning "
            "WHERE staff_id = ANY($1::uuid[]) ORDER BY finished_on DESC, created_at DESC, id", [p["staff_id"] for p in people]):
        records.setdefault(row["staff_id"], []).append(dict(row))
    return {
        "courses": await _courses(conn, staff),
        "can_record": me is not None,
        "people": [{
            **{name: p[name] for name in ("staff_id", "full_name", "body_name", "department_name")}, "is_mine": bool(p["is_mine"]),
            "records": records.get(p["staff_id"], []),
            "goals": [{
                **goal, "agreement_id": p["agreement_id"], "number": number,
                "finished_on": next((r["finished_on"] for r in records.get(p["staff_id"], [])
                                     if (r["agreement_id"], r["goal"]) == (p["agreement_id"], number)), None),
            } for number, goal in enumerate(json.loads(p["learning_goals"] or "[]"))],
        } for p in people],
    }


def _not_ahead(finished_on: Any) -> None:
    if finished_on > (datetime.now(timezone.utc) + timedelta(days=1)).date():  # today, in every time zone
        raise _refuse(400, "The day you finished it can't be in the future.")


async def _goal(conn, staff: Staff, agreement_id: UUID, number: int) -> Dict[str, Any]:
    row = await conn.fetchrow(
        "SELECT a.staff_id, a.learning_goals FROM staff_agreements a JOIN staff_access s ON s.id = a.staff_id "
        "WHERE a.id = $1 AND a.status = 'approved' AND s.email = $2 AND s.is_active", agreement_id, own_address(staff))
    goals = json.loads(row["learning_goals"]) if row else []
    if number >= len(goals):
        raise _refuse(404, "This learning goal is not in an approved agreement of yours.")
    return {"staff_id": row["staff_id"], "agreement_id": agreement_id, "goal": number, "title": goals[number]["goal"]}


async def _course(conn, staff: Staff, course_id: UUID) -> Dict[str, Any]:
    course = next((c for c in await _courses(conn, staff) if c["id"] == course_id), None)
    if not course:
        raise _refuse(404, "This course is not there any more, or it isn't for you.")
    return {"staff_id": await own_place(conn, staff, course["org_id"]), "course_id": course_id, "title": course["title"]}


async def _log(conn, staff: Staff, action: str, record: Any) -> None:
    kind = "goal" if record["goal"] is not None else "course" if record["course_id"] else "training"
    await area.log(conn, staff, action, {"kind": kind}, target_type="staff_learning", target_id=str(record["id"]))


async def add(conn, staff: Staff, *, agreement_id: Optional[UUID], goal: Optional[int], course_id: Optional[UUID], title: Optional[str],
              **values) -> None:
    if own_address(staff) is None:
        raise _refuse(403, "Sign in with your own staff login to keep a record of what you learn.")
    _not_ahead(values["finished_on"])
    if agreement_id:
        about = await _goal(conn, staff, agreement_id, goal)
    elif course_id:
        about = await _course(conn, staff, course_id)
    else:
        about = {"staff_id": await own_place(conn, staff), "title": title}
    columns = {**about, **values}
    try:
        row = await conn.fetchrow(
            f"INSERT INTO staff_learning ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING *",
            *columns.values())
    except asyncpg.UniqueViolationError:
        raise _refuse(409, "You have already marked this goal as reached.")
    await _log(conn, staff, "staff.learning_added", row)


async def _mine(conn, staff: Staff, record_id: str):
    row = await conn.fetchrow("SELECT r.* FROM staff_learning r JOIN staff_access s ON s.id = r.staff_id WHERE r.id = $1 AND s.email = $2",
                              record_id, own_address(staff))
    if not row:
        raise _refuse(404, "This is not on your list of what you have finished.")
    return row


async def edit(conn, staff: Staff, record_id: str, *, title: Optional[str], **values) -> None:
    before = await _mine(conn, staff, record_id)
    _not_ahead(values["finished_on"])
    # The name of a goal or a course stays as it was
    if before["goal"] is None and before["course_id"] is None and title:
        values["title"] = title
    await conn.execute(f"UPDATE staff_learning SET {', '.join(f'{name} = ${i}' for i, name in enumerate(values, start=2))} WHERE id = $1",
                       record_id, *values.values())
    await _log(conn, staff, "staff.learning_changed", before)


async def remove(conn, staff: Staff, record_id: str) -> None:
    record = await _mine(conn, staff, record_id)
    await conn.execute("DELETE FROM staff_learning WHERE id = $1", record_id)
    await _log(conn, staff, "staff.learning_removed", record)
