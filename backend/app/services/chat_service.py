"""
Chats and messages (milestone 2.3, step 5b). Who may contact whom is in messaging_rules.py.

- A direct chat is two people: one per pair, or one per pair and Request when it is about a Request.
  Starting one checks the other person's message_permission; writing in it later checks blocks, the
  company gate and the company–patient firewall each time.
- A group chat belongs to a Request: its author runs it and can add people who answered the Request,
  up to 50 people in all. A company and a patient or caregiver can only be in the same group when the
  company posted the Request and the VOCHE Team approved it.
- Any member can start a group chat with their connections (member_group), also up to 50 people. A company and a patient
  or caregiver are never in the same one. Everyone can leave; when the person who runs it does, it goes to who has been
  in it longest, and when nobody is left it is deleted.
- The chat of a community or a working group has the members of that community: community_chat.py. Its moderators can
  delete a message. The automatic check reads these messages and tells the VOCHE Team what needs a look. It hides
  nothing, and it doesn't read any other chat.
- Everyone can make a chat quiet: no pop-ups, no number in the menu, no email about it.
- A message is a text (up to 4000 characters), up to 3 files, or both. The sender can delete one; nobody can edit.
- Only the people in the chat can open its files. They are deleted with their message.
- New messages reach the other members' open tabs straight away (live events, through Redis when
  there is more than one instance); unread counts keep the rest in step.
"""
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, UploadFile

from app.models.chat_model import ChatModel
from app.models.request_model import RequestModel
from app.schemas.messaging import MAX_GROUP, MAX_MESSAGE
from app.schemas.notification import NotificationType
from app.services import attachment_service as attachments
from app.services import messaging_rules as rules
from app.services.audit_service import AuditService
from app.services.community_space_service import MODERATORS, in_words
from app.services.connection_manager import manager as live
from app.services.connection_service import person_out
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

RATE_MESSAGES, RATE_SECONDS = 30, 60          # at most 30 messages a minute
MAX_NEW_CHATS_PER_DAY = 30
MAX_FILES_PER_DAY = 30
_NOT_FOUND = "Chat not found"
GROUP_CLOSED = "This Request was cancelled or refused, so its group chat is closed."
GROUP_FINISHED = "This working group is finished, so nobody can write in its chat any more."
MUTED = "You are muted in {name} until {until}."
GUESTS_READ = "Guests can read this chat, but not write in it."
NO_COMPANIES = "Company accounts can't write in this chat. You can write in the discussions."
NOT_ADDABLE = ("Some of these people can't be added: everyone in a group chat must have answered the Request, "
               "and companies can only be with patients or caregivers in a Request they posted.")
NOT_CONNECTED = ("Some of these people can't be added: everyone has to be one of your connections, and take new messages.")
NOT_TOGETHER = "Companies and patients or caregivers can't be in the same group chat."
GROUPS = ("group_chat", "member_group")


# ----------------------------------------------------------------------
# What the pages get
# ----------------------------------------------------------------------
def message_out(row: Dict[str, Any], viewer_id: Any) -> Dict[str, Any]:
    deleted = row["is_deleted"]
    return {
        "id": row["id"],
        "channel_id": row["channel_id"],
        "sender": person_out(row["sender_id"], row["sender_name"], row["sender_type"], row["sender_verified"])
        if row["sender_id"] else None,
        "body": None if deleted else row["body"] or None,
        "files": json.loads(row["files"]) if row["files"] and not deleted else [],
        "file_count": 0 if deleted else row["file_count"],
        "is_deleted": deleted,
        "is_mine": str(row["sender_id"]) == str(viewer_id),
        "created_at": row["created_at"],
    }


def chat_out(row: Dict[str, Any], members: List[Dict[str, Any]], viewer_id: Any,
             send_refusal: Optional[str] = None, with_send: bool = False) -> Dict[str, Any]:
    last = None
    if row["last_id"]:
        last = {
            "body": None if row["last_deleted"] else row["last_body"] or None,
            "file_count": 0 if row["last_deleted"] else row["last_file_count"],
            "is_deleted": row["last_deleted"],
            "is_mine": str(row["last_sender_id"]) == str(viewer_id),
            "created_at": row["last_created_at"],
        }
    out = {
        "id": row["id"],
        "channel_type": row["channel_type"],
        "title": row["title"],
        "request": {"id": row["request_id"], "title": row["request_title"], "status": row["request_status"]}
        if row["request_id"] else None,
        "community": {"slug": row["community_slug"], "name": row["community_name"], "is_group": row["community_is_group"]}
        if row["community_id"] else None,
        "can_moderate": row["community_role"] in MODERATORS,
        "members": [
            {"person": person_out(m["id"], m["display_name"], m["user_type"], m["is_verified"]),
             "role": m["role"], "joined_at": m["joined_at"]}
            for m in members
        ],
        "member_count": row["member_count"],
        "my_role": row["my_role"],
        "is_quiet": row["is_quiet"],
        "unread": row["unread"],
        "last_message": last,
        "created_at": row["created_at"],
        "last_message_at": row["last_message_at"],
    }
    if with_send:
        out["can_send"] = send_refusal is None
        out["send_refusal"] = send_refusal
    return out


async def _chat_row(conn, user: Dict[str, Any], channel_id: str) -> Dict[str, Any]:
    rows = await ChatModel(conn).for_member(str(user["id"]), channel_id)
    if not rows:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return rows[0]


async def _members(conn, rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Who is in each chat. Nobody for the chat of a community: that can be hundreds of people, and some communities
    only show them to their moderators."""
    found = await ChatModel(conn).members([row["id"] for row in rows if row["channel_type"] != "community_chat"])
    return {str(row["id"]): found.get(str(row["id"]), []) for row in rows}


async def send_refusal(conn, me: Dict[str, Any], chat: Dict[str, Any], members: List[Dict[str, Any]]) -> Optional[str]:
    """Why `me` can't write in this chat now, or None. Checked on every message."""
    if not await rules.company_ready(conn, me):
        return rules.COMPANY_FIRST
    if chat["channel_type"] == "group_chat":
        if chat["request_status"] not in rules.REQUEST_CONTACT_STATUSES:
            return GROUP_CLOSED
        return None
    if chat["channel_type"] == "community_chat":
        if chat["community_finished_at"]:
            return GROUP_FINISHED
        if rules.is_company(me):
            return NO_COMPANIES
        if chat["community_role"] in (None, "guest"):
            return GUESTS_READ
        return MUTED.format(name=chat["community_name"], until=in_words(chat["community_muted_until"])) if chat["community_muted_until"] else None
    if chat["channel_type"] == "member_group":  # nobody gets in like this, but someone's type of account can change
        return rules.FIREWALL if any(rules.firewall_applies(me, member) for member in members) else None

    other = next((m for m in members if str(m["id"]) != str(me["id"])), None)
    if not other or other["status"] in ("deleted", "suspended", "pending_deletion"):
        return "This person is no longer on VOCHE."
    if await rules.blocked_between(conn, me["id"], other["id"]):
        return rules.NOT_FOR_YOU
    if rules.firewall_applies(me, other):
        link = await rules.request_link(conn, me, other, chat["request_id"]) if chat["request_id"] else None
        if not link or not link["security_reviewed_at"]:
            return rules.FIREWALL
    return None


async def get_chat(conn, user: Dict[str, Any], channel_id: str) -> Dict[str, Any]:
    row = await _chat_row(conn, user, channel_id)
    members = (await _members(conn, [row]))[str(row["id"])]
    me = await rules.person(conn, user["id"])
    refusal = await send_refusal(conn, me, row, members) if me else rules.NOT_FOR_YOU
    return chat_out(row, members, user["id"], refusal, with_send=True)


async def list_chats(conn, user: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = await ChatModel(conn).for_member(str(user["id"]))
    members = await _members(conn, rows)
    return [chat_out(row, members[str(row["id"])], user["id"]) for row in rows]


async def unread(conn, user: Dict[str, Any]) -> Dict[str, int]:
    return await ChatModel(conn).unread_total(str(user["id"]))


async def set_quiet(conn, user: Dict[str, Any], channel_id: str, quiet: bool) -> Dict[str, int]:
    model = ChatModel(conn)
    if not await model.set_quiet(channel_id, user["id"], quiet):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return await model.unread_total(str(user["id"]))


# ----------------------------------------------------------------------
# Starting chats
# ----------------------------------------------------------------------
async def _not_too_many(model: ChatModel, user_id: Any) -> None:
    if await model.chats_started_today(user_id) >= MAX_NEW_CHATS_PER_DAY:
        raise HTTPException(status_code=429, detail="You've started a lot of chats today. Try again tomorrow.")


async def start_direct(conn, user: Dict[str, Any], other_id: str, request_id: Optional[str]) -> Dict[str, Any]:
    """Open the chat with someone (about a Request, if given), creating it the first time."""
    model = ChatModel(conn)
    me = await rules.person(conn, user["id"])
    other = await rules.person(conn, other_id)
    if not me or not other:
        raise HTTPException(status_code=404, detail="Person not found")
    existing = await model.find_direct(me["id"], other["id"], request_id)
    if existing:
        return await get_chat(conn, user, existing)

    refusal = await rules.message_refusal(conn, me, other, request_id)
    if refusal:
        raise HTTPException(status_code=403, detail=refusal)
    await _not_too_many(model, me["id"])
    async with conn.transaction():
        channel_id = await model.create_direct(me["id"], other["id"], request_id)
    return await get_chat(conn, user, channel_id)


async def _group_refusal(conn, request: Dict[str, Any], people: List[Dict[str, Any]], owner: Dict[str, Any]) -> bool:
    """True if these people can't all be in the Request's group chat."""
    answered = {str(row["responder_user_id"]) for row in await conn.fetch(
        "SELECT responder_user_id FROM request_responses WHERE request_id = $1 AND status <> 'withdrawn'",
        request["id"],
    )}
    for person in people:
        if str(person["id"]) == str(owner["id"]):
            continue
        if str(person["id"]) not in answered or await rules.blocked_between(conn, owner["id"], person["id"]):
            return True
    companies = [p for p in people if rules.is_company(p)]
    if any(rules.is_patient_side(p) for p in people) and companies:
        # Only the company that posted an approved Request can be with patients or caregivers
        if any(str(c["id"]) != str(owner["id"]) for c in companies) or not request["security_reviewed_at"]:
            return True
    return False


async def _member_group_refusal(conn, owner: Dict[str, Any], new: List[Dict[str, Any]], current: List[Dict[str, Any]]) -> Optional[str]:
    """Why these new people can't be in a group chat with who is in it now, or None. A block between a new person and
    anyone else counts too: the text never says so."""
    everyone = [*current, *new]
    if await rules.any_block(conn, [person["id"] for person in new], [person["id"] for person in everyone]):
        return NOT_CONNECTED
    for person in new:
        if person["message_permission"] == "nobody" or not await rules.connected(conn, owner["id"], person["id"]):
            return NOT_CONNECTED
    if any(rules.is_company(p) for p in everyone) and any(rules.is_patient_side(p) for p in everyone):
        return NOT_TOGETHER
    return None


async def _tell_added(conn, owner: Dict[str, Any], channel_id: str, title: str, people: List[Dict[str, Any]]) -> None:
    await NotificationService(conn).notify_bulk([str(p["id"]) for p in people], NotificationType.CONNECTION_UPDATE, {
        "title": f"{owner['display_name'] or 'A member'} added you to a group chat",
        "message": f"\"{title}\". You can leave it at any time.",
        "link": f"/messages?chat={channel_id}",
    })


async def _people(conn, user_ids: List[Any], refusal: str = NOT_ADDABLE) -> List[Dict[str, Any]]:
    found = []
    for user_id in dict.fromkeys(str(u) for u in user_ids):
        person = await rules.person(conn, user_id)
        if not person:
            raise HTTPException(status_code=422, detail=refusal)
        found.append(person)
    return found


async def create_group(conn, user: Dict[str, Any], request_id: str, title: Optional[str],
                       member_ids: List[Any]) -> Dict[str, Any]:
    request = await RequestModel(conn).get(request_id)
    if not request or str(request["posted_by_user_id"]) != str(user["id"]):
        raise HTTPException(status_code=404, detail="Request not found")
    if request["status"] not in rules.REQUEST_CONTACT_STATUSES:
        raise HTTPException(status_code=409, detail="Group chats are for Requests on the marketplace or closed normally.")
    owner = await rules.person(conn, user["id"])
    if not await rules.company_ready(conn, owner):
        raise HTTPException(status_code=403, detail=rules.COMPANY_FIRST)
    people = await _people(conn, [m for m in member_ids if str(m) != str(owner["id"])])
    if not people:
        raise HTTPException(status_code=422, detail="Add at least one person.")
    if await _group_refusal(conn, request, [owner, *people], owner):
        raise HTTPException(status_code=422, detail=NOT_ADDABLE)

    model = ChatModel(conn)
    async with conn.transaction():
        channel_id = await model.create_group(owner["id"], request_id, title or request["title"])
        await model.add_members(channel_id, [p["id"] for p in people])
    return await get_chat(conn, user, channel_id)


async def create_member_group(conn, user: Dict[str, Any], title: str, member_ids: List[Any]) -> Dict[str, Any]:
    """A member starts a group chat with some of their connections."""
    model = ChatModel(conn)
    owner = await rules.person(conn, user["id"])
    if not owner:
        raise HTTPException(status_code=403, detail=rules.NOT_FOR_YOU)
    if not await rules.company_ready(conn, owner):
        raise HTTPException(status_code=403, detail=rules.COMPANY_FIRST)
    people = await _people(conn, [m for m in member_ids if str(m) != str(owner["id"])], NOT_CONNECTED)
    if not people:
        raise HTTPException(status_code=422, detail="Add at least one person.")
    if refusal := await _member_group_refusal(conn, owner, people, [owner]):
        raise HTTPException(status_code=422, detail=refusal)
    await _not_too_many(model, owner["id"])
    async with conn.transaction():
        channel_id = await model.create_group(owner["id"], None, title)
        await model.add_members(channel_id, [p["id"] for p in people])
    await _tell_added(conn, owner, channel_id, title, people)
    return await get_chat(conn, user, channel_id)


async def _run_by(model: ChatModel, user: Dict[str, Any], channel_id: str) -> Dict[str, Any]:
    """The group chat, locked, with who is in it. Only for the person who runs it."""
    chat = await model.lock(channel_id)
    members = (await model.members([channel_id]))[channel_id] if chat and chat["channel_type"] in GROUPS else []
    if not any(m["role"] == "owner" and str(m["id"]) == str(user["id"]) for m in members):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return {**chat, "members": members}


async def add_members(conn, user: Dict[str, Any], channel_id: str, member_ids: List[Any]) -> Dict[str, Any]:
    model = ChatModel(conn)
    async with conn.transaction():
        chat = await _run_by(model, user, channel_id)
        current, of_request = chat["members"], chat["channel_type"] == "group_chat"
        request = await RequestModel(conn).get(str(chat["request_id"])) if chat["request_id"] else None
        if of_request and (not request or request["status"] not in rules.REQUEST_CONTACT_STATUSES):
            raise HTTPException(status_code=409, detail=GROUP_CLOSED)
        owner = await rules.person(conn, user["id"])
        new = [p for p in await _people(conn, member_ids, NOT_ADDABLE if of_request else NOT_CONNECTED)
               if str(p["id"]) not in {str(m["id"]) for m in current}]
        if len(current) + len(new) > MAX_GROUP:
            raise HTTPException(status_code=422, detail=f"A group chat can have at most {MAX_GROUP} people.")
        if of_request:
            everyone = [owner, *[await rules.person(conn, m["id"]) or m for m in current], *new]
            refusal = NOT_ADDABLE if await _group_refusal(conn, request, everyone, owner) else None
        else:
            refusal = await _member_group_refusal(conn, owner, new, current)
        if refusal:
            raise HTTPException(status_code=422, detail=refusal)
        await model.add_members(channel_id, [p["id"] for p in new])
    if not of_request:
        await _tell_added(conn, owner, channel_id, chat["title"], new)
    return await get_chat(conn, user, channel_id)


async def rename(conn, user: Dict[str, Any], channel_id: str, title: str) -> Dict[str, Any]:
    model = ChatModel(conn)
    async with conn.transaction():
        await _run_by(model, user, channel_id)
        await model.rename(channel_id, title)
    return await get_chat(conn, user, channel_id)


async def remove_member(conn, user: Dict[str, Any], channel_id: str, member_id: str) -> None:
    """Leave a group chat, or (its owner) take someone out of it."""
    model = ChatModel(conn)
    chat = await _chat_row(conn, user, channel_id)
    me = str(user["id"])
    if chat["channel_type"] == "community_chat":
        raise HTTPException(status_code=409, detail=f"This chat has the members of {chat['community_name']}. You leave it when you leave there. "
                                                    "You can turn its notifications off.")
    if chat["channel_type"] not in GROUPS:
        raise HTTPException(status_code=409, detail="You can't leave a direct chat. Block the person to stop their messages.")
    if member_id == me and chat["my_role"] == "owner" and chat["channel_type"] == "group_chat":
        raise HTTPException(status_code=409, detail="You run this group chat, so you can't leave it.")
    if member_id != me and chat["my_role"] != "owner":
        raise HTTPException(status_code=403, detail="Only the person who runs the group chat can take people out.")
    files: List[str] = []
    async with conn.transaction():
        await model.lock(channel_id)
        if not await model.remove_member(channel_id, member_id):
            raise HTTPException(status_code=404, detail="This person isn't in the chat.")
        if chat["channel_type"] == "member_group":
            await model.pass_on([channel_id])
            files = await model.drop_if_empty(channel_id)
    await attachments.delete(files)


# ----------------------------------------------------------------------
# Messages
# ----------------------------------------------------------------------
async def messages(conn, user: Dict[str, Any], channel_id: str, before: Optional[str], limit: int) -> Dict[str, Any]:
    model = ChatModel(conn)
    if not await model.is_member(channel_id, user["id"]):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    rows = await model.messages(channel_id, before, limit + 1)
    has_more = len(rows) > limit
    return {"data": [message_out(row, user["id"]) for row in rows[-limit:]], "has_more": has_more}


async def _push(*events: Tuple[List[str], Dict[str, Any]]) -> None:
    """Send live events, each to the open tabs of some people. Never fails the caller."""
    try:
        await live.publish_many(events)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not push a chat event: {e}")


async def _check(conn, message_id: Any, body: str) -> None:
    """What members of a community write to each other without anyone approving it. It only tells the VOCHE Team.
    A failure never undoes the message."""
    from app.services.moderation_service import flag_text  # it needs this service

    try:
        await flag_text(conn, "message", str(message_id), body)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not check a chat message: {e}")


async def send(conn, user: Dict[str, Any], channel_id: str, body: str, files: Optional[List[UploadFile]] = None) -> Dict[str, Any]:
    body = (body or "").strip()
    if not (body or files) or len(body) > MAX_MESSAGE:
        raise HTTPException(status_code=422, detail=f"A message has 1 to {MAX_MESSAGE} characters.")
    model = ChatModel(conn)
    chat = await _chat_row(conn, user, channel_id)
    members = (await _members(conn, [chat]))[str(chat["id"])]
    me = await rules.person(conn, user["id"])
    if not me:
        raise HTTPException(status_code=403, detail=rules.NOT_FOR_YOU)
    refusal = await send_refusal(conn, me, chat, members)
    if refusal:
        raise HTTPException(status_code=403, detail=refusal)
    if await model.sent_recently(me["id"], RATE_SECONDS) >= RATE_MESSAGES:
        raise HTTPException(status_code=429, detail="You're sending messages very fast. Wait a moment.")

    checked = await attachments.read(files, attachments.WITH_OFFICE)
    if not (body or checked):
        raise HTTPException(status_code=422, detail="Write something, or choose a file.")
    if checked and await model.files_sent_today(me["id"]) + len(checked) > MAX_FILES_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You can send {MAX_FILES_PER_DAY} files a day. Try again tomorrow.")

    keys = await attachments.store(f"chats/{channel_id}", checked)
    try:
        async with conn.transaction():
            row = await model.add_message(channel_id, me["id"], body, [
                (key, file.name, file.content_type, len(file.data)) for key, file in zip(keys, checked)
            ])
            await model.mark_read(channel_id, me["id"])
    except Exception:
        await attachments.delete(keys)
        raise

    mine = message_out(row, me["id"])
    event = {"type": "chat_message", "channel_id": channel_id}
    for_others = {**event, "message": {**mine, "is_mine": False}}
    hears = await model.who_hears(channel_id)
    loud, quiet = ([one for one in hears[is_quiet] if one != str(me["id"])] for is_quiet in (False, True))
    await _push(([str(me["id"])], {**event, "message": mine}), (loud, for_others), (quiet, {**for_others, "is_quiet": True}))
    if body and chat["channel_type"] == "community_chat":
        await _check(conn, row["id"], body)
    return mine


async def file_link(conn, user: Dict[str, Any], channel_id: str, file_id: str) -> Dict[str, Any]:
    """An expiring link to a file, for the people in the chat."""
    model = ChatModel(conn)
    item = await model.file(file_id)
    if not item or str(item["channel_id"]) != channel_id or item["is_deleted"] or not await model.is_member(channel_id, user["id"]):
        raise HTTPException(status_code=404, detail="File not found")
    return await attachments.link(item)


async def tell_deleted(conn, channel_id: str, message_id: str) -> None:
    """Take the message off every open tab."""
    hears = await ChatModel(conn).who_hears(channel_id)
    await _push(([*hears[False], *hears[True]], {"type": "chat_message_deleted", "channel_id": channel_id, "message_id": message_id}))


async def delete_message(conn, user: Dict[str, Any], channel_id: str, message_id: str) -> Dict[str, Any]:
    model = ChatModel(conn)
    row = await model.message(message_id)
    chat = next(iter(await model.for_member(str(user["id"]), channel_id)), None)
    if not row or not chat or str(row["channel_id"]) != channel_id:
        raise HTTPException(status_code=404, detail="Message not found")
    is_mine = str(row["sender_id"]) == str(user["id"])
    if not is_mine and chat["community_role"] not in MODERATORS:
        raise HTTPException(status_code=404, detail="Message not found")
    if not row["is_deleted"]:
        async with conn.transaction():
            await model.delete_message(message_id)
            keys = await model.drop_files(message_id=message_id)
            if not is_mine:
                await AuditService(conn).log_action(
                    user_id=str(user["id"]), action="community.chat_message_deleted", target_type="community",
                    target_id=str(chat["community_id"]),
                    metadata={"community": chat["community_name"], "member_id": str(row["sender_id"])},
                )
        await attachments.delete(keys)
        await tell_deleted(conn, channel_id, message_id)
    return message_out(await model.message(message_id), user["id"])


async def mark_read(conn, user: Dict[str, Any], channel_id: str) -> Dict[str, int]:
    model = ChatModel(conn)
    if not await model.is_member(channel_id, user["id"]):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    await model.mark_read(channel_id, user["id"])
    return await model.unread_total(str(user["id"]))
