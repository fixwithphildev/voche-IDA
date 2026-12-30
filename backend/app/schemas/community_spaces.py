"""Communities with a space of their own (community_space_service)."""
from datetime import date, datetime
from typing import Annotated, Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator, model_validator

from app.core.places import LANGUAGES
from app.schemas.directory import a_web_address
from app.schemas.messaging import MessageFile

Role = Literal["guest", "member", "moderator", "admin", "owner"]
Visibility = Literal["public", "listed", "hidden"]
Joining = Literal["open", "request", "invite"]
Colour = Literal["blue", "teal", "purple", "coral", "green", "ink"]
Section = Literal["discussions", "events", "resources", "members"]
Hosting = Literal["own", "member", "fee"]  # VOCHE's own, free for a member of IDA, or for a yearly fee


def _known_language(value: str) -> str:
    if value not in LANGUAGES:
        raise ValueError("Choose a language from the list")
    return value


Language = Annotated[str, AfterValidator(_known_language)]  # ISO code, as es


class Partner(BaseModel):
    """A community that runs a joint space."""
    slug: str
    name: str
    short_name: Optional[str] = None
    you_run_it: bool = False  # this person decides for that community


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
    language: str = "en"
    sections_off: List[Section] = []  # what it doesn't use
    # Only for a joint space
    is_joint: bool = False
    partners: List[Partner] = []  # who runs it


class SpaceDetails(SpaceSummary):
    community_id: UUID
    banner: Optional[str] = None  # a wide picture at the top of its page
    rules: Optional[str] = None
    has_chat: bool  # one chat for everybody in it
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
    waiting_reports: int  # posts, replies and chat messages that members reported
    guest_until: Optional[date] = None  # this person's last day, if they are a guest with one
    muted_until: Optional[datetime] = None  # until then this person can't write here
    members_can_share: bool  # outside this community. Its admins always can
    committee_count: int  # the ones this person may know about
    group_count: int  # working groups, in the same way
    joint_count: int  # joint spaces that this community runs with others
    waiting_joint: int  # joint spaces it was asked to run too: for its admins
    invited_partners: List[Partner] = []  # for the admins of a joint space: who still has to answer
    top_name: Optional[str] = None  # for a working group in a committee: the community the committee is in
    outcome: Optional[str] = None  # what came out of a finished working group
    chat_id: Optional[UUID] = None  # its chat, for the people in it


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
    # Only for the moderators
    guest_until: Optional[date] = None
    muted_until: Optional[datetime] = None
    warnings: int = 0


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
    guest_until: Optional[date] = None  # the last day of a guest. Empty: no end


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class SpaceSettings(BaseModel):
    name: Optional[Name] = None  # of a community itself, only a VOCHE admin can change it
    due_on: Optional[date] = None  # only for a working group
    description: Description
    rules: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]] = None
    colour: Colour
    visibility: Visibility
    joining: Joining
    # Empty: as it is
    members_can_share: Optional[bool] = None
    sections_off: Optional[Annotated[List[Section], AfterValidator(lambda sections: sorted(set(sections)))]] = None
    has_chat: Optional[bool] = None
    language: Optional[Language] = None


class NewCommittee(BaseModel):
    name: Name
    description: Description
    visibility: Visibility = "listed"
    joining: Joining = "request"


class NewGroup(NewCommittee):
    """description: what the group should get done."""
    due_on: Optional[date] = None


class NewJointSpace(BaseModel):
    name: Name
    description: Description
    visibility: Literal["public", "listed"] = "listed"
    joining: Joining = "request"
    partners: Annotated[List[Annotated[str, StringConstraints(max_length=60)]], Field(min_length=1, max_length=9)]  # the communities to ask


class CommitteeAddress(BaseModel):
    slug: str
    name: str
    is_group: bool = False
    is_joint: bool = False


class JointInvitation(BaseModel):
    """To run a joint space too."""
    slug: str
    name: str
    description: Optional[str] = None
    visibility: Visibility
    run_by: List[str]
    asked_at: datetime


class PartnerInvitation(BaseModel):
    slug: Annotated[str, StringConstraints(max_length=60)]


class GroupResult(BaseModel):
    outcome: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]] = None


# ── Asking for a community, and starting one (community_hosting_service) ────
class ApplicationIn(BaseModel):
    organisation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    name: Name  # of the community
    purpose: Description
    run_by: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    link: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] = None
    language: Language = "en"
    membership: Literal["yes", "no", "unsure"]  # is the organisation a member of IDA

    @field_validator("link")
    @classmethod
    def web_address(cls, value: Optional[str]) -> Optional[str]:
        return a_web_address(value or None, "https://www.your-organisation.org")


class Application(ApplicationIn):
    id: UUID
    status: Literal["pending", "approved", "refused"]
    submitted_at: datetime
    decided_at: Optional[datetime] = None
    reason: Optional[str] = None  # why not
    community_slug: Optional[str] = None  # what a yes made, while it is open


class WaitingApplication(ApplicationIn):
    """For the VOCHE admins."""
    id: UUID
    submitted_at: datetime
    user_id: UUID
    display_name: str
    email: str
    refused_before: int


class HostedCommunity(BaseModel):
    slug: str
    name: str
    visibility: Visibility
    hosting: Hosting
    is_open: bool  # False: closed
    member_count: int
    owners: List[str]


class HostingOverview(BaseModel):
    waiting: List[WaitingApplication]
    communities: List[HostedCommunity]


class ApplicationDecision(BaseModel):
    approve: bool
    submitted_at: datetime = Field(..., description="The version that was read")
    reason: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]] = None
    # Only for a yes. Empty: the name they asked for
    name: Optional[Name] = None
    hosting: Hosting = "member"


class NewCommunity(NewCommittee):
    """Started by a VOCHE admin, who becomes its first owner."""
    language: Language = "en"
    hosting: Hosting = "own"


class HostingChange(BaseModel):
    hosting: Hosting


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


# ── Reports, warnings and mutes (community_moderation_service) ──────────────
Why = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]  # the person reads it
Days = Literal[1, 7, 30]


class Warn(BaseModel):
    reason: Why


class Mute(BaseModel):
    days: Days
    reason: Why


class ReportedPost(BaseModel):
    """A post, a reply to one, or a message in the chat of the community."""
    post_id: Optional[UUID] = None
    comment_id: Optional[UUID] = None  # a reply to that post
    message_id: Optional[UUID] = None
    community_id: UUID
    title: Optional[str] = None  # of the post
    content: str
    created_at: datetime
    is_out_of_sight: bool  # until someone decides
    files: List[MessageFile] = []
    chat_id: Optional[UUID] = None  # where the files of a message open, for a moderator who is in the chat
    reports: int
    reported_at: datetime  # the first one
    reasons: List[str]
    notes: List[str]  # what the people who reported it wrote
    author_name: Optional[str] = None
    author_role: Optional[Role] = None  # empty: they are not in the community
    warnings: int  # that the author got here before
    can_warn: bool
    can_mute: bool


class ReportDecision(BaseModel):
    remove: bool
    person: Optional[Literal["warn", "mute"]] = None  # who wrote it
    days: Optional[Days] = None
    reason: Optional[Why] = None

    @model_validator(mode="after")
    def complete(self):
        if (self.remove or self.person) and not self.reason:
            raise ValueError("Say why: the person who wrote it reads it")
        if self.person == "mute" and not self.days:
            raise ValueError("Say for how long")
        return self


class PinRequest(BaseModel):
    pinned: bool
