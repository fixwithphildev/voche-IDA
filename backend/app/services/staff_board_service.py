"""
The board room (migration 034): the papers, minutes and resolutions of the board.

Only the members of the board come in, whatever their role is: not HR, not management and not the IT
department, unless they are on the board themselves. The IT department says who is on it (staff_service.py),
and which of them keep the papers: they add, change and remove.

VOCHE keeps the texts and the links. A file stays where the board keeps it, and that place decides who can open it.
"""
from datetime import datetime
from typing import Any, Dict, List

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_audience_service import AUTHOR, own_place
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff

# $1 is my address. Not what I added myself
_IS_NEW = "COALESCE(n.created_at > COALESCE(reader.board_seen_at, reader.created_at), FALSE) AND author.email IS DISTINCT FROM $1"
_ITEMS = f"""
    SELECT n.*, author.full_name AS author_name, {_IS_NEW} AS is_new
    FROM staff_board_items n {AUTHOR} LEFT JOIN staff_logins reader ON reader.email = $1
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def _members_only(staff: Staff) -> None:
    if staff.board == "no":
        raise _refuse(403, "The board room is only for the members of the board.")


def _keepers_only(staff: Staff) -> None:
    _members_only(staff)
    if staff.board != "keeps":
        raise _refuse(403, "Only those who keep the papers of the board can do this.")


async def new_items(conn, staff: Staff) -> List[Dict[str, Any]]:
    """What was added since they last opened the board room."""
    if staff.board == "no":
        return []
    return [dict(row) for row in await conn.fetch(f"{_ITEMS} WHERE {_IS_NEW} ORDER BY n.created_at, n.id", own_address(staff))]


async def room(conn, staff: Staff) -> Dict[str, Any]:
    _members_only(staff)
    as_of = await conn.fetchval("SELECT NOW()")
    members = await conn.fetch(
        "SELECT DISTINCT ON (email) id AS staff_id, full_name, board = 'keeps' AS keeps, email = $1 AS is_me FROM staff_access "
        "WHERE is_active AND board <> 'no' ORDER BY email, board, id", own_address(staff))
    return {
        "items": [dict(row) for row in await conn.fetch(f"{_ITEMS} ORDER BY n.dated DESC, n.created_at DESC, n.id", own_address(staff))],
        "members": sorted(map(dict, members), key=lambda member: member["full_name"].casefold()),
        "can_edit": staff.board == "keeps", "as_of": as_of,
    }


async def seen(conn, staff: Staff, as_of: datetime) -> None:
    """They have read the list as it was then, so what came later stays new."""
    _members_only(staff)
    await conn.execute("UPDATE staff_logins SET board_seen_at = GREATEST(board_seen_at, LEAST($2, NOW())) WHERE id = $1", staff.login_id, as_of)


async def _one(conn, staff: Staff, item_id: str) -> Dict[str, Any]:
    row = await conn.fetchrow(f"{_ITEMS} WHERE n.id = $2", own_address(staff), item_id)
    if not row:
        raise _refuse(404, "This is not in the board room any more.")
    return dict(row)


def _checked(kind: str, values: Dict[str, Any]) -> Dict[str, Any]:
    if not values["text"] and not values["link"]:
        raise _refuse(400, "Write a text, or give a link.")
    if kind != "resolution":
        return {**values, "outcome": None}
    if not values["outcome"]:
        raise _refuse(400, "Say if the resolution is proposed, adopted or rejected.")
    return values


async def _log(conn, staff: Staff, action: str, item: Dict[str, Any]) -> None:
    """Only what kind of thing it was: the audit log is for others than the board."""
    await area.log(conn, staff, action, {"kind": item["kind"]}, target_type="staff_board_item", target_id=str(item["id"]))


async def add(conn, staff: Staff, *, kind: str, **values) -> Dict[str, Any]:
    _keepers_only(staff)
    columns = {"kind": kind, "author_id": await own_place(conn, staff), **_checked(kind, values)}
    item_id = await conn.fetchval(
        f"INSERT INTO staff_board_items ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
        *columns.values())
    added = await _one(conn, staff, str(item_id))
    await _log(conn, staff, "staff.board_item_added", added)
    return added


async def edit(conn, staff: Staff, item_id: str, values: Dict[str, Any]) -> Dict[str, Any]:
    _keepers_only(staff)
    before = await _one(conn, staff, item_id)
    columns = {name: value for name, value in _checked(before["kind"], values).items() if value != before[name]}
    if not columns:
        return before
    await conn.execute(
        f"UPDATE staff_board_items SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}, edited_at = NOW() WHERE id = $1",
        item_id, *columns.values())
    after = await _one(conn, staff, item_id)
    await _log(conn, staff, "staff.board_item_changed", after)
    return after


async def remove(conn, staff: Staff, item_id: str) -> None:
    _keepers_only(staff)
    item = await _one(conn, staff, item_id)
    await conn.execute("DELETE FROM staff_board_items WHERE id = $1", item_id)
    await _log(conn, staff, "staff.board_item_removed", item)
