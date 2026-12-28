"""Sharing posts, events and resources between communities (community_share_service)."""
from datetime import date, datetime
from typing import List, Literal, Optional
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
    from_name: str
    from_slug: str
    shared_by_name: Optional[str] = None
    status: Literal["pending", "accepted"]
    created_at: datetime
