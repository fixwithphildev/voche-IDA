"""Communities with a space of their own (community_space_service)."""
from datetime import date, datetime
from typing import Annotated, Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.messaging import MessageFile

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
    # What a committee, board, team or working group is in
    parent_slug: Optional[str] = None
    parent_name: Optional[str] = None
    # Only for a working group
    is_group: bool = False
    due_on: Optional[date] = None
    finished_at: Optional[datetime] = None  # nobody can write in it any more


class SpaceDetails(SpaceSummary):
    community_id: UUID
    banner: Optional[str] = None  # a wide picture at the top of its page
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
    waiting_shares: int  # what other communities want to share with this one
    members_can_share: bool  # outside this community. Its admins always can
    committee_count: int  # the ones this person may know about
    group_count: int  # working groups, in the same way
    top_name: Optional[str] = None  # for a working group in a committee: the community the committee is in
    outcome: Optional[str] = None  # what came out of a finished working group
    chat_id: Optional[UUID] = None  # the chat of a working group, for the people in it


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


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class SpaceSettings(BaseModel):
    name: Optional[Name] = None  # only the name of a committee or a working group can change
    due_on: Optional[date] = None  # only for a working group
    description: Description
    rules: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]] = None
    colour: Colour
    visibility: Visibility
    joining: Joining
    members_can_share: Optional[bool] = None  # empty: as it is


class NewCommittee(BaseModel):
    name: Name
    description: Description
    visibility: Visibility = "listed"
    joining: Joining = "request"


class NewGroup(NewCommittee):
    """description: what the group should get done."""
    due_on: Optional[date] = None


class CommitteeAddress(BaseModel):
    slug: str
    name: str
    is_group: bool = False


class GroupResult(BaseModel):
    outcome: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]] = None


class WaitingPost(BaseModel):
    post_id: UUID
    comment_id: Optional[UUID] = None  # a reply to that post
    community_id: UUID
    title: str
    content: str
    post_type: str
    author_name: Optional[str] = None
    created_at: datetime
    was_edited: bool
    files: List[MessageFile] = []


class PostDecision(BaseModel):
    publish: bool
    reason: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]] = None


class PinRequest(BaseModel):
    pinned: bool
