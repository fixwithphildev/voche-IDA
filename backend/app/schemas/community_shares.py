"""Sharing posts, events and resources between communities (community_share_service)."""
from datetime import date, datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

ItemKind = Literal["post", "event", "resource"]


class NewShare(BaseModel):
    community: Optional[str] = Field(..., max_length=60, description="The address of the other community. Null: all of VOCHE")


class ShareResult(BaseModel):
    status: Literal["pending", "accepted"]


class ShareDecision(BaseModel):
    accept: bool


class SharedPlace(BaseModel):
    """One place where something is shared. Without a name: all of VOCHE."""
    share_id: UUID
    to_slug: Optional[str] = None
    to_name: Optional[str] = None
    status: Literal["pending", "accepted", "declined"]
    shared_by_name: Optional[str] = None
    created_at: datetime
    can_stop: bool


class ItemShares(BaseModel):
    why_not: Optional[str] = None  # why this person can't share it anywhere else
    shares: List[SharedPlace]


class ReceivedShare(BaseModel):
    share_id: UUID
    kind: ItemKind
    title: str
    text: Optional[str] = None  # the first part
    link: str
    event_date: Optional[date] = None
    is_announcement: bool  # with all of VOCHE it is news, on the front page
    from_name: str
    from_slug: str
    shared_by_name: Optional[str] = None
    status: Literal["pending", "accepted"]
    created_at: datetime


class NewsItem(BaseModel):
    """An announcement that a community shared with all of VOCHE."""
    post_id: UUID
    community_id: UUID
    title: str
    text: Optional[str] = None  # the first part
    published_at: datetime
    community_name: str
    community_slug: str
    community_short_name: Optional[str] = None
    community_colour: str
    community_logo: Optional[str] = None


class NewsList(BaseModel):
    data: List[NewsItem]
    meta: Dict[str, int]
