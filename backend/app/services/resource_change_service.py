"""
Correcting a resource, taking it out and putting it back.

The moderators of its community, or the VOCHE Team when it is for all of VOCHE, change it at once. Whoever sent it in can
change it too, but then it waits for approval again. Only the newest file is kept. What was taken out is still there for
those people. The recording and the slides of an event are changed on the page of the event.
"""
from typing import Any, Dict, Optional

from fastapi import UploadFile

from app.core.errors import ApprovalError
from app.models.resource_model import ResourceModel
from app.schemas.notification import NotificationType
from app.services.approval_service import (
    FILES_FOR_RESOURCE_TYPE, RESOURCE_CONTENT_TYPES, delete_resource_file, resource_submission_access, store_resource_file,
    tell_resource_submitted, tell_user,
)
from app.services.audit_service import AuditService
from app.services.community_space_service import Access
from app.services.item_access import access_for, in_community, moderating

FILE_COLUMNS = ("file_key", "file_name", "file_type", "file_size")


async def change_resource(conn, resource_id: str, member: Dict[str, Any], values: Dict[str, Any], file: Optional[UploadFile],
                          keep_file: bool) -> Dict[str, Any]:
    """file: replaces the one it has. Without one, it keeps its file or loses it (keep_file)."""
    model = ResourceModel(conn)
    await _may_change(conn, await model.get_for_decision(resource_id), member)  # before their file is stored
    new_file = await store_resource_file(file, values["type"]) if file else None
    try:
        async with conn.transaction():
            before = await model.get_for_decision(resource_id)
            at_once = await _may_change(conn, before, member)
            kept = {name: before[name] for name in FILE_COLUMNS} if not new_file and keep_file and before["file_key"] else None
            if kept and kept["file_type"] not in {RESOURCE_CONTENT_TYPES[kind] for kind in FILES_FOR_RESOURCE_TYPE[values["type"]]}:
                raise ApprovalError(400, "WRONG_FILE", f"The file it has doesn't fit a {values['type']}. Choose another file or type")
            if not new_file and not kept and not values["url"]:
                raise ApprovalError(422, "NOTHING_TO_OPEN", "Add a file or a link.")
            now = new_file or kept
            is_new = values["url"] != before["url"] or (now or {}).get("file_key") != before["file_key"]
            status = before["approval_status"] if at_once else "pending"
            after = await model.change(resource_id, values, now, is_new, status)
            fields = [name for name in values if values[name] != before[name]] + (["file"] if after["file_name"] != before["file_name"] or new_file else [])
            await _log(conn, before, member, "changed", fields=fields)
    except Exception:
        await delete_resource_file((new_file or {}).get("file_key"))
        raise
    if not kept:
        await delete_resource_file(before["file_key"])
    if status == "pending" and before["approval_status"] != "pending":
        await tell_resource_submitted(conn, after)
    return after


async def take_out(conn, resource_id: str, member: Dict[str, Any], reason: Optional[str]) -> None:
    """Nobody else sees it any more. A moderator says why; whoever sent it in doesn't have to."""
    model = ResourceModel(conn)
    async with conn.transaction():
        resource = await model.get_for_decision(resource_id)
        access = await _theirs(conn, resource, member)
        mine = _sent_in_by(resource, member)
        if resource["approval_status"] not in (("approved", "pending") if mine else ("approved",)):
            raise ApprovalError(409, "NOT_PUBLISHED", "This resource isn't published")
        if not mine and not reason:
            raise ApprovalError(422, "REASON_NEEDED", "Say why. The person who shared it gets your reason")
        await model.set_approval(resource_id, "archived", str(member["id"]), reason)
        await _log(conn, resource, member, "taken_out", reason=reason, was=resource["approval_status"], as_moderator=access.can_moderate)
    if not mine:
        await tell_user(conn, resource["submitted_by"], NotificationType.RESOURCE_UPDATE, {
            "title": "Your resource was taken out",
            "message": f"\"{resource['title']}\" is no longer in {_place(resource)}. Reason: {reason}",
            "link": f"/resources/{resource_id}",
        })


async def put_back(conn, resource_id: str, member: Dict[str, Any]) -> None:
    model = ResourceModel(conn)
    async with conn.transaction():
        resource = await model.get_for_decision(resource_id)
        if not resource:
            raise ApprovalError(404, "NOT_FOUND", "Resource not found")
        await moderating(conn, member, resource["community_id"], "Resource")
        if resource["approval_status"] != "archived":
            raise ApprovalError(409, "NOT_TAKEN_OUT", "This resource isn't taken out")
        mine = _sent_in_by(resource, member)
        if resource["withdrawn"] and not mine:
            raise ApprovalError(409, "WITHDRAWN", "Whoever shared it took it out, so only they can bring it back")
        await model.set_approval(resource_id, "approved", str(member["id"]), None)
        await _log(conn, resource, member, "put_back")
    if not mine:
        await tell_user(conn, resource["submitted_by"], NotificationType.RESOURCE_UPDATE, {
            "title": "Your resource is back", "message": f"\"{resource['title']}\" is in {_place(resource)} again.",
            "link": f"/resources/{resource_id}",
        })


async def buttons(conn, resource: Dict[str, Any], member: Optional[Dict[str, Any]], access: Access) -> Dict[str, bool]:
    """What the page of the resource offers this person."""
    try:
        at_once = await _may_change(conn, resource, member) if member else None
    except ApprovalError:
        at_once = None
    mine = bool(member) and _sent_in_by(resource, member)
    status = resource["approval_status"]
    is_theirs = bool(member) and (access.can_moderate or mine) and not access.is_shared and not resource["event_id"]
    return {
        "is_mine": mine,
        "can_change": at_once is not None,
        "changes_at_once": bool(at_once),
        "can_take_out": is_theirs and (status == "approved" or mine and status == "pending"),
        "can_put_back": is_theirs and access.can_moderate and status == "archived" and (mine or not resource["withdrawn"]),
    }


async def _may_change(conn, resource: Optional[Dict[str, Any]], member: Dict[str, Any]) -> bool:
    """Whether their change needs no approval. Refuses everyone who may not change it."""
    access = await _theirs(conn, resource, member)
    if resource["withdrawn"] and not _sent_in_by(resource, member):
        raise ApprovalError(409, "WITHDRAWN", "Whoever shared it took it out, so only they can change it")
    if access.can_moderate:
        return True
    if resource["community_id"]:
        if not access.can_write:
            raise ApprovalError(403, "MEMBERS_ONLY", access.why_not("change it"))
    else:
        allowed, reason = await resource_submission_access(conn, member)
        if not allowed:
            raise ApprovalError(403, "CANT_SHARE", reason)
    return False


async def _theirs(conn, resource: Optional[Dict[str, Any]], member: Dict[str, Any]) -> Access:
    access = await access_for(conn, member, resource["community_id"]) if resource else None
    mine = bool(resource) and _sent_in_by(resource, member)
    if not access or not (access.can_moderate or mine or resource["approval_status"] == "approved"):
        raise ApprovalError(404, "NOT_FOUND", "Resource not found")
    if not access.can_moderate and not mine:
        raise ApprovalError(403, "NOT_YOURS", "Only the person who shared it and those who approve resources can do this")
    if resource["event_id"]:
        raise ApprovalError(409, "PART_OF_EVENT", "This belongs to an event. Change it on the page of the event")
    return access


def _sent_in_by(resource: Dict[str, Any], member: Dict[str, Any]) -> bool:
    return str(resource["submitted_by"]) == str(member["id"])


def _place(resource: Dict[str, Any]) -> str:
    return resource["community_name"] or "the Resources hub"


async def _log(conn, resource: Dict[str, Any], member: Dict[str, Any], done: str, **details: Any) -> None:
    await AuditService(conn).log_action(
        user_id=str(member["id"]), action=f"resource.{done}", target_type="resource", target_id=str(resource["resource_id"]),
        metadata={"title": resource["title"], **details, **in_community(resource)},
    )
