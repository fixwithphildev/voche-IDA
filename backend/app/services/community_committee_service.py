"""
Committees, boards and teams inside a community, and working groups inside a community or a committee: making, closing
and opening them again, and finishing a working group. A VOCHE admin can close a whole community in the same way, and the
last community that runs a joint space can close that (community_joint_service).

What happens in one, and who may do what there, is the same as in any community: community_space_service.
Finished: the work is done, everyone in it can still read it. Closed: nobody can open it any more.
"""
import logging
import re
import secrets
import unicodedata
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin
from app.schemas.notification import NotificationType
from app.services import community_chat
from app.services.community_space_service import check_due_on, count_waiting, managed, name_is_free, partners_of, record
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def free_address(conn, community: Optional[str], name: str) -> str:
    """ "One Health Committee" in ida: ida-one-health-committee. With a few random letters when that is taken."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "space"  # nothing is left of a name in Arabic
    address = (f"{community}-{words}" if community else words)[:50].rstrip("-")
    if await conn.fetchval("SELECT EXISTS (SELECT 1 FROM communities WHERE slug = $1)", address):
        address = f"{address}-{secrets.token_hex(3)}"
    return address


def _closed(community: Dict[str, Any], what: str) -> str:
    """For the audit log: group_closed, committee_closed, joint_closed, and closed for a community itself."""
    kind = "joint" if community["is_joint"] else "group" if community["is_group"] else "committee" if community["parent_id"] else None
    return f"{kind}_{what}" if kind else what


async def create(conn, slug: str, manager: Dict[str, Any], values: Dict[str, Any], is_group: bool = False) -> Dict[str, Any]:
    """values: name, description, visibility and joining. A working group also has due_on."""
    async with conn.transaction():
        parent = (await managed(conn, slug, manager, lock=True)).community
        if parent["is_group"]:
            raise ApprovalError(400, "IS_A_GROUP", "A working group can't have groups or committees of its own")
        if parent["parent_id"] and not is_group:
            raise ApprovalError(400, "IS_A_COMMITTEE", "A committee can't have committees of its own")
        if parent["is_joint"] and not is_group:
            raise ApprovalError(400, "IS_JOINT", "A joint space can have working groups, but no committees")
        if parent["visibility"] == "hidden":
            raise ApprovalError(409, "IS_HIDDEN", "Something hidden can't have committees or working groups")
        await name_is_free(conn, parent["community_id"], values["name"])
        check_due_on(values.get("due_on"))
        made = dict(await conn.fetchrow(
            """
            INSERT INTO communities (parent_id, slug, name, description, type, visibility, joining, colour, is_group, due_on, language, has_chat)
            VALUES ($1, $2, $3, $4, 'general', $5, $6, $7, $8, $9, $10, $11) RETURNING community_id, parent_id, slug, name, is_group, is_joint
            """,
            parent["community_id"], await free_address(conn, parent["slug"], values["name"]), values["name"],
            values["description"], values["visibility"],
            "invite" if values["visibility"] == "hidden" else values["joining"], parent["colour"],
            is_group, values.get("due_on") if is_group else None, parent["language"], is_group,
        ))
        await conn.execute(
            "INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, 'owner')",
            made["community_id"], manager["id"],
        )
        await community_chat.sync(conn, made["community_id"])
        await record(conn, manager, made, _closed(made, "created"), inside=parent["name"], visibility=values["visibility"])
    return made


async def _nothing_waits(conn, manager: Dict[str, Any], community: Dict[str, Any], *inside: Dict[str, Any]) -> None:
    """What waits would stay in the lists of the VOCHE Team, and nobody could decide about it any more."""
    for one in (community, *inside):
        if any((await count_waiting(conn, one["community_id"])).values()):
            if one in inside and one["visibility"] == "hidden" and not is_admin(manager):  # they may not know its name
                raise ApprovalError(409, "SOMETHING_WAITS", "Something in it still waits for approval. Ask the VOCHE Team about it")
            raise ApprovalError(409, "SOMETHING_WAITS", f"Decide first about what is waiting for approval in {one['name']}")


async def tell_members(
    conn, community: Dict[str, Any], manager: Dict[str, Any], title: str, message: str, link: Optional[str]
) -> None:
    """Never fails: what the manager did stands."""
    try:
        members = await conn.fetch(
            "SELECT user_id FROM community_members WHERE community_id = $1 AND status = 'active' AND user_id <> $2",
            community["community_id"], manager["id"],
        )
        await NotificationService(conn).notify_bulk([str(m["user_id"]) for m in members], NotificationType.COMMUNITY_UPDATE, {
            "title": title, "message": message, "link": f"/community/{link}" if link else "/community",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the members of {community['name']}: {e}")


# Everything in $1: the committees and working groups of a community, and the working groups of those committees
_INSIDE = "(parent_id = $1 OR parent_id IN (SELECT community_id FROM communities WHERE parent_id = $1))"

# The joint spaces that only community $1 still runs, and the working groups in them. They close with it
_ALONE = """
    SELECT r.space_id FROM community_partners r WHERE r.community_id = $1 AND r.status = 'active' AND NOT EXISTS (
        SELECT 1 FROM community_partners other JOIN communities o ON o.community_id = other.community_id AND o.is_active
        WHERE other.space_id = r.space_id AND other.status = 'active' AND other.community_id <> $1)
"""
_GOES_WITH_IT = f"({_INSIDE} OR community_id IN ({_ALONE}) OR parent_id IN ({_ALONE}))"


async def close(conn, slug: str, manager: Dict[str, Any]) -> None:
    """Takes everything in it with it, hidden ones too: a committee its working groups, a community its committees and the
    joint spaces nobody else runs."""
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        chosen = access.community
        if not (chosen["parent_id"] or chosen["is_joint"] or is_admin(manager)):
            raise ApprovalError(403, "VOCHE_ADMINS_ONLY", "Only a VOCHE admin can close a community")
        if not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", f"Only its owners and the admins of {chosen['parent_name'] or 'the community that runs it'} can close it")
        if chosen["is_joint"] and not is_admin(manager) and len(
            [one for one in (await partners_of(conn, [chosen["community_id"]])).get(chosen["community_id"], []) if one["status"] == "active"]
        ) > 1:
            raise ApprovalError(409, "RUN_TOGETHER", "Several communities run this space. Yours can leave it, and only the last one can close it")
        inside = [dict(row) for row in await conn.fetch(
            f"SELECT community_id, name, visibility FROM communities WHERE {_GOES_WITH_IT} AND is_active ORDER BY LOWER(name) FOR UPDATE",
            chosen["community_id"],
        )]
        await _nothing_waits(conn, manager, chosen, *inside)
        closing = [chosen, *inside]
        await conn.execute(
            "UPDATE communities SET is_active = FALSE, closed_at = NOW(), invite_token = NULL, invite_expires_at = NULL, "
            "updated_at = NOW() WHERE community_id = ANY($1::uuid[])",
            [community["community_id"] for community in closing],
        )
        for community in closing:
            await community_chat.sync(conn, community["community_id"])
        also = {"closed_with_it": [one["name"] for one in inside]} if inside else {}
        await record(conn, manager, chosen, _closed(chosen, "closed"), inside=chosen["parent_name"], **also)
    for community in closing:
        await tell_members(
            conn, community, manager, f"{community['name']} is closed",
            f"What was shared in {community['name']} can't be opened any more.", link=chosen["parent_slug"],
        )


# A hidden one that was closed is still a secret: only VOCHE admins see it ($2) here
_CLOSED = """(parent_id = $1 OR community_id IN (SELECT space_id FROM community_partners WHERE community_id = $1 AND status = 'active'))
    AND NOT is_active AND (visibility <> 'hidden' OR $2)"""


async def list_closed(conn, slug: str, manager: Dict[str, Any]) -> List[Dict[str, Any]]:
    parent = (await managed(conn, slug, manager)).community
    rows = await conn.fetch(
        f"SELECT slug, name, is_group, is_joint FROM communities WHERE {_CLOSED} ORDER BY LOWER(name)", parent["community_id"], is_admin(manager)
    )
    return [dict(row) for row in rows]


async def reopen(conn, slug: Optional[str], closed: str, manager: Dict[str, Any]) -> None:
    """With the same members, everything that was in it, and what was closed with it. slug: what it is in, or None for a
    community itself, which only a VOCHE admin opens again."""
    columns = "community_id, parent_id, name, is_group, is_joint, closed_at"
    async with conn.transaction():
        if slug is None:
            parent = {"name": None}
            row = await conn.fetchrow(
                f"SELECT {columns} FROM communities WHERE parent_id IS NULL AND slug = $1 AND NOT is_active FOR UPDATE", closed
            ) if is_admin(manager) else None
        else:
            parent = (await managed(conn, slug, manager, lock=True)).community
            row = await conn.fetchrow(
                f"SELECT {columns} FROM communities WHERE {_CLOSED} AND slug = $3 FOR UPDATE",
                parent["community_id"], is_admin(manager), closed,
            )
        if not row:
            raise ApprovalError(404, "NOT_FOUND", "We couldn't find what you want to open again")
        opened = await conn.fetch(
            f"""
            UPDATE communities SET is_active = TRUE, closed_at = NULL, updated_at = NOW()
            WHERE community_id = $1 OR ({_GOES_WITH_IT} AND NOT is_active AND closed_at = $2)
            RETURNING community_id, name, slug, finished_at
            """,
            row["community_id"], row["closed_at"],
        )
        for community in opened:
            await community_chat.sync(conn, community["community_id"])
        await record(conn, manager, dict(row), _closed(row, "reopened"), inside=parent["name"])
    for community in opened:
        await tell_members(
            conn, community, manager, f"{community['name']} is open again",
            "You can read what was shared in it again." if community["finished_at"] else "Everything that was in it is there again.",
            link=community["slug"],
        )


async def finish(conn, slug: str, manager: Dict[str, Any], outcome: Optional[str]) -> None:
    """The work of a group is done. outcome: what came out of it, for everyone who can see that the group exists."""
    async with conn.transaction():
        group = await _group(conn, slug, manager)
        if group["finished_at"]:
            raise ApprovalError(409, "ALREADY_FINISHED", "This working group is already finished")
        await _nothing_waits(conn, manager, group)
        await conn.execute(
            "UPDATE communities SET finished_at = NOW(), outcome = $2, updated_at = NOW() WHERE community_id = $1",
            group["community_id"], outcome,
        )
        await record(conn, manager, group, "group_finished", inside=group["parent_name"])
    await tell_members(
        conn, group, manager, f"{group['name']} is finished",
        f"{outcome or 'The work is done.'} You can still read everything in it."[:500], link=group["slug"],
    )


async def resume(conn, slug: str, manager: Dict[str, Any]) -> None:
    async with conn.transaction():
        group = await _group(conn, slug, manager)
        if not group["finished_at"]:
            raise ApprovalError(409, "NOT_FINISHED", "This working group is not finished")
        await conn.execute(
            "UPDATE communities SET finished_at = NULL, outcome = NULL, updated_at = NOW() WHERE community_id = $1", group["community_id"]
        )
        await record(conn, manager, group, "group_resumed", inside=group["parent_name"])
    await tell_members(conn, group, manager, f"{group['name']} goes on", "You can write in it again.", link=group["slug"])


async def _group(conn, slug: str, manager: Dict[str, Any]) -> Dict[str, Any]:
    community = (await managed(conn, slug, manager, lock=True)).community
    if not community["is_group"]:
        raise ApprovalError(400, "NOT_A_GROUP", "Only a working group can be finished")
    return community
