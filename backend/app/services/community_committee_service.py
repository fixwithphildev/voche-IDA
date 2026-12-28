"""
Committees, boards and teams inside a community: making, closing and opening them again.

What happens in one, and who may do what there, is the same as in any community: community_space_service.
"""
import logging
import re
import secrets
import unicodedata
from typing import Any, Dict, List

from app.core.errors import ApprovalError
from app.core.roles import is_admin
from app.schemas.notification import NotificationType
from app.services.community_space_service import count_waiting, managed, name_is_free, record
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def _free_address(conn, community: str, name: str) -> str:
    """ "One Health Committee" in ida: ida-one-health-committee. With a few random letters when that is taken."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "committee"  # nothing is left of a name in Arabic
    address = f"{community}-{words}"[:50].rstrip("-")
    if await conn.fetchval("SELECT EXISTS (SELECT 1 FROM communities WHERE slug = $1)", address):
        address = f"{address}-{secrets.token_hex(3)}"
    return address


async def create(conn, slug: str, manager: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    """values: name, description, visibility and joining."""
    async with conn.transaction():
        parent = (await managed(conn, slug, manager, lock=True)).community
        if parent["parent_id"]:
            raise ApprovalError(400, "IS_A_COMMITTEE", "A committee can't have committees of its own")
        if parent["visibility"] == "hidden":
            raise ApprovalError(409, "IS_HIDDEN", "A hidden community can't have committees")
        await name_is_free(conn, parent["community_id"], values["name"])
        committee = dict(await conn.fetchrow(
            """
            INSERT INTO communities (parent_id, slug, name, description, type, visibility, joining, colour)
            VALUES ($1, $2, $3, $4, 'general', $5, $6, $7) RETURNING community_id, slug, name
            """,
            parent["community_id"], await _free_address(conn, parent["slug"], values["name"]), values["name"],
            values["description"], values["visibility"],
            "invite" if values["visibility"] == "hidden" else values["joining"], parent["colour"],
        ))
        await conn.execute(
            "INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, 'owner')",
            committee["community_id"], manager["id"],
        )
        await record(conn, manager, committee, "committee_created", inside=parent["name"], visibility=values["visibility"])
    return committee


async def close(conn, slug: str, manager: Dict[str, Any]) -> None:
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        committee = access.community
        if not committee["parent_id"]:
            raise ApprovalError(400, "NOT_A_COMMITTEE", "Only a committee can be closed")
        if not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", f"Only its owners and the admins of {committee['parent_name']} can close it")
        # What waits would stay in the lists of the VOCHE Team, and nobody could decide about it any more
        if any((await count_waiting(conn, committee["community_id"])).values()):
            raise ApprovalError(409, "SOMETHING_WAITS", "Decide first about what is waiting for approval")
        await conn.execute(
            "UPDATE communities SET is_active = FALSE, invite_token = NULL, invite_expires_at = NULL, updated_at = NOW() "
            "WHERE community_id = $1",
            committee["community_id"],
        )
        await record(conn, manager, committee, "committee_closed", inside=committee["parent_name"])
    try:
        members = await conn.fetch(
            "SELECT user_id FROM community_members WHERE community_id = $1 AND status = 'active' AND user_id <> $2",
            committee["community_id"], manager["id"],
        )
        await NotificationService(conn).notify_bulk([str(m["user_id"]) for m in members], NotificationType.COMMUNITY_UPDATE, {
            "title": f"{committee['name']} is closed",
            "message": f"The {committee['name']} of {committee['parent_name']} was closed. Its discussions, events and "
                       "resources can't be opened any more.",
            "link": f"/community/{committee['parent_slug']}",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the members of {committee['name']} that it is closed: {e}")


# A hidden one that was closed is still a secret: only VOCHE admins see it ($2) here
_CLOSED = "parent_id = $1 AND NOT is_active AND (visibility <> 'hidden' OR $2)"


async def list_closed(conn, slug: str, manager: Dict[str, Any]) -> List[Dict[str, Any]]:
    parent = (await managed(conn, slug, manager)).community
    rows = await conn.fetch(
        f"SELECT slug, name FROM communities WHERE {_CLOSED} ORDER BY LOWER(name)", parent["community_id"], is_admin(manager)
    )
    return [dict(row) for row in rows]


async def reopen(conn, slug: str, committee: str, manager: Dict[str, Any]) -> None:
    """With the same members and everything that was in it."""
    async with conn.transaction():
        parent = (await managed(conn, slug, manager, lock=True)).community
        row = await conn.fetchrow(
            f"UPDATE communities SET is_active = TRUE, updated_at = NOW() WHERE {_CLOSED} AND slug = $3 RETURNING community_id, name",
            parent["community_id"], is_admin(manager), committee,
        )
        if not row:
            raise ApprovalError(404, "NOT_FOUND", "We couldn't find this committee")
        await record(conn, manager, dict(row), "committee_reopened", inside=parent["name"])
