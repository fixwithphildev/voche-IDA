"""Experience reviews: how a trial was run, in the words of someone who took part."""
from datetime import date, datetime, timedelta, timezone
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.blocks import Language, TrustLabel


class ReviewCreate(BaseModel):
    communication_rating: Optional[int] = Field(None, ge=1, le=5)
    burden_rating: Optional[int] = Field(None, ge=1, le=5)
    travel_rating: Optional[int] = Field(None, ge=1, le=5)
    support_rating: Optional[int] = Field(None, ge=1, le=5)
    overall_rating: int = Field(ge=1, le=5)
    review_text: Optional[str] = Field(None, max_length=2000)
    participation_date: date
    is_anonymous_public: bool = False
    consent: Literal[True]
    # The member confirms the review is about how the trial was run, not whether the treatment worked
    about_trial_conduct: Literal[True]
    language: Language = Language.en

    @field_validator("review_text")
    @classmethod
    def blank_is_none(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None

    @field_validator("participation_date")
    @classmethod
    def not_in_the_future(cls, value: date) -> date:
        # Today where it is latest (UTC+14), so nobody's own "today" is refused
        if value > (datetime.now(timezone.utc) + timedelta(hours=14)).date():
            raise ValueError("The participation date can't be in the future")
        return value


class ReviewOut(BaseModel):
    id: UUID
    author_name: str
    communication_rating: Optional[int] = None
    burden_rating: Optional[int] = None
    travel_rating: Optional[int] = None
    support_rating: Optional[int] = None
    overall_rating: int
    review_text: Optional[str] = None
    participation_date: Optional[date] = None
    enrolled_via_voche: bool
    trust_label: TrustLabel
    side_effect_flagged: bool
    created_at: datetime
    is_mine: bool = False  # true for the signed-in reader's own review


class ReviewAverages(BaseModel):
    """One decimal; null when no review rated it."""
    communication: Optional[float] = None
    burden: Optional[float] = None
    travel: Optional[float] = None
    support: Optional[float] = None
    overall: Optional[float] = None


class ReviewList(BaseModel):
    reviews: List[ReviewOut]
    count: int
    averages: ReviewAverages
