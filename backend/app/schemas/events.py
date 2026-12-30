"""
Pydantic schemas for Events & Webinars API.
Covers request validation and response serialization.
"""

from datetime import date, datetime, time
from enum import Enum
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.community_spaces import InCommunity


# ─── Enums ────────────────────────────────────────────────────────────────────

class EventType(str, Enum):
    webinar = "webinar"
    conference = "conference"
    training = "training"
    roundtable = "roundtable"


class EventStatus(str, Enum):
    upcoming = "upcoming"
    ongoing = "ongoing"
    completed = "completed"
    cancelled = "cancelled"


PEOPLE_AGREED = "Confirm that the people in the recording know that it is shared"


def check_full_link(value: str, what: str = "The recording needs") -> str:
    """A full https address of a website. Everyone can click it, so nothing that looks like one site and opens another."""
    value = value.strip()
    try:
        parts = urlsplit(value)
        site = parts.hostname or ""
    except ValueError:
        parts, site = None, ""
    if not parts or parts.scheme.lower() != "https" or "." not in site or "@" in parts.netloc or any(c.isspace() for c in value):
        raise ValueError(f"{what} a full link that starts with https://")
    return value


class Speaker(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    about: Optional[str] = Field(None, max_length=200)  # their role or organisation

    @field_validator("name", "about", mode="before")
    @classmethod
    def strip_text(cls, value: Optional[str]) -> Optional[str]:
        return (value.strip() or None) if isinstance(value, str) else value


class RegistrationStatus(str, Enum):
    registered = "registered"
    attended = "attended"
    no_show = "no_show"
    cancelled = "cancelled"


# ─── Response: Event Summary (for list endpoints) ────────────────────────────

class EventSummaryResponse(InCommunity):
    event_id: UUID
    title: str
    event_date: date
    event_time: time
    type: str
    organizer: str
    location: Optional[str] = None
    participants: int = 0
    max_participants: Optional[int] = None
    language: Optional[str] = None
    status: Optional[str] = None
    registration_status: Optional[str] = None  
    registration_deadline: Optional[datetime] = None
    description: Optional[str] = None  # the first part: the list is a summary
    recording_link: Optional[str] = None
    timezone: Optional[str] = None
    starts_at: Optional[datetime] = None  # the moment itself, from the date, the time and the time zone

    model_config = ConfigDict(from_attributes=True)


class EventListResponse(BaseModel):
    data: List[EventSummaryResponse]
    meta: Dict[str, Any]


# ─── Response: Event Details ─────────────────────────────────────────────────

class EventSlides(BaseModel):
    """They are a resource too: its file opens there."""
    resource_id: UUID
    url: Optional[str] = None
    has_file: bool = False
    file_size: Optional[int] = None


class EventDetailResponse(InCommunity):
    event_id: UUID
    title: str
    description: str
    event_date: date
    event_time: time
    timezone: str = "UTC"
    type: str
    organizer: str
    location: Optional[str] = None
    virtual_link: Optional[str] = None  # only for people who may join: see can_join_event
    is_online: Optional[bool] = None  # there is a link to join. Only on the event's own page, like starts_at
    participants: int = 0
    max_participants: Optional[int] = None
    registration_deadline: Optional[datetime] = None
    last_day_to_register: Optional[date] = None  # where the event is. Only on the event's own page, like the slides
    speakers: List[Speaker] = []
    language: Optional[str] = None
    slides: Optional[EventSlides] = None
    status: Optional[str] = None
    tags: List[str] = []
    banner_image: Optional[str] = None
    registration_status: Optional[str] = None
    recording_link: Optional[str] = None
    recording_added_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None
    starts_at: Optional[datetime] = None
    can_change: bool = False  # this person may correct it, cancel it and add its recording
    can_share: bool = False  # this person may share it with other communities, or stop that
    calendar_key: Optional[str] = None  # opens the calendar file of an event of a community
    approval_status: str = "approved"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ─── Suggesting an event, and the admin's decision ──────────────────────────

# Came later than the others (migration 053)
LATER_FIELDS = {"speakers", "language", "max_participants", "last_day_to_register"}


class EventFields(BaseModel):
    """What someone fills in about an event."""
    title: str = Field(..., min_length=5, max_length=500)
    description: str = Field(..., min_length=20, max_length=5000)
    type: EventType
    organizer: str = Field(..., min_length=2, max_length=255)
    event_date: date
    event_time: time
    timezone: str = Field(..., min_length=1, max_length=50)
    location: Optional[str] = Field(None, max_length=255)
    virtual_link: Optional[str] = Field(None, max_length=500)
    speakers: List[Speaker] = Field(default_factory=list, max_length=20)
    language: Optional[str] = Field(None, min_length=2, max_length=10)
    max_participants: Optional[int] = Field(None, ge=1, le=100000)
    last_day_to_register: Optional[date] = None

    def sent(self) -> Dict[str, Any]:
        """Without the later fields that were not sent: they stay as they are."""
        return {name: value for name, value in self.model_dump().items() if name not in LATER_FIELDS or name in self.model_fields_set}

    @field_validator("title", "description", "organizer", "location", "virtual_link", "timezone", mode="before")
    @classmethod
    def strip_text(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if isinstance(value, str) else value

    @field_validator("location")
    @classmethod
    def empty_location(cls, value: Optional[str]) -> Optional[str]:
        return value or None

    @field_validator("language", mode="before")
    @classmethod
    def empty_language(cls, value: Optional[str]) -> Optional[str]:
        return (value.strip().lower() or None) if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_last_day(self):
        if self.last_day_to_register and self.last_day_to_register > self.event_date:
            raise ValueError("The last day to register must be on or before the event date")
        return self

    @field_validator("virtual_link")
    @classmethod
    def check_link(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        if not value.lower().startswith(("https://", "http://")):
            raise ValueError("The online link must start with https://")
        return value


class EventSuggestionRequest(EventFields):
    timezone: str = Field("UTC", min_length=1, max_length=50)
    tags: List[str] = Field(default_factory=list, max_length=10)
    community_id: Optional[UUID] = None  # only for the people who can read this community
    # Only for those whose events need no approval: one that already took place, with its recording
    recording_link: Optional[str] = Field(None, max_length=500)
    people_agreed: bool = False

    @field_validator("recording_link")
    @classmethod
    def check_recording(cls, value: Optional[str]) -> Optional[str]:
        return check_full_link(value) if value and value.strip() else None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags: List[str]) -> List[str]:
        cleaned = [t.strip()[:50] for t in tags if t and t.strip()]
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def check_event(self):
        if self.recording_link:
            if self.event_date > date.today():
                raise ValueError("You can add the recording after the event")
            if not self.people_agreed:
                raise ValueError(PEOPLE_AGREED)
            return self  # it is over: no need to know where to join
        if self.event_date < date.today():
            raise ValueError("The event date can't be in the past")
        if not self.location and not self.virtual_link:
            raise ValueError("Add a location or an online link")
        if self.last_day_to_register and self.last_day_to_register < date.today():
            raise ValueError("The last day to register can't be in the past")
        return self


class EventCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None


class EventChangeResponse(BaseModel):
    changed: List[str] = []
    people_told: int


class RecordingRequest(BaseModel):
    link: str = Field(..., min_length=1, max_length=500)
    people_agreed: bool = False

    @field_validator("link")
    @classmethod
    def check_link(cls, value: str) -> str:
        return check_full_link(value)

    @field_validator("people_agreed")
    @classmethod
    def check_agreed(cls, value: bool) -> bool:
        if not value:
            raise ValueError(PEOPLE_AGREED)
        return value


class RecordingResponse(BaseModel):
    recording_link: str
    recording_added_at: datetime
    people_told: int


class SlidesResponse(BaseModel):
    resource_id: UUID
    people_told: int


class RegisteredPerson(BaseModel):
    user_id: UUID
    name: str


class RegisteredPeopleResponse(BaseModel):
    data: List[RegisteredPerson]


class EventSubmissionResponse(EventDetailResponse):
    created_by: Optional[UUID] = None
    rejection_reason: Optional[str] = None
    reviewed_at: Optional[datetime] = None


class EventSubmissionListResponse(BaseModel):
    data: List[EventSubmissionResponse]
    meta: Dict[str, Any]


class PendingEventResponse(EventSubmissionResponse):
    suggester_name: Optional[str] = None
    suggester_email: Optional[str] = None
    suggester_type: Optional[str] = None


class PendingEventListResponse(BaseModel):
    data: List[PendingEventResponse]
    meta: Dict[str, Any]


# ─── Response: Registration Action ───────────────────────────────────────────

class RegistrationActionResponse(BaseModel):
    status: str
    message: str


# ─── Response: User Event (My Events) ───────────────────────────────────────

class UserEventResponse(BaseModel):
    event_id: UUID
    title: str
    event_date: date
    event_time: Optional[time] = None
    type: Optional[str] = None
    organizer: Optional[str] = None
    location: Optional[str] = None
    virtual_link: Optional[str] = None
    participants: int = 0
    status: str = "upcoming"  # event status
    registration_status: str  # user's registration status

    model_config = ConfigDict(from_attributes=True)


class UserEventListResponse(BaseModel):
    data: List[UserEventResponse]
    meta: Dict[str, Any]
