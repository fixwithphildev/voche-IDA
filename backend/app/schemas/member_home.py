"""Pydantic schemas for the home page of a member."""
from datetime import date, datetime, time
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel

from app.schemas.events import EventSummaryResponse


class FeedItem(BaseModel):
    """Something new: a post, an event or a resource."""
    kind: Literal["post", "event", "resource"]
    item_id: UUID
    title: str
    text: Optional[str] = None  # the first part
    type: Optional[str] = None  # of post, event or resource
    author_name: Optional[str] = None  # only of a post
    event_date: Optional[date] = None
    event_time: Optional[time] = None
    timezone: Optional[str] = None
    starts_at: Optional[datetime] = None  # the moment itself, as in EventSummaryResponse
    published_at: datetime
    is_shared: bool  # by a community this person is not in
    community_id: Optional[UUID] = None  # None: an event or resource for all of VOCHE
    community_name: Optional[str] = None
    community_slug: Optional[str] = None  # None: an open forum
    community_short_name: Optional[str] = None
    community_colour: Optional[str] = None
    community_logo: Optional[str] = None


class Feed(BaseModel):
    data: List[FeedItem]
    has_more: bool


class CalendarEvent(EventSummaryResponse):
    in_my_communities: bool  # it belongs to a community this person is in, or was shared with one


class CalendarLink(BaseModel):
    """The private link to someone's own calendar. The website makes the address from the key."""
    key: str
    created_at: datetime
