"""The people directory (directory_service)."""
from datetime import datetime
from typing import Annotated, List, Literal, Optional
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.core.places import COUNTRIES, LANGUAGES

DirectoryStatus = Literal["pending", "listed", "refused"]
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def a_web_address(value: Optional[str], example: str) -> Optional[str]:
    """Refuses what isn't a normal https address: others click on it."""
    if value is None:
        return None
    try:
        parts = urlsplit(value)
        fine = parts.scheme == "https" and "." in (parts.hostname or "") and not parts.username and not parts.password
    except ValueError:
        fine = False
    if not fine or any(c.isspace() or c in '<>"\\' for c in value):
        raise ValueError(f"Start the link with https://, for example {example}")
    return value


class DirectoryProfileIn(BaseModel):
    """What someone wants others to read. Everything can stay empty: their name and kind of member always show."""
    role_title: Optional[str] = Field(None, max_length=120)
    country: Optional[str] = Field(None, description="ISO code, as KE")
    about: Optional[str] = Field(None, max_length=600)
    languages: List[str] = Field(default_factory=list, max_length=10, description="ISO codes, as sw")
    topics: List[Topic] = Field(default_factory=list, max_length=10)
    link: Optional[str] = Field(None, max_length=300)

    @field_validator("role_title", "country", "about", "link", mode="before")
    @classmethod
    def empty_is_none(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("country")
    @classmethod
    def known_country(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in COUNTRIES:
            raise ValueError("Choose a country from the list")
        return value

    @field_validator("languages")
    @classmethod
    def known_languages(cls, value: List[str]) -> List[str]:
        if not LANGUAGES.issuperset(value):
            raise ValueError("Choose the languages from the list")
        return list(dict.fromkeys(value))

    @field_validator("topics")
    @classmethod
    def each_topic_once(cls, value: List[str]) -> List[str]:
        return list({topic.lower(): topic for topic in reversed(value)}.values())[::-1]

    @field_validator("link")
    @classmethod
    def web_address(cls, value: Optional[str]) -> Optional[str]:
        return a_web_address(value, "https://www.linkedin.com/in/your-name")


class DirectoryOrganisation(BaseModel):
    id: UUID
    name: str


class DirectoryText(BaseModel):
    role_title: Optional[str] = None
    country: Optional[str] = None
    about: Optional[str] = None
    languages: List[str] = []
    topics: List[str] = []
    link: Optional[str] = None


class DirectoryPerson(DirectoryText):
    """Never their email address, condition or licence number."""
    user_id: UUID
    display_name: str
    avatar: Optional[str] = None
    user_type: Optional[str] = None
    trust_label: Optional[str] = None
    organisations: List[DirectoryOrganisation] = []
    is_me: bool = False


class DirectoryMeta(BaseModel):
    total: int
    page: int
    limit: int
    pages: int


class DirectoryPage(BaseModel):
    data: List[DirectoryPerson]
    meta: DirectoryMeta


class DirectoryCommunity(BaseModel):
    slug: str
    name: str
    parent_name: Optional[str] = None


class DirectoryFilters(BaseModel):
    """Only choices that lead to someone this person can see."""
    user_types: List[str]
    countries: List[str]
    organisations: List[DirectoryOrganisation]
    communities: List[DirectoryCommunity]


class MyDirectoryProfile(DirectoryText):
    status: Optional[DirectoryStatus] = None  # None: not in the directory
    reason: Optional[str] = None  # why it was refused or taken out
    submitted_at: Optional[datetime] = None
    organisations: List[DirectoryOrganisation] = []  # as others see them


class WaitingProfile(DirectoryPerson):
    email: str
    submitted_at: datetime


class WaitingProfiles(BaseModel):
    data: List[WaitingProfile]
    total: int


class DirectoryDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: Optional[str] = Field(None, max_length=500)
    submitted_at: datetime = Field(..., description="The version that was read")


class TakeOut(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
