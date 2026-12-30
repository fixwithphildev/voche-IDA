"""
Correcting or cancelling a published event: by the VOCHE Team, and in a community also by its moderators.

Everyone who registered, and whoever suggested it, is told when it starts at another moment, takes place somewhere
else, gets another link to join, or is cancelled. Other corrections tell nobody.
"""
import logging
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.models.event_model import EventModel
from app.models.resource_model import ResourceModel
from app.schemas.notification import NotificationType
from app.services.audit_service import AuditService
from app.services.event_calendar_service import add_start_times, end_of_day, last_day_to_register
from app.services.item_access import in_community, moderating, who_can_read_event
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def change_event(conn, event_id: str, member: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    """Save the corrected event. Its recording and slides follow. Returns what changed and how many people were told."""
    model = EventModel(conn)
    async with conn.transaction():
        before = await _open_event(model, event_id, member)
        before["last_day_to_register"] = await last_day_to_register(conn, before)
        changed = [field for field, value in values.items() if value != before[field]]
        if not changed:
            return {"changed": [], "people_told": 0}
        over = _is_over(before)
        if over and values["event_date"] > date.today():
            raise ApprovalError(409, "OVER", "This event has taken place, so it can't move. Add a new event instead")
        if not over and values["event_date"] < date.today():
            raise ApprovalError(400, "IN_THE_PAST", "The event date can't be in the past")
        if not over and not values["location"] and not values["virtual_link"]:
            raise ApprovalError(400, "NO_PLACE", "Add a location or an online link")
        places = values.get("max_participants")
        if "max_participants" in changed and places and places < before["participants"]:
            raise ApprovalError(409, "TOO_FEW_PLACES", f"{before['participants']} people have registered, so there can't be fewer places")
        await add_start_times(conn, [before])  # reads the event as it is in the database, so once before and once after
        after = await model.change_event(event_id, {**before, **values, "registration_deadline": await _new_deadline(conn, before, values)})
        await add_start_times(conn, [after])
        await ResourceModel(conn).follow_event(after)
        await AuditService(conn).log_action(
            user_id=str(member["id"]), action="event.changed", target_type="event", target_id=event_id,
            metadata={"title": after["title"], "fields": changed, **in_community(after)},
        )

    news = [] if over else _news(before, after)
    told = await tell_people(conn, after, str(member["id"]), "An event has changed", f"\"{after['title']}\": {' '.join(news)}") if news else 0
    return {"changed": changed, "people_told": told}


async def cancel_event(conn, event_id: str, member: Dict[str, Any], reason: Optional[str]) -> Dict[str, Any]:
    """It stays on VOCHE, marked as cancelled. Returns how many people were told."""
    model = EventModel(conn)
    async with conn.transaction():
        event = await _open_event(model, event_id, member)
        if _is_over(event):
            raise ApprovalError(409, "OVER", "This event has taken place, so you can't cancel it")
        await model.cancel_event(event_id, reason)
        await AuditService(conn).log_action(
            user_id=str(member["id"]), action="event.cancelled", target_type="event", target_id=event_id,
            metadata={"title": event["title"], "reason": reason, **in_community(event)},
        )
    message = f"\"{event['title']}\" on {day_in_words(event['event_date'])} is cancelled."
    told = await tell_people(conn, event, str(member["id"]), "An event is cancelled", f"{message} {reason}" if reason else message)
    return {"people_told": told}


async def tell_people(conn, event: Dict[str, Any], done_by: str, title: str, message: str) -> int:
    """Everyone who registered and whoever suggested it, except the person who did this. A failure is logged and
    never undoes the change."""
    try:
        people = set(await EventModel(conn).registered_user_ids(event["event_id"]))
        if event.get("created_by"):
            people.add(str(event["created_by"]))
        people = set(await who_can_read_event(conn, event["event_id"], list(people)))
        return await NotificationService(conn).notify_bulk(sorted(people - {done_by}), NotificationType.EVENT_UPDATE, {
            "title": title, "message": message, "link": f"/events/{event['event_id']}",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell people about event {event['event_id']}: {e}")
        return 0


async def _open_event(model: EventModel, event_id: str, member: Dict[str, Any]) -> Dict[str, Any]:
    event = await model.get_for_change(event_id)
    if event:
        await moderating(model.conn, member, event["community_id"], "Event")
    if not event or event["approval_status"] != "approved":
        raise ApprovalError(404, "NOT_FOUND", "Event not found")
    if event["status"] == "cancelled":
        raise ApprovalError(409, "CANCELLED", "This event is cancelled")
    return event


async def _new_deadline(conn, before: Dict[str, Any], values: Dict[str, Any]) -> Optional[datetime]:
    """When nobody chose another last day, it moves as many days as the event, or a postponed event would stay closed."""
    if "last_day_to_register" in values and values["last_day_to_register"] != before["last_day_to_register"]:
        return await end_of_day(conn, values["last_day_to_register"], values["timezone"])
    if "last_day_to_register" in values or not before["registration_deadline"]:
        return before["registration_deadline"]
    return before["registration_deadline"] + (values["event_date"] - before["event_date"])


def _is_over(event: Dict[str, Any]) -> bool:
    return event["status"] == "completed" or event["event_date"] < date.today()


def _news(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    """What people who want to come have to know."""
    def moment(event):  # the same hour in another time zone is another moment, and the other way around
        return event["starts_at"] or (event["event_date"], event["event_time"], event["timezone"])

    news = []
    if moment(before) != moment(after):
        news.append(f"It now starts on {day_in_words(after['event_date'])} at {after['event_time']:%H:%M} ({clock_in_words(after['timezone'])}).")
    if after["location"] != before["location"] and after["location"]:
        news.append(f"The place is now: {after['location']}.")
    if after["virtual_link"] != before["virtual_link"]:
        news.append("There is a new link to join." if after["virtual_link"] else "You can't join it online any more.")
    return news


def day_in_words(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B %Y}"


def clock_in_words(zone: str) -> str:
    """"Lagos time", like on the website (utils/events.ts)."""
    return f"{zone.split('/')[-1].replace('_', ' ')} time" if "/" in zone else zone
