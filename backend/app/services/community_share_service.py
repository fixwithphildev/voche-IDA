"""
Sharing between communities: a post, an event or a resource of one is shown in another, or in all of VOCHE.

It still belongs to the community it comes from: its author and its moderators change it there, and can stop sharing it.
Who gets it only reads it (item_access.access_to_item).

Two people say yes. Someone of the community it comes from shares it: its admins, and with members_can_share also its
members and moderators. A post is personal, so only the person who wrote it shares it. An announcement speaks for the
community, so its admins can share it too. Then a moderator of the other community accepts it, or the VOCHE Team when it
is for all of VOCHE. Nothing leaves a hidden community or gets into one.

An announcement that is shared with all of VOCHE is news: it also shows on the front page (list_news).
"""
import logging
from typing import Any, Dict, List, Optional, Tuple

from app.core.errors import ApprovalError
from app.core.roles import is_security
from app.models.community_share_model import CommunityShareModel
from app.schemas.notification import NotificationType
from app.services.community_space_service import MODERATORS, SECTION_OF, Access, access_to, in_charge, moderated, record
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

EVERYONE = "all of VOCHE"


def _same(one: Any, other: Any) -> bool:
    return one is not None and str(one) == str(other)


def _why_not(kind: str, item: Dict[str, Any], user: Dict[str, Any], home: Access) -> Optional[str]:
    """Why this person can't share it. None: they can."""
    name, mine = home.community["name"], _same(item["author_id"], user["id"])
    if home.community["visibility"] == "hidden":
        return f"{name} is hidden, so nothing in it can be shared"
    if not item["is_live"]:
        return f"This {kind} is not published, so it can't be shared"
    if kind == "post" and not mine and not (item["is_announcement"] and home.can_manage):
        return (f"Only the person who wrote an announcement and the admins of {name} can share it" if item["is_announcement"]
                else "Only the person who wrote a post can share it")
    if kind != "post" and not (mine or home.can_moderate):
        return f"Only the person who added this {kind} and the moderators of {name} can share it"
    if not (home.can_manage or (home.can_write and home.community["members_can_share"])):
        return f"Only the admins of {name} can share something outside it"
    return None


def _can_stop(share: Dict[str, Any], user: Dict[str, Any], home: Optional[Access]) -> bool:
    """What was declined stays on record for the others, or they could ask again and again."""
    if home and home.can_moderate:
        return True
    return share["status"] != "declined" and (_same(share["shared_by"], user["id"]) or _same(share["author_id"], user["id"]))


async def _home(conn, kind: str, item_id: Any, user: Dict[str, Any], lock: bool = False) -> Tuple[Dict[str, Any], Access]:
    """The item, and what this person may do in the community it belongs to."""
    item = await CommunityShareModel(conn).find_item(kind, item_id, lock=lock)
    home = await access_to(conn, user, community_id=item["community_id"]) if item and item["community_id"] else None
    if item and item["is_live"] and (not item["community_id"] or (home and not home.is_space)):
        raise ApprovalError(400, "FOR_EVERYONE", f"This {kind} is already for all of VOCHE")
    if not home or not home.is_space or not home.can_read:
        raise ApprovalError(404, "NOT_FOUND", f"{kind.capitalize()} not found")
    return item, home


# ======================================================================
# For the community it comes from
# ======================================================================
async def shows_share_button(conn, user: Optional[Dict[str, Any]], kind: str, item_id: Any, access: Access) -> bool:
    """They can share it, or stop what is shared. access: what they may do with the item."""
    if not user or access.is_shared or not access.is_space:
        return False
    model = CommunityShareModel(conn)
    item = await model.find_item(kind, item_id)
    return _why_not(kind, item, user, access) is None or any(_can_stop(s, user, access) for s in await model.of_item(kind, item_id))


async def list_places(conn, kind: str, item_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    """Where it is shared, for those who share it or can stop that. The others only hear why they can't."""
    item, home = await _home(conn, kind, item_id, user)
    shares = await CommunityShareModel(conn).of_item(kind, item_id)
    why_not = _why_not(kind, item, user, home)
    return {
        "why_not": why_not,
        "shares": [{**share, "can_stop": _can_stop(share, user, home)} for share in shares
                   if why_not is None or _can_stop(share, user, home)],
    }


async def share(conn, kind: str, item_id: str, user: Dict[str, Any], slug: Optional[str]) -> str:
    """slug: the other community. None: all of VOCHE. Returns 'accepted' when it shows there at once, or 'pending'."""
    model = CommunityShareModel(conn)
    async with conn.transaction():
        item, home = await _home(conn, kind, item_id, user, lock=True)
        there = await _target(conn, kind, user, slug) if slug else None
        target = there.community if there else None
        # Neither can become hidden or be closed in the meantime
        await conn.fetch(
            "SELECT 1 FROM communities WHERE community_id = ANY($1::uuid[]) ORDER BY community_id FOR SHARE",
            [c["community_id"] for c in (home.community, target) if c],
        )
        item, home = await _home(conn, kind, item_id, user)
        if refusal := _why_not(kind, item, user, home):
            raise ApprovalError(403, "CANT_SHARE", refusal)
        if target:
            there = await _target(conn, kind, user, slug)
            target = there.community
            if target["community_id"] == item["community_id"]:
                raise ApprovalError(400, "SAME_COMMUNITY", f"This {kind} is already in {target['name']}")
        name = target["name"] if target else EVERYONE
        for before in await model.of_item(kind, item_id):
            if before["shared_with"] == (target["community_id"] if target else None):
                raise ApprovalError(409, "ALREADY_SHARED", {
                    "pending": f"It already waits for a yes from {name if target else 'the VOCHE Team'}",
                    "accepted": f"It is already shared with {name}",
                    "declined": f"{name if target else 'The VOCHE Team'} did not accept it",
                }[before["status"]])
        accepted = there.can_moderate if there else is_security(user)
        await model.add(kind, item, target["community_id"] if target else None, user["id"], accepted)
        await record(conn, user, home.community, "shared" if accepted else "share_asked",
                     **{kind: item["title"], "shared_with": name, "item_id": str(item_id)})
    if accepted:
        await _tell_author(conn, kind, item, user, name)
    else:
        await _tell_who_decides(conn, kind, item, home.community, target, user)
    return "accepted" if accepted else "pending"


async def _target(conn, kind: str, user: Dict[str, Any], slug: str) -> Access:
    there = await access_to(conn, user, slug=slug)
    if not there or there.community["visibility"] == "hidden":  # also for its own members: a share would tell others
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find the community you want to share this with")
    if there.community["finished_at"]:
        raise ApprovalError(409, "FINISHED", f"{there.community['name']} is finished, so nothing new can be added")
    there.must_use(SECTION_OF[kind])
    return there


async def stop(conn, share_id: str, user: Dict[str, Any]) -> None:
    async with conn.transaction():
        model = CommunityShareModel(conn)
        shared = await model.get(share_id)
        home = await access_to(conn, user, community_id=shared["shared_from"]) if shared else None
        if not shared or not _can_stop(shared, user, home):
            raise _gone()
        await model.remove(share_id)
        await record(conn, user, {"community_id": shared["shared_from"], "name": shared["from_name"]}, "share_stopped",
                     **{shared["kind"]: shared["title"], "shared_with": shared["to_name"] or EVERYONE, "item_id": str(shared["item_id"])})


# ======================================================================
# For who gets it
# ======================================================================
async def list_received(conn, user: Dict[str, Any], slug: Optional[str]) -> List[Dict[str, Any]]:
    """What others shared with this community, for its moderators. slug None: with all of VOCHE, for the VOCHE Team."""
    if slug is not None:
        community_id = (await moderated(conn, slug, user)).community["community_id"]
    elif is_security(user):
        community_id = None
    else:
        raise ApprovalError(403, "TEAM_ONLY", "VOCHE Team access required")
    return [{**share, "link": link_to(share["kind"], share["item_id"], share["shared_from"])}
            for share in await CommunityShareModel(conn).list_received(community_id)]


async def decide(conn, share_id: str, user: Dict[str, Any], accept: bool) -> None:
    """Accept or decline it, or later take it out again."""
    async with conn.transaction():
        model = CommunityShareModel(conn)
        shared = await model.get(share_id)
        there = await access_to(conn, user, community_id=shared["shared_with"]) if shared and shared["shared_with"] else None
        if not shared or not (there.can_moderate if there else shared["shared_with"] is None and is_security(user)):
            raise _gone()
        if shared["status"] == "declined" or (accept and shared["status"] == "accepted"):
            raise ApprovalError(409, "ALREADY_DECIDED", "Someone else has already decided about this")
        if accept and not shared["is_live"]:
            raise ApprovalError(409, "NOT_PUBLISHED", f"This {shared['kind']} is no longer published")
        if accept and there and there.community["finished_at"]:
            raise ApprovalError(409, "FINISHED", there.why_not("add anything to it"))
        if accept and there:
            there.must_use(SECTION_OF[shared["kind"]])
        await model.decide(share_id, accept, user["id"])
        name = shared["to_name"] or EVERYONE
        where = there.community if there else {"community_id": shared["shared_from"], "name": shared["from_name"]}
        what = "share_accepted" if accept else "share_taken_out" if shared["status"] == "accepted" else "share_declined"
        await record(conn, user, where, what, **{
            shared["kind"]: shared["title"], "shared_from": shared["from_name"], "shared_with": name, "item_id": str(shared["item_id"]),
        })

    title = f"\"{shared['title']}\""
    if accept:
        await _tell(conn, [shared["shared_by"]], user, "What you shared was accepted", f"{title} now also shows in {name}.", shared)
        await _tell_author(conn, shared["kind"], {**shared, "community_id": shared["shared_from"]}, user, name, leave_out=shared["shared_by"])
    elif shared["status"] == "accepted":
        await _tell(conn, [shared["shared_by"]], user, "No longer shared", f"{title} no longer shows in {name}. Its moderators took it out."
                    if there else f"{title} no longer shows in all of VOCHE. The VOCHE Team took it out.", shared)
    else:
        await _tell(conn, [shared["shared_by"]], user, "What you shared was not accepted",
                    f"{f'The moderators of {name}' if there else 'The VOCHE Team'} did not accept {title}.", shared)


def _gone() -> ApprovalError:
    return ApprovalError(404, "NOT_FOUND", "This is no longer shared")


# ======================================================================
# Telling people. A failure never undoes what was decided
# ======================================================================
def link_to(kind: str, item_id: Any, community_id: Any) -> str:
    return f"/community/{community_id}/posts/{item_id}" if kind == "post" else f"/{kind}s/{item_id}"


async def _tell_who_decides(conn, kind: str, item: Dict[str, Any], home: Dict[str, Any], target: Optional[Dict[str, Any]],
                            user: Dict[str, Any]) -> None:
    where = target["name"] if target else "the news of VOCHE" if item["is_announcement"] else EVERYONE
    data = {
        "title": f"{home['name']} wants to share {'an' if kind == 'event' else 'a'} {kind}",
        "message": f"\"{item['title']}\" waits for your yes before it shows in {where}.",
        "link": f"/community/{target['slug']}?tab=manage" if target else "/admin?tab=moderation&view=shares",
    }
    try:
        service = NotificationService(conn)
        moderators = await in_charge(conn, target["community_id"], MODERATORS, leave_out=user["id"]) if target else []
        if moderators:
            await service.notify_bulk(moderators, NotificationType.COMMUNITY_UPDATE, data)
        else:  # for all of VOCHE, or nobody runs that community yet
            await service.notify_admins(NotificationType.COMMUNITY_UPDATE, data, include_security=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell anyone that a {kind} waits to be shared: {e}")


async def _tell_author(conn, kind: str, item: Dict[str, Any], done_by: Dict[str, Any], name: str, leave_out: Any = None) -> None:
    """Whoever added an event or a resource hears it when someone else shares it."""
    if not _same(item["author_id"], leave_out):
        await _tell(conn, [item["author_id"]], done_by, f"Your {kind} is shared", f"\"{item['title']}\" now also shows in {name}.",
                    {**item, "kind": kind, "shared_from": item["community_id"]})


async def _tell(conn, people: List[Any], done_by: Dict[str, Any], title: str, message: str, item: Dict[str, Any]) -> None:
    told = [str(person) for person in people if person and not _same(person, done_by["id"])]
    try:
        await NotificationService(conn).notify_bulk(told, NotificationType.COMMUNITY_UPDATE, {
            "title": title, "message": message, "link": link_to(item["kind"], item["item_id"], item["shared_from"]),
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell people about something shared: {e}")
