"""Topics: the condition or theme pages, and the blocks linked to them."""
from typing import Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.blocks import BlockLabels, BlockTags, TrustLabel

TopicType = Literal["condition", "theme"]

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class BlockHit(BlockLabels):
    """One block of any kind, as shown on a card."""
    block_type: str
    id: UUID
    title: str
    summary: Optional[str] = None
    url: str
    meta: dict = Field(default_factory=dict)
    trust_label: Optional[TrustLabel] = None  # some Requests have none


class BlockSection(BaseModel):
    items: List[BlockHit]
    total: int


class TopicCard(BlockLabels):
    id: UUID
    slug: str
    name: str
    topic_type: TopicType
    plain_summary: str
    is_featured: bool


class TopicDetail(TopicCard):
    key_facts: List[str]
    following: bool = False


class TopicHub(BaseModel):
    topic: TopicDetail
    sections: Dict[str, BlockSection]


class TopicCreate(BlockTags):
    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(max_length=120, pattern=_SLUG)
    topic_type: TopicType
    plain_summary: str = Field(min_length=1, max_length=5000)
    key_facts: List[str] = Field(default_factory=list, max_length=20)
    is_featured: bool = False


class TopicUpdate(BlockTags):
    """Only the fields that are sent are changed. None of them can be emptied to null."""
    name: str = Field(None, min_length=2, max_length=150)
    slug: str = Field(None, max_length=120, pattern=_SLUG)
    topic_type: TopicType = None
    plain_summary: str = Field(None, min_length=1, max_length=5000)
    key_facts: List[str] = Field(None, max_length=20)
    is_featured: bool = None


class TopicLinks(BaseModel):
    block_type: str
    block_ids: List[UUID] = Field(max_length=500)
