"""
Recordings of events: the VOCHE Team adds a link to the video after the event.

The people who registered are told once, when the first link is added. Correcting or removing the link tells nobody.
"""
import logging
from datetime import date
from typing import Any, Dict

from app.models.event_model import EventModel
from app.schemas.notification import NotificationType
from app.services.approval_service import ApprovalError
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def set_recording(conn, event_id: str, member: Dict[str, Any], link: str) -> Dict[str, Any]:
    """Add the link, or correct it. Returns what was saved and how many people were told."""
    model = EventModel(conn)
    async with conn.transaction():
        event = await _published_event(model, event_id)
        if event["status"] == "cancelled":
            raise ApprovalError(409, "CANCELLED", "This event was cancelled, so it has no recording")
        if event["event_date"] > date.today():
            raise ApprovalError(409, "NOT_YET", "You can add the recording after the event")
        first_time = event["recording_told_at"] is None
        saved = await model.set_recording(event_id, link, str(member["id"]))
        await AuditService(conn).log_action(
            user_id=str(member["id"]),
            action="event.recording_changed" if event["recording_link"] else "event.recording_added",
            target_type="event",
            target_id=event_id,
            metadata={"title": event["title"], "link": link, "people_agreed": True},
        )

    told = await _tell_registered(conn, event, str(member["id"])) if first_time else 0
    return {**saved, "people_told": told}


async def remove_recording(conn, event_id: str, member: Dict[str, Any]) -> None:
    model = EventModel(conn)
    async with conn.transaction():
        event = await _published_event(model, event_id)
        if not event["recording_link"]:
            raise ApprovalError(404, "NO_RECORDING", "This event has no recording")
        await model.clear_recording(event_id)
        await AuditService(conn).log_action(
            user_id=str(member["id"]),
            action="event.recording_removed",
            target_type="event",
            target_id=event_id,
            metadata={"title": event["title"], "link": event["recording_link"]},
        )


async def _published_event(model: EventModel, event_id: str) -> Dict[str, Any]:
    event = await model.get_for_recording(event_id)
    if not event or event["approval_status"] != "approved":
        raise ApprovalError(404, "NOT_FOUND", "Event not found")
    return event


async def _tell_registered(conn, event: Dict[str, Any], added_by: str) -> int:
    """A failure is logged and never undoes the link."""
    try:
        people = [p for p in await EventModel(conn).registered_user_ids(event["event_id"]) if p != added_by]
        return await NotificationService(conn).notify_bulk(people, NotificationType.EVENT_UPDATE, {
            "title": "The recording is ready",
            "message": f"You can now watch the recording of \"{event['title']}\".",
            "link": f"/events/{event['event_id']}",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell people about the recording of event {event['event_id']}: {e}")
        return 0
