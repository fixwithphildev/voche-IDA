"""
Reminders for people who registered for an event: one the day before, and one shortly before it starts.

A job runs every hour (cron_manager). The free server sleeps while nobody visits, and its jobs with it; the reminders then
come when it wakes up, as long as the event hasn't started. Someone who registered on the last day only gets the second one.
"""
import logging
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.schemas.notification import NotificationType
from app.services.event_calendar_service import add_start_times
from app.services.event_change_service import clock_in_words, day_in_words
from app.services.item_access import who_can_read_event
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

DAY = timedelta(hours=24)
SOON = timedelta(minutes=75)  # a bit more than the hour between two rounds, so no event falls between them


async def send_event_reminders(conn, now: Optional[datetime] = None) -> int:
    """Returns how many people were reminded. An event that fails doesn't stop the others."""
    now = now or datetime.now(timezone.utc)
    events = [dict(row) for row in await conn.fetch(
        """
        SELECT e.event_id, e.title, e.event_date, e.event_time, e.timezone, e.location, e.virtual_link IS NOT NULL AS is_online
        FROM events e
        WHERE e.approval_status = 'approved' AND e.status NOT IN ('cancelled', 'completed')
          AND e.event_date BETWEEN $1::date - 1 AND $1::date + 2
          AND EXISTS (SELECT 1 FROM event_registrations r WHERE r.event_id = e.event_id AND r.status = 'registered')
        ORDER BY e.event_date, e.event_time
        """,
        now.date(),
    )]
    await add_start_times(conn, events)
    reminded = 0
    for event in events:
        try:
            reminded += await _remind(conn, event, now)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not send reminders for event {event['event_id']}: {e}")
    return reminded


async def _remind(conn, event: Dict[str, Any], now: datetime) -> int:
    # In an unknown time zone we only know the day. It counts from midnight, and there is no second reminder
    start = event["starts_at"] or datetime.combine(event["event_date"], time(), timezone.utc)
    left = start - now
    if not timedelta(0) < left <= DAY:
        return 0
    if left <= SOON and event["starts_at"]:
        people = await _not_yet_reminded(conn, "soon_reminder_for", event["event_id"], start)
        title, when = f"Starting soon: {_short(event['title'])}", f"It starts at {_hour(event)}."
    else:
        people = await _not_yet_reminded(conn, "day_reminder_for", event["event_id"], start, registered_by=start - DAY)
        title, when = f"Reminder: {_short(event['title'])}", f"It starts on {day_in_words(event['event_date'])} at {_hour(event)}."
    people = await who_can_read_event(conn, event["event_id"], people)
    where = [f"Place: {event['location']}."] if event["location"] else []
    if event["is_online"]:
        where.append("You find the link to join on its page.")
    return await NotificationService(conn).notify_bulk(people, NotificationType.EVENT_REMINDER, {
        "title": title, "message": " ".join([when, *where]), "link": f"/events/{event['event_id']}",
    })


async def _not_yet_reminded(conn, reminder: str, event_id: Any, start: datetime, registered_by: Optional[datetime] = None) -> List[str]:
    """Marks them as reminded, so nobody hears it twice."""
    rows = await conn.fetch(
        f"""
        UPDATE event_registrations SET {reminder} = $2
        WHERE event_id = $1 AND status = 'registered' AND {reminder} IS DISTINCT FROM $2
          AND ($3::timestamptz IS NULL OR updated_at <= $3)
        RETURNING user_id
        """,
        event_id, start, registered_by,
    )
    return [str(row["user_id"]) for row in rows]


def _hour(event: Dict[str, Any]) -> str:
    return f"{event['event_time']:%H:%M} ({clock_in_words(event['timezone'])})"


def _short(title: str) -> str:
    """The title of a notification has room for 255 letters."""
    return title if len(title) <= 200 else f"{title[:199]}…"
