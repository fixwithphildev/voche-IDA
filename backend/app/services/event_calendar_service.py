"""An event for someone's own calendar: when it really starts, and the file that iPhone, Outlook and others open."""
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import jwt

from app.core.config import settings

# Nobody is asked when an event ends. The website uses the same length for Google Calendar (utils/events.ts).
LENGTH = timedelta(hours=1)
KEY_LIFETIME = timedelta(days=1)  # a page can stay open for hours before someone clicks

_zone_names: set[str] = set()


async def add_start_times(conn, events: List[Dict[str, Any]]) -> None:
    """Adds starts_at, the moment each one starts. None when its time zone is not a known one: better no hour than a
    wrong one."""
    if not _zone_names:  # reading them takes the database half a second, so once
        _zone_names.update(r["name"] for r in await conn.fetch("SELECT name FROM pg_timezone_names"))
    rows = await conn.fetch(
        "SELECT event_id, (event_date + event_time) AT TIME ZONE timezone AS moment FROM events WHERE event_id = ANY($1::uuid[])",
        [e["event_id"] for e in events if e["timezone"] in _zone_names],
    )
    moments = {str(r["event_id"]): r["moment"] for r in rows}
    for event in events:
        event["starts_at"] = moments.get(str(event["event_id"]))


def _signing_key() -> bytes:
    return hmac.new(settings.secret_key.encode(), b"voche calendar files", hashlib.sha256).digest()


def calendar_key(event_id: Any) -> str:
    """Phones open the calendar file without a sign-in. For an event of a community its address has this key in it, which
    only the people who can see the event get."""
    expires_at = datetime.now(timezone.utc) + KEY_LIFETIME
    return jwt.encode({"sub": str(event_id), "exp": expires_at}, _signing_key(), algorithm="HS256")


def key_opens(key: Optional[str], event_id: Any) -> bool:
    try:
        claims = jwt.decode(key or "", _signing_key(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return False
    return claims["sub"] == str(event_id)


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


def calendar_file(event: Dict[str, Any]) -> str:
    """The event in the iCalendar format (RFC 5545). In UTC: each calendar shows it at the hour where the person is."""
    def moment(value: datetime) -> str:
        return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    start = event["starts_at"]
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
