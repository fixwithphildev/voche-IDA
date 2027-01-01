from datetime import date, datetime
from typing import List, Optional, Dict, Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, ConfigDict, HttpUrl, TypeAdapter, field_validator

from app.schemas.blocks import BlockLabels, BlockTags, TrustLabel
from app.schemas.topics import BlockHit, TopicCard


# ----------------------------------------------------------------------
# Request / Input Schemas
# ----------------------------------------------------------------------
class TrialSearchParams(BaseModel):
    """Query parameters for GET /trials"""
    keyword: Optional[str] = None
    disease_areas: Optional[List[str]] = Field(None, title="List of disease areas")
    phases: Optional[List[str]] = Field(None)
    statuses: Optional[List[str]] = Field(None)
    location: Optional[str] = None          # country or city
    sponsor: Optional[str] = None
    page: int = 1
    limit: int = 20
    sort_by: str = "relevance"


class TrialSite(BaseModel):
    id: UUID = Field(..., alias="site_id")
    site_name: str
    country: str
    city: str
    address: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    is_recruiting: bool

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class TrialSummary(BaseModel):
    """Lightweight trial info for search results"""
    id: UUID = Field(..., alias="trial_id")
    countries: List[str] = []
    title: str
    summary: Optional[str] = None  # the first part, of the plain-language one when there is one
    trust_label: Optional[TrustLabel] = None
    disease_area: Optional[str] = None  # the trial page matches related trials on it
    sponsor: Optional[str] = None
    start_date: Optional[date] = None
    estimated_completion: Optional[date] = None
    sync_source: str = "manual"
    phase: Optional[str]
    status: Optional[str]
    location: Optional[str]             
    enrollment: Optional[int] = Field(None, alias="enrollment_count")
    max_enrollment: Optional[int] = None
    is_saved: bool = False
    rank: Optional[float] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

class TrialDetail(BlockLabels):
    """Full trial details for GET /trials/{trial_id}"""
    id: UUID = Field(..., alias="trial_id")
    nct_id: Optional[str] = None
    title: str
    summary: Optional[str] = None
    disease_area: str
    phase: str
    status: str
    sponsor: str
    countries: List[str] = []
    eligibility_criteria: Optional[str] = None
    eligibility_rules: Dict[str, Any] = {}
    enrollment: int = Field(0, alias="enrollment_count")
    max_enrollment: Optional[int] = None
    start_date: Optional[date] = None
    completion_date: Optional[date] = Field(None, alias="estimated_completion")
    contact: Optional[str] = None
    metadata: Dict[str, Any] = {}
    sites: List[TrialSite] = []
    sync_source: str = "manual"  # manual, or the register it was imported from
    last_synced_at: Optional[datetime] = None
    on_voche: bool = True  # someone on VOCHE gets the requests of this trial

    # The layers of the trial page
    registry_source: str
    plain_summary: Optional[str] = None
    visits_and_time: Optional[str] = None
    costs_and_compensation: Optional[str] = None
    lay_results_summary: Optional[str] = None
    sponsor_completion_record: Optional[Dict[str, Any]] = None
    external_contact_url: Optional[str] = None  # only what somebody set
    contact_url: str                             # where the button leads
    topics: List[TopicCard] = []

    # Computed / Derived
    location: Optional[str] = None
    is_saved: bool = False  # If user is authenticated

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class TrialArea(BaseModel):
    name: str
    trials: int


class TrialOverview(BaseModel):
    """GET /trials/overview"""
    trials: int
    countries: int
    areas: List[TrialArea]  # most trials first


_LINK = TypeAdapter(HttpUrl)


class TrialLayersUpdate(BlockTags):
    """Body for PATCH /trials/{trial_id}/layers. Only the fields that are sent are changed;
    an empty text or null clears a layer."""
    plain_summary: Optional[str] = Field(None, max_length=10000)
    visits_and_time: Optional[str] = Field(None, max_length=10000)
    costs_and_compensation: Optional[str] = Field(None, max_length=10000)
    external_contact_url: Optional[str] = Field(None, max_length=2000)
    lay_results_summary: Optional[str] = Field(None, max_length=10000)
    sponsor_completion_record: Optional[Dict[str, Any]] = None

    @field_validator("plain_summary", "visits_and_time", "costs_and_compensation",
                     "external_contact_url", "lay_results_summary")
    @classmethod
    def blank_is_empty(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None

    @field_validator("external_contact_url")
    @classmethod
    def web_link_only(cls, value: Optional[str]) -> Optional[str]:
        # Shown to patients as a link, so never javascript: and the like
        return str(_LINK.validate_python(value)) if value else None


class RelatedBlocks(BaseModel):
    """What shares a topic with a trial: a few of each, and how many there are in all."""
    events: List[BlockHit]
    resources: List[BlockHit]
    events_total: int
    resources_total: int


class SavedTrialItem(BaseModel):
    """Trial in user's saved list, with timestamp"""
    id: UUID = Field(..., alias="trial_id")
    title: str
    phase: Optional[str]
    status: Optional[str]
    location: Optional[str]
    enrollment: Optional[int] = Field(None, alias="enrollment_count")
    saved_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class TrialSaveRequest(BaseModel):
    """Body for POST /trials/{trial_id}/save"""
    notes: Optional[str] = None


class ExpressInterestRequest(BaseModel):
    """Body for POST /trials/{trial_id}/interest"""
    message: Optional[str] = Field(None, description="Optional message to the trial coordinator")


class CreateAlertRequest(BaseModel):
    """Body for POST /alerts/trials"""
    disease_area: Optional[str] = None
    location: Optional[str] = None
    phase: Optional[Literal['Phase 1', 'Phase 2', 'Phase 3', 'Phase 4', 'Post-Market']] = None
    filter_criteria: Dict[str, Any] = Field(default_factory=dict)
    alert_frequency: Literal['instant', 'daily', 'weekly'] = "weekly"
    trial_id: Optional[UUID] = None        # if tracking a specific trial


class UpdateAlertRequest(BaseModel):
    """Body for PATCH /alerts/trials/{id}"""
    disease_area: Optional[str] = None
    location: Optional[str] = None
    phase: Optional[Literal['Phase 1', 'Phase 2', 'Phase 3', 'Phase 4', 'Post-Market']] = None
    filter_criteria: Optional[Dict[str, Any]] = None
    alert_frequency: Optional[Literal['instant', 'daily', 'weekly']] = None
    is_active: Optional[bool] = None


class PaginatedResponse(BaseModel):
    """Standard paginated response wrapper"""
    items: List[TrialSummary]
    total: int
    page: int
    limit: int
    pages: int


class AlertResponse(BaseModel):
    """Trial alert subscription"""
    alert_id: UUID
    disease_area: Optional[str]
    location: Optional[str]
    phase: Optional[str]
    filter_criteria: Dict[str, Any]
    alert_frequency: str
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime]


class InterestResponse(BaseModel):
    """Response after expressing interest"""
    lead_id: Optional[UUID] = None
    trial_id: UUID
    user_id: UUID
    created_at: datetime


class TrialSaveResponse(BaseModel):
    message: str
    trial_id: UUID


# ----------------------------------------------------------------------
# Phase 2: lifecycle, eligibility screening, referrals
# ----------------------------------------------------------------------
TrialStatus = Literal['Draft', 'Not yet recruiting', 'Recruiting', 'Active', 'Completed', 'Suspended', 'Terminated']


class TrialStatusUpdate(BaseModel):
    status: TrialStatus


class TrialStatusResponse(BaseModel):
    trial_id: UUID
    previous_status: str
    status: str


class TrialManagerUpdate(BaseModel):
    hcp_email: Optional[EmailStr] = None   # None removes the manager


class ManagedTrial(BaseModel):
    trial_id: UUID
    title: str
    status: str
    phase: Optional[str] = None
    disease_area: Optional[str] = None
    enrollment: Optional[int] = None
    max_enrollment: Optional[int] = None
    referrals: int
    enrolled: int
    next_statuses: List[str]


class ScreeningRequest(BaseModel):
    """Patient answers for the eligibility pre-screener. Every field is optional; nothing is stored."""
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[Literal['male', 'female', 'other']] = None
    conditions: List[str] = Field(default_factory=list, max_length=20)
    inclusion_answers: Dict[str, bool] = {}
    exclusion_answers: Dict[str, bool] = {}


class ScreeningCheck(BaseModel):
    criterion: str
    status: Literal['met', 'not_met', 'unknown']
    detail: str


class ScreeningResponse(BaseModel):
    trial_id: UUID
    result: Literal['eligible', 'possibly_eligible', 'not_eligible']
    score: int
    breakdown: List[ScreeningCheck]
    disclaimer: str = "This is a pre-screen only. The trial team decides final eligibility."


class ReferralCreate(BaseModel):
    patient_email: EmailStr
    clinical_notes: Optional[str] = Field(None, max_length=2000)


class ReferralRespond(BaseModel):
    action: Literal['accept', 'decline']


class ReferralResponse(BaseModel):
    id: UUID
    trial_id: UUID
    trial_title: str
    trial_status: str
    hcp_user_id: Optional[UUID] = None    # None = the patient enrolled themselves
    hcp_name: Optional[str] = None
    patient_user_id: Optional[UUID] = None
    patient_name: Optional[str] = None
    patient_email: Optional[str] = None
    clinical_notes: Optional[str] = None
    status: Literal['sent', 'viewed', 'consent_pending', 'enrolled', 'declined', 'ineligible']
    created_at: datetime
    updated_at: datetime


class ConsentForm(BaseModel):
    trial_title: str
    version: str
    text: str
    signed_name: Optional[str] = None
    signed_at: Optional[datetime] = None


class ConsentSign(BaseModel):
    version: str
    signed_name: str = Field(..., min_length=2, max_length=200)
    agreed: Literal[True]
