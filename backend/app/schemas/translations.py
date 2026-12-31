"""Machine translation of a block's text fields."""
from enum import Enum
from typing import Dict, List, Union
from uuid import UUID

from pydantic import BaseModel

from app.schemas.blocks import Language


class TranslatableTable(str, Enum):
    TOPICS = "topics"
    CLINICAL_TRIALS = "clinical_trials"
    GUIDES = "guides"
    EXPERIENCE_REVIEWS = "experience_reviews"


class TranslatedField(BaseModel):
    text: str
    translated: bool  # False: this is the original text
    source_lang: str


class TranslatedList(BaseModel):
    """A field that is a list, such as a topic's key facts. All translated, or all original."""
    text: List[str]
    translated: bool
    source_lang: str


class Translation(BaseModel):
    source_table: TranslatableTable
    source_id: UUID
    lang: Language
    fields: Dict[str, Union[TranslatedField, TranslatedList]]
