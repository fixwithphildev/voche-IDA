"""Communities with a space of their own (community_space_service)."""
from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

Role = Literal["guest", "member", "moderator", "admin", "owner"]
Visibility = Literal["public", "listed", "hidden"]
Joining = Literal["open", "request", "invite"]
Colour = Literal["blue", "teal", "purple", "coral", "green", "ink"]


class SpaceSummary(BaseModel):
    slug: str
    name: str
    short_name: Optional[str] = None
    description: Optional[str] = None
    colour: str
    logo: Optional[str] = None
    visibility: Visibility
    joining: Joining
    member_count: int
    post_count: int
    my_role: Optional[Role] = None
    my_status: Optional[str] = None


class SpaceDetails(SpaceSummary):
    community_id: UUID
    rules: Optional[str] = None
    invited: bool  # opened with a working invitation link
    can_read: bool
    can_write: bool
    can_moderate: bool
    can_manage: bool
    can_name_admins: bool
    waiting_requests: int
    waiting_posts: int
    waiting_items: int  # events and resources


class InCommunity(BaseModel):
    """Where an event or a resource belongs. Empty: it is for all of VOCHE."""
    community_slug: Optional[str] = None
    community_name: Optional[str] = None


class SpaceMember(BaseModel):
    user_id: UUID
    display_name: str
    avatar: Optional[str] = None
    role: Role
    joined_at: datetime
    is_verified_hcp: bool = False


class SpaceMemberList(BaseModel):
    data: List[SpaceMember]
    meta: Dict[str, Any]


class JoinRequest(BaseModel):
    invite: Optional[str] = Field(None, max_length=64)
    note: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]] = None


class JoinResponse(BaseModel):
    status: Literal["active", "requested"]


class WaitingRequest(BaseModel):
    user_id: UUID
    display_name: str
    avatar: Optional[str] = None
    note: Optional[str] = None
    asked_at: datetime
    is_verified_hcp: bool = False


class Invite(BaseModel):
    token: str
    expires_at: datetime


class RequestsResponse(BaseModel):
    requests: List[WaitingRequest]
    invite: Optional[Invite] = None


class RequestDecision(BaseModel):
    accept: bool


class RoleChange(BaseModel):
    role: Role


class SpaceSettings(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    rules: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]] = None
    colour: Colour
    visibility: Visibility
    joining: Joining


class WaitingPost(BaseModel):
    post_id: UUID
    community_id: UUID
    title: str
    content: str
    post_type: str
    author_name: Optional[str] = None
    created_at: datetime
    was_edited: bool


class PostDecision(BaseModel):
    publish: bool
    reason: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]] = None


class PinRequest(BaseModel):
    pinned: bool
