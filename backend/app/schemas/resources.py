from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.community_spaces import InCommunity


class ResourceType(str, Enum):
    video = "video"
    document = "document"
    toolkit = "toolkit"
    course = "course"


class ResourceSortOption(str, Enum):
    newest = "newest"
    most_popular = "most_popular"
    highest_rated = "highest_rated"


class ResourceSummaryResponse(InCommunity):
    resource_id: UUID
    title: str
    type: str
    category: str
    description: str
    url: Optional[str] = None
    language: str = "en"
    duration: Optional[str] = None
    author: Optional[str] = None
    tags: List[str] = []
    published_date: Optional[datetime] = None
    downloads: int = 0
    rating: float = 0.0
    featured: bool = False
    requires_auth: bool = False
    disease_area: Optional[str] = None
    version_note: Optional[str] = None
    version_at: Optional[datetime] = None  # when its file or link was last replaced
    event_id: Optional[UUID] = None  # it is the recording or the slides (event_part) of this event
    event_part: Optional[str] = None
    approval_status: str = "approved"
    has_file: bool = False
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ResourceListResponse(BaseModel):
    data: List[ResourceSummaryResponse]
    meta: Dict[str, Any]


class ResourceRatingResponse(BaseModel):
    rating_id: UUID
    user_id: UUID
    resource_id: UUID
    rating: int
    review: Optional[str] = None
    created_at: Optional[datetime] = None
    user_display_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ResourceDetailsResponse(ResourceSummaryResponse):
    can_rate: bool = True  # not for people who can only read its community
    can_share: bool = False  # this person may share it with other communities, or stop that
    is_mine: bool = False  # this person sent it in
    can_change: bool = False
    changes_at_once: bool = False  # their change needs no approval
    can_take_out: bool = False
    can_put_back: bool = False
    withdrawn: bool = False  # whoever shared it took it out themselves
    rejection_reason: Optional[str] = None  # also why it was taken out. Nobody else sees one that isn't published
    ratings_count: int = 0
    reviews: List[ResourceRatingResponse] = []
    related_resources: List[ResourceSummaryResponse] = []


class CreateRatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    review: Optional[str] = None


class ProgressUpdateRequest(BaseModel):
    progress: int = Field(..., ge=0, le=100)
    last_position: Optional[str] = None


class ProgressResponse(BaseModel):
    success: bool
    resource_id: UUID
    progress: int
    last_position: Optional[str] = None


# ----------------------------------------------------------------------
# Submissions and approval
# ----------------------------------------------------------------------
class SubmissionAccessResponse(BaseModel):
    can_submit: bool
    reason: Optional[str] = None  # why not, in words the user can act on


class ResourceSubmissionResponse(ResourceSummaryResponse):
    submitted_by: Optional[UUID] = None
    rejection_reason: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    withdrawn: bool = False


class TakeOutRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=1000, description="Required from a moderator; sent to whoever shared it")

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None


class ResourceSubmissionListResponse(BaseModel):
    data: List[ResourceSubmissionResponse]
    meta: Dict[str, Any]


class PendingResourceResponse(ResourceSubmissionResponse):
    submitter_name: Optional[str] = None
    submitter_email: Optional[str] = None
    submitter_type: Optional[str] = None


class PendingResourceListResponse(BaseModel):
    data: List[PendingResourceResponse]
    meta: Dict[str, Any]


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: Optional[str] = Field(None, max_length=1000, description="Required to reject; sent to the submitter")

    @model_validator(mode="after")
    def reason_for_rejection(self):
        self.reason = (self.reason or "").strip() or None
        if self.decision == "reject" and not self.reason:
            raise ValueError("A reason is required to reject a submission")
        return self


class ApprovalDecisionResponse(BaseModel):
    success: bool = True
    id: UUID
    approval_status: str
    reviewed_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
