"""
The handbook and the links of the staff (migration 028): policies, courses, reports, templates, Drive
folders and Slack channels. Who has finished a course: staff_learning_service.py.

Who sees them, and who can add them for whom: staff_audience_service.py. Only HR and the IT
department keep the handbook and the policies. A link belongs to those it is for and not to
whoever added it, so everyone who could add it can also change and remove it.

VOCHE only keeps the link. Google Drive and Slack decide who can open it.
"""
from typing import Any, Dict, List

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_audience_service import FOR_ME, JOINS, audiences, can_post, reader
from app.services.staff_service import Staff


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


async def _links(conn, staff: Staff, mine: List[Dict[str, Any]], extra: str = "", *args) -> List[Dict[str, Any]]:
    rows = await conn.fetch(
        f"""
        SELECT n.id, n.kind, n.org_id, n.department_id, n.title, n.text, n.link, n.version, n.dated,
               COALESCE(body.short_name, body.org_name) AS body_name, team.name AS department_name
        FROM staff_links n {JOINS} WHERE {FOR_ME} {extra}
        ORDER BY n.org_id IS NOT NULL, body.created_at, body.org_name, LOWER(team.name) NULLS FIRST, LOWER(n.title), n.id
        """, *reader(staff), *args)
    places = {(a["org_id"], a["department_id"]) for a in mine}
    return [{**row, "can_edit": (row["org_id"], row["department_id"]) in places and (staff.runs_all or row["kind"] != "policy")}
            for row in rows]


async def links(conn, staff: Staff) -> Dict[str, Any]:
    mine = await audiences(conn, staff)
    return {"links": await _links(conn, staff, mine), "audiences": mine, "can_add_policies": staff.runs_all}


async def _one(conn, staff: Staff, link_id: str) -> Dict[str, Any]:
    found = await _links(conn, staff, await audiences(conn, staff), "AND n.id = $5", link_id)
    if not found:
        raise _refuse(404, "This link is not there any more, or it isn't for you.")
    if not found[0]["can_edit"]:
        raise _refuse(403, "Only HR and the IT department can change the handbook and the policies." if found[0]["kind"] == "policy"
                      else "You can't change this link.")
    return found[0]


def _checked(kind: str, values: Dict[str, Any]) -> Dict[str, Any]:
    values = {name: value or None for name, value in values.items()}
    if kind != "policy":
        return {**values, "version": None, "dated": None}
    if not values["dated"]:
        raise _refuse(400, "Give the date of this version.")
    return values


async def _log(conn, staff: Staff, action: str, link: Dict[str, Any]) -> None:
    """What it is and for whom, not the link itself: others read the audit log than the links."""
    about = {"kind": link["kind"], "body": link["body_name"] or "Everyone",
             **({"department": link["department_name"]} if link["department_name"] else {})}
    await area.log(conn, staff, action, about, target_type="staff_link", target_id=str(link["id"]))


async def add(conn, staff: Staff, *, kind: str, org_id: Any, department_id: Any, **values) -> Dict[str, Any]:
    if kind == "policy" and not staff.runs_all:
        raise _refuse(403, "Only HR and the IT department can add to the handbook and the policies.")
    if not await can_post(conn, staff, org_id, department_id):
        raise _refuse(403, "You can't add links for them.")
    columns = {"kind": kind, "org_id": org_id, "department_id": department_id, **_checked(kind, values)}
    link_id = await conn.fetchval(
        f"INSERT INTO staff_links ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
        *columns.values())
    added = await _one(conn, staff, str(link_id))
    await _log(conn, staff, "staff.link_added", added)
    return added


async def edit(conn, staff: Staff, link_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    before = await _one(conn, staff, link_id)
    columns = _checked(before["kind"], values)
    await conn.execute(
        f"UPDATE staff_links SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}, edited_at = NOW() WHERE id = $1",
        link_id, *columns.values())
    after = await _one(conn, staff, link_id)
    await _log(conn, staff, "staff.link_changed", after)
    return after


async def remove(conn, staff: Staff, link_id: str) -> None:
    link = await _one(conn, staff, link_id)
    await conn.execute("DELETE FROM staff_links WHERE id = $1", link_id)
    await _log(conn, staff, "staff.link_removed", link)
