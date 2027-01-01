"""Topics: the condition or theme pages, and the blocks linked to them."""
from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.blocks import BlockTags, TrustLabel

TopicType = Literal["condition", "theme"]

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class BlockHit(BlockTags):
    """One block of any kind, as shown on a card."""
    block_type: str
    id: UUID
    title: str
    summary: Optional[str] = None
    url: str
    meta: dict = Field(default_factory=dict)
    trust_label: Optional[TrustLabel] = None  # only where something backs it


class BlockSection(BaseModel):
    items: List[BlockHit]
    total: int


class TopicCard(BlockTags):
    id: UUID
    slug: str
    name: str
    topic_type: TopicType
    plain_summary: str
    is_featured: bool


class TopicDetail(TopicCard):
    key_facts: List[str]
    following: bool = False
    is_published: bool  # False: a draft or hidden, only for admins
    updated_at: datetime


class TopicRow(TopicDetail):
    """A topic as the admin portal lists it."""
    followers: int
    links: Dict[str, int]  # how many trials, guides, events and resources belong to it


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
    is_published: bool = True


class TopicUpdate(BlockTags):
    """Only the fields that are sent are changed. None of them can be emptied to null."""
    name: str = Field(None, min_length=2, max_length=150)
    slug: str = Field(None, max_length=120, pattern=_SLUG)
    topic_type: TopicType = None
    plain_summary: str = Field(None, min_length=1, max_length=5000)
    key_facts: List[str] = Field(None, max_length=20)
    is_featured: bool = None
    is_published: bool = None
    version: Optional[datetime] = None  # updated_at of the text that was changed: refused if someone else was faster


class TopicLinks(BaseModel):
    block_type: str
    block_ids: List[UUID] = Field(max_length=500)


class LinkChoice(BaseModel):
    """Something that belongs to a topic, or that could."""
    id: UUID
    title: str
    note: Optional[str] = None
    is_public: bool


class LinkChoices(BaseModel):
    items: List[LinkChoice]
    total: int
