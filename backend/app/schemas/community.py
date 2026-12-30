from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, ConfigDict

from app.schemas.messaging import MessageFile


# ----------------------------------------------------------------------
# Enums
# ----------------------------------------------------------------------
class PostType(str, Enum):
    question = "question"
    story = "story"
    discussion = "discussion"
    announcement = "announcement"


class ModerationStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    flagged = "flagged"
    removed = "removed"


class CommunityType(str, Enum):
    disease_specific = "disease_specific"
    general = "general"
    hcp_only = "hcp_only"


class ReportReason(str, Enum):
    misinformation = "misinformation"
    harassment = "harassment"
    spam = "spam"
    medical_advice = "medical_advice"
    side_effect = "side_effect"          # of a medicine, vaccine or device
    self_harm = "self_harm"
    inappropriate_content = "inappropriate_content"
    other = "other"


class CommunitySortOption(str, Enum):
    most_members = "most_members"
    most_posts = "most_posts"
    newest = "newest"
    name_asc = "name_asc"


class PostSortOption(str, Enum):
    recent = "recent"
    popular = "popular"
    replies = "replies"


class Reaction(str, Enum):
    like = "like"
    helpful = "helpful"
    support = "support"
    thanks = "thanks"


# ----------------------------------------------------------------------
# Response Schemas
# ----------------------------------------------------------------------
class CommunityResponse(BaseModel):
    community_id: UUID
    name: str
    description: Optional[str] = None
    type: str
    icon: Optional[str] = None
    moderation_level: Optional[str] = None
    member_count: int = 0
    post_count: int = 0
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class CommunityListResponse(BaseModel):
    data: List[CommunityResponse]
    meta: Dict[str, Any]


class PostAuthor(BaseModel):
    display_name: str
    avatar: Optional[str] = None


class Reactions(BaseModel):
    likes_count: int = 0                 # all kinds together
    reactions: Dict[Reaction, int] = {}  # how many of each kind
    my_reaction: Optional[Reaction] = None


class PostSummaryResponse(Reactions):
    post_id: UUID
    community_id: UUID
    user_id: Optional[UUID] = None
    title: str
    content: Optional[str] = None
    post_type: Optional[str] = None
    tags: List[str] = []
    moderation_status: str = "approved"
    author_display_name: Optional[str] = None
    author_name: Optional[str] = None
    author_avatar: Optional[str] = None
    author_is_verified_hcp: bool = False
    community_name: Optional[str] = None
    community_slug: Optional[str] = None  # when the community has a space of its own
    is_pinned: bool = False
    created_at: Optional[datetime] = None
    replies_count: int = 0
    files_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class PostListResponse(BaseModel):
    data: List[PostSummaryResponse]
    meta: Dict[str, Any]


class CommentResponse(Reactions):
    comment_id: UUID
    post_id: UUID
    user_id: Optional[UUID] = None
    parent_comment_id: Optional[UUID] = None
    content: str
    author_display_name: Optional[str] = None
    author_name: Optional[str] = None
    author_avatar: Optional[str] = None
    author_is_verified_hcp: bool = False
    mentions: List[str] = []  # the names after an @ in the text
    files: List[MessageFile] = []
    moderation_status: str = "approved"
    is_deleted: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    edited_at: Optional[datetime] = None  # when its author last changed it

    model_config = ConfigDict(from_attributes=True)


class PostDetailsResponse(Reactions):
    post_id: UUID
    user_id: Optional[UUID] = None
    community_id: UUID
    title: str
    content: str
    post_type: str = "discussion"
    moderation_status: str = "approved"
    views_count: int = 0
    replies_count: int = 0
    is_pinned: bool = False
    is_locked: bool = False
    is_deleted: bool = False
    tags: List[str] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    edited_at: Optional[datetime] = None  # when its author last changed it
    author_display_name: Optional[str] = None
    author_name: Optional[str] = None
    author_avatar: Optional[str] = None
    author_is_verified_hcp: bool = False
    community_name: Optional[str] = None
    community_slug: Optional[str] = None
    mentions: List[str] = []  # the names after an @ in the text
    files: List[MessageFile] = []

    model_config = ConfigDict(from_attributes=True)


class PostDetailsWithReplies(BaseModel):
    post: PostDetailsResponse
    replies: List[CommentResponse]
    replies_hidden: bool = False  # the post is shared from a community this person can't read
    can_share: bool = False  # this person may share it, or stop that
    following: Optional[bool] = None  # None: this person can't follow it


# ----------------------------------------------------------------------
# Request Schemas
# ----------------------------------------------------------------------
# Who is mentioned with @ in the text. Someone counts only if "@" and their name is in it
Mentions = Annotated[List[UUID], Field(default_factory=list, max_length=10)]


class PersonToMention(BaseModel):
    user_id: UUID
    display_name: str
    avatar: Optional[str] = None
    is_verified_hcp: bool = False


class CreatePostRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=500)
    content: str = Field(..., min_length=10)
    post_type: Optional[PostType] = PostType.discussion
    tags: Optional[List[str]] = Field(default_factory=list)
    mentions: Mentions


class EditPostRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=5, max_length=500)
    content: Optional[str] = Field(None, min_length=10)
    mentions: Mentions  # only the new ones


class CreateCommentRequest(BaseModel):
    content: str = Field(..., min_length=1)
    parent_comment_id: Optional[UUID] = None
    mentions: Mentions


class ReactionRequest(BaseModel):
    reaction: Reaction = Reaction.like


class FollowRequest(BaseModel):
    following: bool


class EditCommentRequest(BaseModel):
    content: str = Field(..., min_length=1)
    mentions: Mentions  # only the new ones


class ReportResponse(BaseModel):
    report_id: UUID
    reporter_id: UUID
    target_type: str
    target_id: UUID
    reason: str
    status: str
    priority: str = "normal"
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
