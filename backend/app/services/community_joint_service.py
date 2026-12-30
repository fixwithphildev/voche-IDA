"""
Joint spaces: two or more communities run one space together (migration 052).

- An admin of a community starts one and asks other communities. An admin of each of those says yes or no. Until then
  that community has no say in the space, and only the admins of the space see that it was asked.
- All communities that run it have the same say: their admins and owners can do there what an owner can. Being in one of
  them is not enough to be in the space, as with a committee.
- A community can leave. The last one can't: it can close the space instead (community_committee_service).
- Only a community itself, and not a hidden one: everyone who sees the space reads who runs it. For the same reason, and
  so that none can shut the others out, a joint space is never hidden.
"""
from typing import Any, Dict, List

from app.core.errors import ApprovalError
from app.schemas.notification import NotificationType
from app.services.community_committee_service import free_address, tell_members
from app.services.community_space_service import (
    JOINT_INVITES, MANAGERS, Access, access_to, in_charge, joint_name_is_free, managed, partners_of, record,
)
from app.services.notification_service import NotificationService

MOST = 10  # communities in one space


async def create(conn, slug: str, manager: Dict[str, Any], values: Dict[str, Any], others: List[str]) -> Dict[str, Any]:
    """values: name, description, visibility and joining. others: the addresses of the communities to ask."""
    async with conn.transaction():
        community = _can_run_one((await managed(conn, slug, manager, lock=True)).community)
        await joint_name_is_free(conn, values["name"])
        space = dict(await conn.fetchrow(
            """
            INSERT INTO communities (slug, name, description, type, visibility, joining, colour, language, is_joint)
            VALUES ($1, $2, $3, 'general', $4, $5, $6, $7, TRUE) RETURNING community_id, slug, name, is_group, is_joint
            """,
            await free_address(conn, None, values["name"]), values["name"], values["description"], values["visibility"],
            values["joining"], community["colour"], community["language"],
        ))
        await conn.execute(
            "INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, 'owner')", space["community_id"], manager["id"]
        )
        await conn.execute(
            "INSERT INTO community_partners (space_id, community_id, status) VALUES ($1, $2, 'active')",
            space["community_id"], community["community_id"],
        )
        await record(conn, manager, space, "joint_created", started_by=community["name"], visibility=values["visibility"])
        asked = [await _ask(conn, space, manager, other) for other in dict.fromkeys(others) if other != community["slug"]]
        if not asked:
            raise ApprovalError(422, "NOBODY_ASKED", "Choose at least one other community to run it with")
    for other in asked:
        await _tell_asked(conn, space, other, community["name"])
    return space


def _can_run_one(community: Dict[str, Any]) -> Dict[str, Any]:
    if community["parent_id"] or community["is_joint"]:
        raise ApprovalError(400, "NOT_A_COMMUNITY", "Only a community itself can run a joint space")
    if community["visibility"] == "hidden":
        raise ApprovalError(409, "IS_HIDDEN", "A hidden community can't run a joint space, because its page shows who runs it")
    return community


async def _ask(conn, space: Dict[str, Any], manager: Dict[str, Any], slug: str) -> Dict[str, Any]:
    # Locked, so that it can't become hidden or be closed in the meantime
    access = await access_to(conn, manager, slug=slug, lock=True)
    if not access or not access.is_space or access.community["visibility"] == "hidden" or access.community["parent_id"] or access.community["is_joint"]:
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find a community that you want to ask")
    other = access.community
    if not await conn.fetchval(
        "INSERT INTO community_partners (space_id, community_id) VALUES ($1, $2) ON CONFLICT DO NOTHING RETURNING 1",
        space["community_id"], other["community_id"],
    ):
        raise ApprovalError(409, "ALREADY_ASKED", f"{other['name']} already runs this space, or was already asked")
    if await conn.fetchval("SELECT COUNT(*) FROM community_partners WHERE space_id = $1", space["community_id"]) > MOST:
        raise ApprovalError(409, "TOO_MANY", f"At most {MOST} communities can run one space together")
    await record(conn, manager, space, "partner_asked", partner=other["name"])
    return other


async def _tell_asked(conn, space: Dict[str, Any], other: Dict[str, Any], asker: str) -> None:
    await _tell_admins(conn, other["community_id"], "Run a space together?",
                       f"{asker} asks {other['name']} to run \"{space['name']}\" together. You can say yes or no.",
                       f"/community/{other['slug']}?tab=joint")


async def _tell_admins(conn, community_id: Any, title: str, message: str, link: str) -> None:
    """The admins of one community or space. Where it has none: the VOCHE admins."""
    data = {"title": title, "message": message, "link": link}
    service = NotificationService(conn)
    admins = await in_charge(conn, community_id, MANAGERS)
    if admins:
        await service.notify_bulk(admins, NotificationType.COMMUNITY_UPDATE, data)
    else:
        await service.notify_admins(NotificationType.COMMUNITY_UPDATE, data)


# ======================================================================
# For the community that was asked
# ======================================================================
async def invitations(conn, slug: str, manager: Dict[str, Any]) -> List[Dict[str, Any]]:
    community = (await managed(conn, slug, manager)).community
    rows = await conn.fetch(
        f"SELECT c.community_id, c.slug, c.name, c.description, c.visibility, r.since AS asked_at {JOINT_INVITES} ORDER BY r.since",
        community["community_id"],
    )
    partners = await partners_of(conn, [row["community_id"] for row in rows])
    return [{**dict(row), "run_by": [one["name"] for one in partners.get(row["community_id"], []) if one["status"] == "active"]} for row in rows]


async def answer(conn, slug: str, manager: Dict[str, Any], space_slug: str, accept: bool) -> None:
    """After a yes, whoever said it becomes an owner of the space too."""
    async with conn.transaction():
        space = await access_to(conn, manager, slug=space_slug, lock=True)  # first, as in ask_another: they never wait for each other
        access = await managed(conn, slug, manager, lock=True)
        community, space = access.community, space.community if space else None
        done = await conn.fetchval(
            "UPDATE community_partners SET status = 'active', since = NOW() WHERE space_id = $1 AND community_id = $2 AND status = 'invited' RETURNING 1"
            if accept else
            "DELETE FROM community_partners WHERE space_id = $1 AND community_id = $2 AND status = 'invited' RETURNING 1",
            space["community_id"], community["community_id"],
        ) if space else None
        if not done:
            raise ApprovalError(409, "ALREADY_ANSWERED", "Someone already answered, or the invitation was taken back")
        if accept and access.role:  # not a VOCHE admin who only helps out
            await conn.execute(
                """
                INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, 'owner')
                ON CONFLICT (community_id, user_id) DO UPDATE
                SET joined_at = CASE WHEN community_members.status = 'active' THEN community_members.joined_at ELSE NOW() END,
                    role = 'owner', status = 'active', was_removed = FALSE, updated_at = NOW()
                """,
                space["community_id"], manager["id"],
            )
        await record(conn, manager, space, "partner_joined" if accept else "partner_declined", partner=community["name"])
    if accept:
        # Everyone in it, because more people can read it now
        await tell_members(conn, space, manager, f"{community['name']} helps to run {space['name']}",
                           f"The admins of {community['name']} can now read everything in it, and decide in it like its owners.", link=space["slug"])
    else:
        await _tell_admins(conn, space["community_id"], "An answer to your invitation",
                           f"{community['name']} said no to running \"{space['name']}\" together.", f"/community/{space['slug']}?tab=manage")


# ======================================================================
# For the admins of the space
# ======================================================================
async def _own(conn, slug: str, manager: Dict[str, Any]) -> Access:
    access = await managed(conn, slug, manager, lock=True)
    if not access.community["is_joint"]:
        raise ApprovalError(400, "NOT_JOINT", "This is not a joint space")
    return access


async def ask_another(conn, slug: str, manager: Dict[str, Any], community_slug: str) -> None:
    async with conn.transaction():
        access = await _own(conn, slug, manager)
        if not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", "Only an owner can ask another community")
        other = await _ask(conn, access.community, manager, community_slug)
    await _tell_asked(conn, access.community, other, access.community["name"])


async def take_out(conn, slug: str, manager: Dict[str, Any], community_slug: str) -> None:
    """Take an invitation back, or leave with your own community. Its people stay in the space."""
    async with conn.transaction():
        access = await _own(conn, slug, manager)
        space = access.community
        partners = (await partners_of(conn, [space["community_id"]], manager)).get(space["community_id"], [])
        partner = next((one for one in partners if one["slug"] == community_slug), None)
        if not partner:
            raise ApprovalError(404, "NOT_FOUND", "This community doesn't run this space, and wasn't asked to")
        leaves = partner["status"] == "active"
        if leaves and not partner["you_run_it"]:
            raise ApprovalError(403, "NOT_YOURS", f"Only the admins of {partner['name']} can decide that it leaves")
        if not leaves and not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", "Only an owner can take an invitation back")
        if leaves and len([one for one in partners if one["status"] == "active"]) == 1:
            raise ApprovalError(409, "LAST_ONE", "Nobody else runs this space. Close it instead, or wait until another community says yes")
        await conn.execute(
            "DELETE FROM community_partners WHERE space_id = $1 AND community_id = $2", space["community_id"], partner["community_id"]
        )
        await record(conn, manager, space, "partner_left" if leaves else "partner_invite_stopped", partner=partner["name"])
    if leaves:
        await tell_members(conn, space, manager, f"{partner['name']} no longer runs {space['name']}",
                           "Everything in it stays, and so do its members.", link=space["slug"])
