"""
Projects (migration 033): who leads each one, who works on it, until when, and whether it goes well.

Everyone who works for a body sees all its projects, across the departments, and everyone sees those of all bodies
together. Who starts one: those who can post for the body (staff_audience_service.py). They choose who leads it, also
someone who only looks at the rest of the body, and which department runs it.

  green  on track
  amber  needs attention
  red    needs help

The leads say how it is going, in an update: how far it is, one of these colours, and what is wrong if it isn't green.
Everyone who sees the project reads the updates. The leads also change the project and give its tasks, and so do
whoever started it and those who can start one for the same body. Only these last two remove it, so that a project
that goes badly doesn't just disappear.

It waits for its leads when the deadline has passed, and when nobody has said how a running project goes for a month.

A task of a project is a task in the list of the person who does it. They say themselves when it is done
(staff_task_service.py). When the project is removed, it stays with them.
"""
import json
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.staff_audience_service import AUTHOR, JOINS, audiences, own_place, readers
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff
from app.services.staff_task_service import _today

NOT_OVER = ("planned", "running", "on_hold")
QUIET_AFTER = timedelta(days=30)

_IS_MINE = """
    EXISTS (SELECT 1 FROM staff_project_people w JOIN staff_access s ON s.id = w.staff_id
            WHERE w.project_id = n.id AND s.is_active AND s.email = $3)
"""
# What I see. $1 and $2: all bodies, or mine. $3 my address: also a project I work on for another body.
# People whose access is off don't count any more
_PROJECT = f"""
    SELECT n.*, COALESCE(body.short_name, body.org_name) AS body_name, team.name AS department_name,
           author.full_name AS author_name, author.email AS author_email,
           said.text AS update_text, said.full_name AS updated_by_name, COALESCE(said.created_at, n.created_at) AS updated_at,
           (SELECT COUNT(*) FROM staff_tasks t WHERE t.project_id = n.id) AS tasks,
           (SELECT COUNT(*) FROM staff_tasks t WHERE t.project_id = n.id AND t.status = 'done') AS tasks_done,
           (SELECT COALESCE(JSON_AGG(JSON_BUILD_OBJECT('staff_id', s.id, 'full_name', s.full_name, 'email', s.email, 'leads', w.leads)
                                     ORDER BY w.leads DESC, LOWER(s.full_name), s.id), '[]')
            FROM staff_project_people w JOIN staff_access s ON s.id = w.staff_id WHERE w.project_id = n.id AND s.is_active) AS people
    FROM staff_projects n {JOINS} {AUTHOR}
    LEFT JOIN LATERAL (
        SELECT u.text, u.created_at, s.full_name FROM staff_project_updates u LEFT JOIN staff_access s ON s.id = u.author_id
        WHERE u.project_id = n.id AND u.stage IS NOT NULL ORDER BY u.created_at DESC, u.id LIMIT 1) said ON TRUE
    WHERE ($1 OR n.org_id IS NULL OR n.org_id = ANY($2::uuid[]) OR {_IS_MINE})
"""
_TASK = """
    SELECT t.id, t.staff_id, s.full_name, s.email, NOT s.is_active AS has_left, t.title, t.due_date, t.status, t.done_at
    FROM staff_tasks t JOIN staff_access s ON s.id = t.staff_id WHERE t.project_id = $1 ORDER BY t.due_date, t.created_at, t.id
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


async def _places(conn, staff: Staff) -> List[Dict[str, Any]]:
    """The bodies I can start a project for, all of them together first."""
    return [{name: place[name] for name in ("org_id", "body_name")} for place in await audiences(conn, staff) if not place["department_id"]]


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
async def _projects(conn, staff: Staff, extra: str = "", *args) -> List[Dict[str, Any]]:
    """By deadline."""
    rows = await conn.fetch(f"{_PROJECT} {extra}", staff.sees_all, list(staff.bodies), own_address(staff), *args)
    me, today = own_address(staff), _today()
    places = {place["org_id"] for place in await _places(conn, staff)} if rows else set()
    found = []
    for row in rows:
        people = [{**person, "is_me": me is not None and person["email"] == me} for person in json.loads(row["people"])]
        mine = [person for person in people if person["is_me"]]
        leads = any(person["leads"] for person in mine)
        passed = row["stage"] in NOT_OVER and row["deadline"] is not None and row["deadline"] < today
        quiet = row["stage"] == "running" and row["updated_at"].date() < today - QUIET_AFTER
        may_remove = row["org_id"] in places or (me is not None and row["author_email"] == me)
        found.append({**row, "people": people, "is_mine": bool(mine), "is_lead": leads, "passed": passed, "quiet": quiet,
                      "waiting": leads and (passed or quiet), "can_edit": leads or may_remove, "can_remove": may_remove})
    return sorted(found, key=lambda p: (p["deadline"] is None, p["deadline"] or date.min, p["title"].casefold(), str(p["id"])))


async def mine(conn, staff: Staff) -> List[Dict[str, Any]]:
    """Those I work on, until they are over."""
    return await _projects(conn, staff, f"AND n.stage = ANY($4::text[]) AND {_IS_MINE}", list(NOT_OVER))


async def waiting_for_me(conn, staff: Staff) -> int:
    return sum(project["waiting"] for project in await mine(conn, staff))


async def overview(conn, staff: Staff) -> Dict[str, Any]:
    return {"projects": await _projects(conn, staff), "places": await _places(conn, staff)}


async def _one(conn, staff: Staff, project_id: Any, *, to: Optional[str] = None) -> Dict[str, Any]:
    """to: "edit" or "remove" it."""
    if to:
        await conn.execute("SELECT 1 FROM staff_projects WHERE id = $1 FOR UPDATE", project_id)
    found = await _projects(conn, staff, "AND n.id = $4", project_id)
    if not found:
        raise _refuse(404, "This project was removed, or it isn't of your body.")
    if to == "edit" and not found[0]["can_edit"]:
        raise _refuse(403, "Only its leads, the person who started it, and the admins, editors and leads of the body can do this.")
    if to == "remove" and not found[0]["can_remove"]:
        raise _refuse(403, "Only the person who started this project, and the admins, editors and leads of the body can remove it.")
    return found[0]


async def project(conn, staff: Staff, project_id: Any) -> Dict[str, Any]:
    """With its tasks, and what was said about it, newest first."""
    found = await _one(conn, staff, project_id)
    updates = await conn.fetch(
        "SELECT u.id, a.full_name AS author_name, u.stage, u.health, u.text, u.created_at FROM staff_project_updates u "
        "LEFT JOIN staff_access a ON a.id = u.author_id WHERE u.project_id = $1 ORDER BY u.created_at DESC, u.id", found["id"])
    return {**found, "updates": [dict(row) for row in updates], "items": await tasks.as_items(conn, staff, await conn.fetch(_TASK, found["id"]))}


async def _check_place(conn, staff: Staff, org_id: Any) -> None:
    if not any(place["org_id"] == org_id for place in await _places(conn, staff)):
        raise _refuse(403, "Admins, editors and leads start projects for their body. For all bodies together, HR, management and the IT department do it.")


async def _check_department(conn, org_id: Any, department_id: Any) -> None:
    if department_id and not await conn.fetchval("SELECT 1 FROM staff_departments WHERE id = $1 AND org_id = $2", department_id, org_id):
        raise _refuse(400, "Choose a department of this body.")


async def people(conn, staff: Staff, org_id: Any, project_id: Any = None) -> List[Dict[str, Any]]:
    """Who can work on a project of this body, or on this project: for those who can start or change it."""
    if project_id:
        org_id = (await _one(conn, staff, project_id, to="edit"))["org_id"]
    else:
        await _check_place(conn, staff, org_id)
    return [{**row, "is_me": row["email"] == own_address(staff)} for row in await readers(conn, org_id)]


# ----------------------------------------------------------------------
# Starting, changing and removing
# ----------------------------------------------------------------------
async def _log(conn, staff: Staff, action: str, about: Dict[str, Any], **more) -> None:
    await area.log(conn, staff, action, {"project": about["title"], "body": about["body_name"] or "All bodies", **more},
                   target_type="staff_project", target_id=str(about["id"]))


async def _set_people(conn, about: Dict[str, Any], leads: List[Any], team: List[Any]) -> None:
    """Someone who works on it already can stay, also when they work for another body now."""
    leading, known = {str(staff_id) for staff_id in leads}, {str(person["staff_id"]) for person in about["people"]}
    chosen = leading | {str(staff_id) for staff_id in team}
    if chosen - known - {str(row["staff_id"]) for row in await readers(conn, about["org_id"])}:
        raise _refuse(400, f"Choose people who work for {about['body_name'] or 'one of the bodies'}.")
    await conn.execute("DELETE FROM staff_project_people WHERE project_id = $1", about["id"])
    await conn.executemany("INSERT INTO staff_project_people (project_id, staff_id, leads) VALUES ($1, $2, $3)",
                           [(about["id"], staff_id, staff_id in leading) for staff_id in chosen])


async def _say(conn, staff: Staff, about: Dict[str, Any], *, text: Optional[str], stage: Optional[str] = None, health: Optional[str] = None) -> None:
    await conn.execute("INSERT INTO staff_project_updates (project_id, author_id, stage, health, text) VALUES ($1, $2, $3, $4, $5)",
                       about["id"], await own_place(conn, staff, about["org_id"]), stage, health, text)


async def add(conn, staff: Staff, *, org_id: Any, department_id: Any, leads: List[Any], team: List[Any], **values) -> Dict[str, Any]:
    await _check_place(conn, staff, org_id)
    await _check_department(conn, org_id, department_id)
    columns = {"org_id": org_id, "department_id": department_id, "author_id": await own_place(conn, staff, org_id), **values}
    async with conn.transaction():
        project_id = await conn.fetchval(
            f"INSERT INTO staff_projects ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
            *columns.values())
        added = await _one(conn, staff, project_id)
        await _set_people(conn, added, leads, team)
        await _log(conn, staff, "staff.project_added", added)
    return await project(conn, staff, project_id)


def _new_deadline(before: Optional[date], after: Optional[date]) -> str:
    was = f" (it was {before:%d %b %Y})" if before else ""
    return f"New deadline: {after:%d %b %Y}{was}" if after else f"No deadline any more{was}"


async def edit(conn, staff: Staff, project_id: str, *, department_id: Any, deadline: Optional[date], leads: List[Any], team: List[Any], **values) -> Dict[str, Any]:
    """Everything but how it is going, and the body."""
    async with conn.transaction():
        before = await _one(conn, staff, project_id, to="edit")
        await _check_department(conn, before["org_id"], department_id)
        columns = {"department_id": department_id, "deadline": deadline, **values}
        await conn.execute(
            f"UPDATE staff_projects SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}, edited_at = NOW() WHERE id = $1",
            project_id, *columns.values())
        await _set_people(conn, before, leads, team)
        if deadline != before["deadline"]:
            await _say(conn, staff, before, text=_new_deadline(before["deadline"], deadline))
        await _log(conn, staff, "staff.project_changed", {**before, **values})
    return await project(conn, staff, project_id)


async def update(conn, staff: Staff, project_id: str, *, stage: str, health: str, text: Optional[str]) -> Dict[str, Any]:
    """How it is going now. Also when nothing has changed: then others know that this still holds."""
    if stage not in NOT_OVER:
        health = "green"  # it doesn't say anything any more
    async with conn.transaction():
        before = await _one(conn, staff, project_id, to="edit")
        if not text and health != "green":
            raise _refuse(400, "Write what is wrong, and what would help.")
        if not text and stage in ("on_hold", "stopped") and stage != before["stage"]:
            raise _refuse(400, "Write why, so that others understand it.")
        await conn.execute("UPDATE staff_projects SET stage = $2, health = $3 WHERE id = $1", project_id, stage, health)
        await _say(conn, staff, before, stage=stage, health=health, text=text)
        await _log(conn, staff, "staff.project_updated", before, stage=stage, health=health)
    return await project(conn, staff, project_id)


async def remove(conn, staff: Staff, project_id: str) -> None:
    """The tasks stay with the people who do them."""
    async with conn.transaction():
        found = await _one(conn, staff, project_id, to="remove")
        await conn.execute("DELETE FROM staff_projects WHERE id = $1", project_id)
        await _log(conn, staff, "staff.project_removed", found)


# ----------------------------------------------------------------------
# Tasks: whoever can change the project, for someone who works on it
# ----------------------------------------------------------------------
async def add_task(conn, staff: Staff, project_id: str, *, staff_id: Any, title: str, due_date: date) -> Dict[str, Any]:
    async with conn.transaction():
        found = await _one(conn, staff, project_id, to="edit")
        if found["stage"] not in NOT_OVER:
            raise _refuse(409, "This project is over. Say that it is running again before you add a task.")
        if str(staff_id) not in {person["staff_id"] for person in found["people"]}:
            raise _refuse(400, "Choose someone who works on this project.")
        await tasks.add_item(conn, staff, "project", project_id, staff_id=staff_id, title=title, due_date=due_date)
    return await project(conn, staff, project_id)


async def edit_task(conn, staff: Staff, project_id: str, task_id: str, *, title: str, due_date: date) -> Dict[str, Any]:
    async with conn.transaction():
        await _one(conn, staff, project_id, to="edit")
        await tasks.edit_item(conn, staff, "project", project_id, task_id, title=title, due_date=due_date)
    return await project(conn, staff, project_id)


async def remove_task(conn, staff: Staff, project_id: str, task_id: str) -> Dict[str, Any]:
    async with conn.transaction():
        await _one(conn, staff, project_id, to="edit")
        await tasks.remove_item(conn, staff, "project", project_id, task_id)
    return await project(conn, staff, project_id)
