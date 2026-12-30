"""Search results: the blocks that match, grouped by kind."""
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel

from app.schemas.blocks import BlockLabels, TrustLabel
from app.schemas.topics import TopicCard


class SearchHit(BlockLabels):
    block_type: str
    id: UUID
    title: str
    summary: Optional[str] = None
    url: str
    trust_label: Optional[TrustLabel] = None  # only where something backs it


class SearchGroup(BaseModel):
    block_type: str
    label: str
    items: List[SearchHit]
    total: int
    see_all_url: Optional[str] = None


class SearchResults(BaseModel):
    query: str
    groups: List[SearchGroup]
    suggestions: List[TopicCard]
