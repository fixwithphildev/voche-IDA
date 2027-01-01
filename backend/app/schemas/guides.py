"""Guides: plain-language reading, named reviewers, and the cards that list them."""
from datetime import datetime
from typing import Annotated, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.blocks import Audience, BlockLabels, BlockTags, TrustLabel
from app.schemas.topics import TopicCard

GuideStatus = Literal["draft", "published", "archived"]

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
_Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
_Slug = Annotated[str, StringConstraints(min_length=3, max_length=150, pattern=_SLUG)]
_Body = Annotated[str, StringConstraints(min_length=1, max_length=100_000)]


class GuideCard(BlockLabels):
    trust_label: Optional[TrustLabel] = None  # only where a reviewer is named
    id: UUID
    slug: str
    title: str
    reading_time_mins: Optional[int] = None
    last_reviewed_at: Optional[datetime] = None
    is_universal_trial_guide: bool


class Reviewer(BaseModel):
    id: UUID
    name: str
    role_title: str


class GuideDetail(GuideCard):
    body_markdown: str
    reviewers: List[Reviewer]
    patient_coauthored: bool
    topics: List[TopicCard]
    status: GuideStatus
    updated_at: datetime


class GuideRow(GuideCard):
    """A guide as the admin portal lists it."""
    status: GuideStatus
    updated_at: datetime
    topic_names: List[str]
    reviewer_names: List[str]


class GuideCreate(BlockTags):
    title: _Title
    slug: _Slug
    body_markdown: _Body
    audience: Audience = Audience.patient
    reading_time_mins: Optional[int] = Field(None, ge=1, le=600, description="Worked out from the text when not given")
    is_universal_trial_guide: bool = False
    patient_coauthored: bool = False
    status: GuideStatus = "published"
    reviewer_ids: List[UUID] = Field(default_factory=list, max_length=20)


class GuideUpdate(BlockTags):
    """Only the fields that are sent are changed. None of them can be emptied to null."""
    title: _Title = None
    slug: _Slug = None
    body_markdown: _Body = None
    reading_time_mins: int = Field(None, ge=1, le=600)
    is_universal_trial_guide: bool = None
    patient_coauthored: bool = None
    status: GuideStatus = None
    reviewer_ids: List[UUID] = Field(None, max_length=20)
    mark_reviewed: bool = False  # true records that the guide was reviewed again now
    version: Optional[datetime] = None  # updated_at of the text that was changed: refused if someone else was faster


class TrialGuides(BaseModel):
    """The guides pinned to a trial, first one first."""
    guide_ids: List[UUID] = Field(max_length=50)
