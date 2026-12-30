"""Events for someone's own calendar: when each one really starts, and the files that iPhone, Outlook and others open. A
file has one event, or all those of a member: their calendar program reads that one again and again, through a private link."""
import hashlib
import hmac
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

import jwt

from app.core.config import settings

# Nobody is asked when an event ends. The website uses the same length for Google Calendar (utils/events.ts).
LENGTH = timedelta(hours=1)
KEY_LIFETIME = timedelta(days=1)  # a page can stay open for hours before someone clicks

_zone_names: set[str] = set()


async def _load_zone_names(conn) -> None:
    if not _zone_names:  # reading them takes the database half a second, so once
        _zone_names.update(r["name"] for r in await conn.fetch("SELECT name FROM pg_timezone_names"))


async def end_of_day(conn, day: Optional[date], zone: str) -> Optional[datetime]:
    """The midnight after that day, where the event is. In UTC when its time zone is not a known one."""
    if not day:
        return None
    await _load_zone_names(conn)
    return await conn.fetchval("SELECT ($1::date + 1)::timestamp AT TIME ZONE $2", day, zone if zone in _zone_names else "UTC")


async def last_day_to_register(conn, event: Dict[str, Any]) -> Optional[date]:
    """The day of its deadline, where the event is. The other way around from end_of_day."""
    if not event["registration_deadline"]:
        return None
    await _load_zone_names(conn)
    return await conn.fetchval(
        "SELECT (($1::timestamptz - INTERVAL '1 second') AT TIME ZONE $2)::date",
        event["registration_deadline"], event["timezone"] if event["timezone"] in _zone_names else "UTC",
    )


async def add_start_times(conn, events: List[Dict[str, Any]]) -> None:
    """Adds starts_at, the moment each one starts. None when its time zone is not a known one: better no hour than a
    wrong one."""
    await _load_zone_names(conn)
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


def link_key(link_id: UUID) -> str:
    """What opens the calendar of a member (calendar_links). It works until they make a new link or remove it."""
    signature = hmac.new(_signing_key(), b"calendar of a member " + link_id.bytes, hashlib.sha256).hexdigest()
    return f"{link_id.hex}{signature[:32]}"


def link_in(key: str) -> Optional[UUID]:
    """The link a key was made for. None when we didn't make it."""
    try:
        link_id = UUID(key[:32])
    except ValueError:
        return None
    return link_id if hmac.compare_digest(link_key(link_id).encode(), key.encode()) else None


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


def _entry(event: Dict[str, Any]) -> List[str]:
    """In UTC: each calendar shows it at the hour where the person is. An event without a known hour takes the whole day."""
    def moment(value: datetime) -> str:
        return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    start, day = event["starts_at"], event["event_date"]
    is_cancelled = event["status"] == "cancelled"
    page = f"{settings.frontend_url.rstrip('/')}/events/{event['event_id']}"
    return [
        "BEGIN:VEVENT",
        f"UID:{event['event_id']}@voche.org",
        f"DTSTAMP:{moment(datetime.now(timezone.utc))}",
        f"DTSTART:{moment(start)}" if start else f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
        f"DTEND:{moment(start + LENGTH)}" if start else f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{'Cancelled: ' if is_cancelled else ''}{_text(event['title'])}",
        f"DESCRIPTION:{_text(event['description'])}\\n\\n{_text(page)}",
        *([f"LOCATION:{_text(event['location'])}"] if event.get("location") else []),
        *(["STATUS:CANCELLED"] if is_cancelled else []),
        f"URL:{page}",
        "END:VEVENT",
    ]


def _file(lines: List[str]) -> str:
    """In the iCalendar format (RFC 5545)."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//VOCHE//Events//EN", *lines, "END:VCALENDAR"]
    return "".join(f"{_folded(line)}\r\n" for line in lines)


def calendar_file(event: Dict[str, Any]) -> str:
    return _file(_entry(event))


def calendar_of_member(events: List[Dict[str, Any]]) -> str:
    """Asks the calendar program to look for changes a few times a day. Google decides that for itself."""
    about = ["X-WR-CALNAME:VOCHE", "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    return _file([*about, *(line for event in events for line in _entry(event))])


def file_name(event: Dict[str, Any]) -> str:
    name = re.sub(r"[^\w -]", "", event["title"])[:60].strip()
    return f"{name or 'event'}.ics"
