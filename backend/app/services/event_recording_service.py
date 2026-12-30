"""
Recordings and slides of events: the VOCHE Team, and in a community also its moderators, add them after the event.

A recording is a link to the video. Slides are a PDF or a link. Both are also resources, so that people find them there.
The people who registered are told once, when the first link or file is added. Correcting or removing it tells nobody.
"""
from datetime import date
from typing import Any, Dict, Optional

from fastapi import UploadFile

from app.core.errors import ApprovalError
from app.models.event_model import EventModel
from app.models.resource_model import ResourceModel
from app.services.approval_service import delete_resource_file, store_resource_file
from app.services.audit_service import AuditService
from app.services.event_change_service import tell_people
from app.services.item_access import in_community, moderating


async def set_recording(conn, event_id: str, member: Dict[str, Any], link: str) -> Dict[str, Any]:
    """Add the link, or correct it. Returns what was saved and how many people were told."""
    model = EventModel(conn)
    async with conn.transaction():
        event = await _past_event(model, event_id, member, "recording")
        saved = await model.set_recording(event_id, link, str(member["id"]))
        await ResourceModel(conn).save_event_part(event, "recording", str(member["id"]), url=link)
        await _log(conn, event, member, "recording", "changed" if event["recording_link"] else "added", link=link, people_agreed=True)

    told = await tell_people(
        conn, event, str(member["id"]), "The recording is ready", f"You can now watch the recording of \"{event['title']}\".",
    ) if event["recording_told_at"] is None else 0
    return {**saved, "people_told": told}


async def remove_recording(conn, event_id: str, member: Dict[str, Any]) -> None:
    model = EventModel(conn)
    async with conn.transaction():
        event = await _published_event(model, event_id, member)
        if not event["recording_link"]:
            raise ApprovalError(404, "NO_RECORDING", "This event has no recording")
        await model.clear_recording(event_id)
        await ResourceModel(conn).delete_event_part(event_id, "recording")
        await _log(conn, event, member, "recording", "removed", link=event["recording_link"])


async def set_slides(conn, event_id: str, member: Dict[str, Any], link: Optional[str], file: Optional[UploadFile]) -> Dict[str, Any]:
    """Add a PDF or a link, or replace what was there. Returns the resource and how many people were told."""
    model, resources = EventModel(conn), ResourceModel(conn)
    await _past_event(model, event_id, member, "slides")  # before their file is stored
    if file and not (await file.read(5)).startswith(b"%PDF-"):
        raise ApprovalError(400, "PDF_ONLY", "Save the slides as a PDF first, or add a link to them")
    if file:
        await file.seek(0)
    file_info = await store_resource_file(file, "document") if file else None
    try:
        async with conn.transaction():
            event = await _past_event(model, event_id, member, "slides")
            before = await resources.get_event_part(event_id, "slides")
            resource_id = await resources.save_event_part(event, "slides", str(member["id"]), url=link, file_info=file_info)
            await model.set_slides_told(event_id)
            await _log(conn, event, member, "slides", "changed" if before else "added", link=link, file=(file_info or {}).get("file_name"))
    except Exception:
        await delete_resource_file((file_info or {}).get("file_key"))
        raise
    await delete_resource_file((before or {}).get("file_key"))

    told = await tell_people(
        conn, event, str(member["id"]), "The slides are ready", f"You can now open the slides of \"{event['title']}\".",
    ) if event["slides_told_at"] is None else 0
    return {"resource_id": resource_id, "people_told": told}


async def remove_slides(conn, event_id: str, member: Dict[str, Any]) -> None:
    async with conn.transaction():
        event = await _published_event(EventModel(conn), event_id, member)
        slides = await ResourceModel(conn).get_event_part(event_id, "slides")
        if not slides:
            raise ApprovalError(404, "NO_SLIDES", "This event has no slides")
        await ResourceModel(conn).delete_event_part(event_id, "slides")
        await _log(conn, event, member, "slides", "removed")
    await delete_resource_file(slides["file_key"])


async def _past_event(model: EventModel, event_id: str, member: Dict[str, Any], what: str) -> Dict[str, Any]:
    event = await _published_event(model, event_id, member)
    if event["status"] == "cancelled":
        raise ApprovalError(409, "CANCELLED", f"This event was cancelled, so it has no {what}")
    if event["event_date"] > date.today():
        raise ApprovalError(409, "NOT_YET", f"You can add the {what} after the event")
    return event


async def _published_event(model: EventModel, event_id: str, member: Dict[str, Any]) -> Dict[str, Any]:
    event = await model.get_for_recording(event_id)
    if event:
        await moderating(model.conn, member, event["community_id"], "Event")
    if not event or event["approval_status"] != "approved":
        raise ApprovalError(404, "NOT_FOUND", "Event not found")
    return event


async def _log(conn, event: Dict[str, Any], member: Dict[str, Any], what: str, done: str, **details: Any) -> None:
    await AuditService(conn).log_action(
        user_id=str(member["id"]), action=f"event.{what}_{done}", target_type="event", target_id=str(event["event_id"]),
        metadata={"title": event["title"], **details, **in_community(event)},
    )
