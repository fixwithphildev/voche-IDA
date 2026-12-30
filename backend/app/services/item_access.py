"""
Events and resources: who may see, add, approve and change them.

One that belongs to a community (community_id) follows the rules of that community: whoever can read it sees them, its
members add them, and its moderators approve and change them. One without a community is for all of VOCHE: everyone
sees it, and the VOCHE Team approves and changes it.

One that was shared (migration 045), or a post that was, can also be read by whoever can read the community it was
shared with. That is all they can do: everything else still follows the community it comes from.
"""
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin, is_security
from app.models.community_share_model import KINDS, CommunityShareModel, shown_in
from app.services.community_space_service import READABLE_SQL, SECTION_OF, Access, access_to

# For a query on a table with a community_id. The page of the item links back to its community
COMMUNITY_COLUMNS = """
    community_id,
    (SELECT c.slug FROM communities c WHERE c.community_id = {table}.community_id) AS community_slug,
    (SELECT c.name FROM communities c WHERE c.community_id = {table}.community_id) AS community_name
"""


# The communities, committees and working groups that the person in parameter {me} is in
MY_COMMUNITIES_SQL = """(SELECT my.community_id FROM community_members my JOIN communities mine ON mine.community_id = my.community_id
    WHERE my.user_id = {me}::uuid AND my.status = 'active' AND mine.is_active)"""


def for_member_sql(kind: str, item: str, me: str, only_mine: bool = False) -> str:
    """An event or resource of a community this person (me) is in, or shared with one. Without only_mine also what is for
    all of VOCHE. Not what they could read in communities they never joined."""
    key, mine = KINDS[kind].key, MY_COMMUNITIES_SQL.format(me=me)
    return f"""({item}.community_id IN {mine} OR EXISTS (
        SELECT 1 FROM community_shares s JOIN communities home ON home.community_id = s.shared_from AND home.is_active
        WHERE s.{key} = {item}.{key} AND s.status = 'accepted' AND s.shared_with IN {mine})
        {'' if only_mine else f'OR {shown_in(kind, item, None)}'})"""


def shared_sql(kind: str, item: str, me: str) -> str:
    """The item (its table or alias) was shared with all of VOCHE, or with a community this person (me) can read."""
    key = KINDS[kind].key
    return f"""EXISTS (
        SELECT 1 FROM community_shares s
        JOIN communities home ON home.community_id = s.shared_from AND home.is_active
        LEFT JOIN communities c ON c.community_id = s.shared_with
        WHERE s.{key} = {item}.{key} AND s.status = 'accepted'
          AND (s.shared_with IS NULL OR (c.is_active AND {READABLE_SQL.format(me=me)})))"""


def readable_sql(kind: str, item: str, me: str) -> str:
    """This person can read the event or resource. For lists of someone's own things: whoever left a private community no
    longer gets the links that its moderators add later."""
    return f"""({item}.community_id IS NULL OR EXISTS (
        SELECT 1 FROM communities c JOIN users reader ON reader.id = {me}
        WHERE c.community_id = {item}.community_id AND c.is_active
          AND (reader.platform_role IN ('security', 'admin') OR {READABLE_SQL.format(me=me)}))
        OR {shared_sql(kind, item, me)})"""


async def access_for(conn, user: Optional[Dict[str, Any]], community_id: Any) -> Optional[Access]:
    """What this person may do where the item belongs. None when they may not know anything of it."""
    if community_id is None:
        return Access({"slug": None}, None, None, can_read=True, can_write=bool(user), can_moderate=is_security(user),
                      can_manage=is_admin(user), can_name_admins=False)
    access = await access_to(conn, user, community_id=community_id)
    return access if access and access.is_space and access.can_read else None


async def access_to_item(conn, user: Optional[Dict[str, Any]], kind: str, item_id: Any, community_id: Any) -> Optional[Access]:
    """What this person may do with a post, an event or a resource. None when they may not know that it exists."""
    if community_id is None:
        return await access_for(conn, user, None)
    access = await access_to(conn, user, community_id=community_id)
    if access and access.can_read:
        return access
    if kind not in KINDS:
        return None
    for place in await CommunityShareModel(conn).places_of(kind, item_id):
        if place["status"] == "accepted" and place["shared_with"] is None:
            found = True
        else:
            there = await access_to(conn, user, community_id=place["shared_with"]) if place["shared_with"] else None
            # Its moderators can open what waits for their decision
            found = there and (there.can_read if place["status"] == "accepted" else there.can_moderate)
        if found:
            return Access({"slug": place["slug"], "name": place["name"]}, None, None, can_read=True, can_write=False,
                          can_moderate=False, can_manage=False, can_name_admins=False, is_shared=True)
    return None


async def who_can_read_event(conn, event_id: Any, user_ids: List[Any]) -> List[str]:
    """Which of these people. Someone who left a private community no longer hears what happens there."""
    rows = await conn.fetch(
        f"""
        SELECT u.id FROM users u JOIN events e ON e.event_id = $1
        WHERE u.id = ANY($2::uuid[]) AND {readable_sql('event', 'e', 'u.id')}
        """,
        event_id, user_ids,
    )
    return [str(row["id"]) for row in rows]


async def moderating(conn, user: Dict[str, Any], community_id: Any, what: str = "Community") -> Access:
    """Refuses everyone who may not approve or change what is there. what: the thing they asked for, so that a private
    one gets the same answer as one that doesn't exist."""
    access = await access_for(conn, user, community_id)
    if not access:
        raise ApprovalError(404, "NOT_FOUND", f"{what} not found")
    if not access.can_moderate:
        raise ApprovalError(403, "MODERATORS_ONLY", "Only the moderators of this community can do this"
                            if access.is_space else "VOCHE Team access required")
    return access


async def appears_at_once(conn, user: Dict[str, Any], kind: str, community_id: Any) -> bool:
    """Whether the event or resource they add needs no approval. Refuses people who may not add it to this community."""
    if community_id is None:
        return is_admin(user)
    access = await access_for(conn, user, community_id)
    if not access:
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find this community")
    if not access.can_write:
        raise ApprovalError(403, "MEMBERS_ONLY", access.why_not("add anything to it"))
    access.must_use(SECTION_OF[kind])
    return access.can_moderate


def in_community(item: Dict[str, Any]) -> Dict[str, Any]:
    """What the audit log says about where the item belongs."""
    return {"community": item["community_name"]} if item.get("community_name") else {}
