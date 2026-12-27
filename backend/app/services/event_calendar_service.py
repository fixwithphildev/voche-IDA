"""An event for someone's own calendar: when it really starts, and the file that iPhone, Outlook and others open."""
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.core.config import settings

# Nobody is asked when an event ends. The website uses the same length for Google Calendar (utils/events.ts).
LENGTH = timedelta(hours=1)

_zone_names: set[str] = set()


async def starts_at(conn, event: Dict[str, Any]) -> Optional[datetime]:
    """The moment it starts. None when its time zone is not a known one: better no calendar entry than a wrong hour."""
    if not _zone_names:  # reading them takes the database half a second, so once
        _zone_names.update(r["name"] for r in await conn.fetch("SELECT name FROM pg_timezone_names"))
    if event["timezone"] not in _zone_names:
        return None
    return await conn.fetchval(
        "SELECT (event_date + event_time) AT TIME ZONE timezone FROM events WHERE event_id = $1", event["event_id"],
    )


def _text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", value)
    return re.sub(r"([\\;,])", r"\\\1", value).replace("\n", "\\n")


def _folded(line: str) -> str:
    """The format allows 75 bytes in a line. A longer one goes on in the next, after a space."""
    parts, part = [], ""
    for letter in line:
        if len((part + letter).encode()) > 74:
            parts.append(part)
            part = ""
        part += letter
    return "\r\n ".join([*parts, part])


def calendar_file(event: Dict[str, Any], start: datetime) -> str:
    """The event in the iCalendar format (RFC 5545). In UTC: each calendar shows it at the hour where the person is."""
    def moment(value: datetime) -> str:
        return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    page = f"{settings.frontend_url.rstrip('/')}/events/{event['event_id']}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//VOCHE//Events//EN",
        "BEGIN:VEVENT",
        f"UID:{event['event_id']}@voche.org",
        f"DTSTAMP:{moment(datetime.now(timezone.utc))}",
        f"DTSTART:{moment(start)}",
        f"DTEND:{moment(start + LENGTH)}",
        f"SUMMARY:{_text(event['title'])}",
        f"DESCRIPTION:{_text(event['description'])}\\n\\n{_text(page)}",
        *([f"LOCATION:{_text(event['location'])}"] if event.get("location") else []),
        f"URL:{page}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_folded(line)}\r\n" for line in lines)


def file_name(event: Dict[str, Any]) -> str:
    name = re.sub(r"[^\w -]", "", event["title"])[:60].strip()
    return f"{name or 'event'}.ics"
