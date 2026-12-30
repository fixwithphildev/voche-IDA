"""
The people directory: members who want to be found by other members.

- Nobody is in it by themselves. Someone who asks writes what others may read (migration 046), and the VOCHE Team reads
  it first. New words wait for the team again; another country, language or fewer words don't.
- Only people with an account can look. They never see an email address, a condition or a licence number.
- Someone who blocked you, or whom you blocked, isn't there for you. Companies and patients or caregivers don't see each
  other, as they can't be in touch either (messaging_rules). A company account has to be verified first.
- Only people in a community can search in it: who is in it is not for others (community_space_service.list_members).
"""
import logging
from datetime import datetime
from typing import Any, Dict, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin
from app.core.trust import person_trust_label
from app.models.directory_model import TEXTS, DirectoryModel
from app.schemas.notification import NotificationType
from app.services import messaging_rules as rules
from app.services.approval_service import tell_admins, tell_user
from app.services.audit_service import AuditService
from app.services.community_space_service import access_to
from app.services.company_gate import require_company_verified

logger = logging.getLogger(__name__)

MY_PAGE = "/directory/me"
QUEUE = "/admin?tab=moderation&view=profiles"
WAITING_SHOWN = 100
MAX_WORDS = 6


def _not_found() -> ApprovalError:
    return ApprovalError(404, "NOT_FOUND", "This person isn't in the directory")


def _person_out(row: Dict[str, Any], viewer_id: Any = None) -> Dict[str, Any]:
    return {**row, "display_name": row["display_name"] or "A member", "is_me": str(row["user_id"]) == str(viewer_id),
            "trust_label": person_trust_label(row["user_type"], row["is_verified"])}


async def _viewer(conn, user: Dict[str, Any]) -> tuple:
    """Who is looking, as the queries want it."""
    await require_company_verified(conn, user)
    me = await rules.person(conn, user["id"])
    if not me:
        raise _not_found()
    return me["id"], rules.is_company(me), rules.is_patient_side(me)


# ======================================================================
# Looking for people
# ======================================================================
async def search(
    conn, user: Dict[str, Any], *, text: Optional[str], user_type: Optional[str], country: Optional[str],
    organisation_id: Optional[str], community: Optional[str], page: int, limit: int,
) -> Dict[str, Any]:
    viewer = await _viewer(conn, user)
    community_id = await _community_to_search(conn, user, community) if community else None
    found = await DirectoryModel(conn).search(
        viewer, words=(text or "").lower().split()[:MAX_WORDS], user_type=user_type, country=country,
        organisation_id=organisation_id, community_id=community_id, page=page, limit=limit,
    )
    total = found["total"]
    return {"data": [_person_out(row, user["id"]) for row in found["data"]],
            "meta": {"total": total, "page": page, "limit": limit, "pages": (total + limit - 1) // limit}}


async def _community_to_search(conn, user: Dict[str, Any], slug: str) -> str:
    access = await access_to(conn, user, slug=slug)
    if not access or access.role is None:
        raise ApprovalError(403, "MEMBERS_ONLY", "You can only search in a community you are in")
    if not (access.can_moderate or access.uses("members")):
        raise ApprovalError(403, "MODERATORS_ONLY", "Only the moderators of this community can see who is in it")
    return str(access.community["community_id"])


async def filters(conn, user: Dict[str, Any]) -> Dict[str, Any]:
    model = DirectoryModel(conn)
    return {**await model.choices(await _viewer(conn, user)), "communities": await model.my_communities(user["id"])}


async def show(conn, user: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    row = await DirectoryModel(conn).visible(await _viewer(conn, user), user_id)
    if not row:
        raise _not_found()
    return _person_out(row, user["id"])


# ======================================================================
# My own profile
# ======================================================================
async def mine(conn, user: Dict[str, Any]) -> Dict[str, Any]:
    model = DirectoryModel(conn)
    return {**(await model.get(user["id"]) or {}), "organisations": await model.organisations(user["id"])}


def _says_more(before: Dict[str, Any], after: Dict[str, Any]) -> bool:
    """Words nobody of the VOCHE Team has read yet."""
    return any(after[text] and after[text] != before[text] for text in ("role_title", "about", "link")) or bool(
        set(after["topics"]) - set(before["topics"])
    )


async def save(conn, user: Dict[str, Any], texts: Dict[str, Any]) -> Dict[str, Any]:
    """Ask to be in the directory, or change what it says."""
    await require_company_verified(conn, user)
    model = DirectoryModel(conn)
    async with conn.transaction():
        before = await model.get(user["id"], lock=True)
        was = before["status"] if before else None
        stays = was == "listed" and not _says_more(before, texts)
        status = "listed" if stays or is_admin(user) else "pending"
        if not before or was != status or any(before[text] != texts[text] for text in TEXTS):
            await model.save(user["id"], texts, status)
    if status == "pending" and was != "pending":
        name = await conn.fetchval("SELECT display_name FROM users WHERE id = $1", user["id"]) or "A member"
        await tell_admins(conn, NotificationType.MODERATION_ACTION, {
            "title": "New profile to review",
            "message": f"{name} would like to be in the people directory.",
            "link": QUEUE,
        }, include_security=True)
    return await mine(conn, user)


async def leave(conn, user: Dict[str, Any]) -> None:
    """Out at once, and what they wrote is deleted."""
    if not await DirectoryModel(conn).delete(user["id"]):
        raise ApprovalError(404, "NOT_FOUND", "You aren't in the directory")


# ======================================================================
# The VOCHE Team
# ======================================================================
async def waiting(conn) -> Dict[str, Any]:
    model = DirectoryModel(conn)
    return {"data": [_person_out(row) for row in await model.waiting(WAITING_SHOWN)], "total": await model.count_waiting()}


async def decide(conn, moderator: Dict[str, Any], user_id: str, approve: bool, reason: Optional[str], read: datetime) -> None:
    reason = (reason or "").strip() or None
    if not approve and not reason:
        raise ApprovalError(422, "REASON_NEEDED", "Say why, so that they can change it")
    async with conn.transaction():
        profile = await DirectoryModel(conn).get(user_id, lock=True)
        if not profile:
            raise ApprovalError(404, "NOT_FOUND", "They took their profile back")
        if profile["status"] != "pending":
            raise ApprovalError(409, "ALREADY_DECIDED", "Someone already decided about this profile")
        if profile["submitted_at"] != read:
            raise ApprovalError(409, "CHANGED", "They changed their profile in the meantime. Please read it again")
        await _settle(conn, moderator, user_id, "listed" if approve else "refused", None if approve else reason,
                      "directory.approved" if approve else "directory.refused")
    if approve:
        message = {"title": "You are in the directory", "message": "Your profile was approved. Other members can now find you.",
                   "link": f"/directory?person={user_id}"}
    else:
        message = {"title": "Your directory profile wasn't approved", "link": MY_PAGE,
                   "message": f"Reason: {reason} You can change it and send it again."}
    await tell_user(conn, user_id, NotificationType.MODERATION_ACTION, message)


async def take_out(conn, moderator: Dict[str, Any], user_id: str, reason: str) -> None:
    async with conn.transaction():
        profile = await DirectoryModel(conn).get(user_id, lock=True)
        if not profile or profile["status"] != "listed":
            raise _not_found()
        await _settle(conn, moderator, user_id, "refused", reason, "directory.taken_out")
    await tell_user(conn, user_id, NotificationType.MODERATION_ACTION, {
        "title": "You were taken out of the directory", "link": MY_PAGE,
        "message": f"Reason: {reason} You can change your profile and send it again.",
    })


async def _settle(conn, moderator: Dict[str, Any], user_id: str, status: str, reason: Optional[str], action: str) -> None:
    if str(moderator["id"]) == str(user_id):
        raise ApprovalError(403, "YOUR_OWN", "Someone else of the VOCHE Team has to decide about your profile")
    await DirectoryModel(conn).decide(user_id, status, moderator["id"], reason)
    await AuditService(conn).log_action(
        user_id=str(moderator["id"]), action=action, target_type="user", target_id=str(user_id),
        metadata={"name": await conn.fetchval("SELECT display_name FROM users WHERE id = $1", user_id), "reason": reason},
    )
