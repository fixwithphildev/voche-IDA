"""
Events and resources: who may see, add, approve and change them.

One that belongs to a community (community_id) follows the rules of that community: whoever can read it sees them, its
members add them, and its moderators approve and change them. One without a community is for all of VOCHE: everyone
sees it, and the VOCHE Team approves and changes it.
"""
from typing import Any, Dict, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin, is_security
from app.services.community_space_service import READABLE_SQL, Access, access_to

# For a query on a table with a community_id. The page of the item links back to its community
COMMUNITY_COLUMNS = """
    community_id,
    (SELECT c.slug FROM communities c WHERE c.community_id = {table}.community_id) AS community_slug,
    (SELECT c.name FROM communities c WHERE c.community_id = {table}.community_id) AS community_name
"""

# The item is for all of VOCHE, or this person (me) can still read its community. For lists of someone's own things:
# whoever left a private community no longer gets the links that its moderators add later
READABLE_ITEM_SQL = f"""({{table}}.community_id IS NULL OR EXISTS (
    SELECT 1 FROM communities c JOIN users reader ON reader.id = {{me}}
    WHERE c.community_id = {{table}}.community_id AND c.is_active
      AND (reader.platform_role IN ('security', 'admin') OR {READABLE_SQL})))"""


async def access_for(conn, user: Optional[Dict[str, Any]], community_id: Any) -> Optional[Access]:
    """What this person may do where the item belongs. None when they may not know anything of it."""
    if community_id is None:
        return Access({"slug": None}, None, None, can_read=True, can_write=bool(user), can_moderate=is_security(user),
                      can_manage=is_admin(user), can_name_admins=False)
    access = await access_to(conn, user, community_id=community_id)
    return access if access and access.is_space and access.can_read else None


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


async def appears_at_once(conn, user: Dict[str, Any], community_id: Any) -> bool:
    """Whether what they add needs no approval. Refuses people who may not add anything to this community."""
    if community_id is None:
        return is_admin(user)
    access = await access_for(conn, user, community_id)
    if not access:
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find this community")
    if not access.can_write:
        raise ApprovalError(403, "MEMBERS_ONLY", "Guests can read this community, but not add anything to it"
                            if access.role else "Join this community to add something to it")
    return access.can_moderate


def in_community(item: Dict[str, Any]) -> Dict[str, Any]:
    """What the audit log says about where the item belongs."""
    return {"community": item["community_name"]} if item.get("community_name") else {}
