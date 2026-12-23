"""The staff area: the bodies, who may do what in them, the staff directory and the departments."""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

StaffRole = Literal["superadmin", "hr", "admin", "editor", "viewer"]
ALL_BODIES_ROLES = ("superadmin", "hr")


class StaffBody(BaseModel):
    org_id: UUID
    name: str
    short_name: Optional[str] = None
    country: str
    description: Optional[str] = None
    website: Optional[str] = None
    contact_email: str
    staff_count: int  # people with access now; superadmins and HR only if they are in one of its departments
    my_role: Optional[StaffRole] = None  # none for superadmins and HR who have no role in this body
    can_edit: bool


class StaffMe(BaseModel):
    email: str
    full_name: Optional[str] = None
    staff_login: bool  # signed in as staff; otherwise a VOCHE admin with their own account
    superadmin: bool
    hr: bool
    can_manage_people: bool
    can_make_codes: bool
    can_manage_departments: bool
    sees_all_bodies: bool
    bodies: List[StaffBody]


class StaffPerson(BaseModel):
    """Email, access and last visit are only there for superadmins, HR and the body's admins."""
    id: UUID
    full_name: str
    role: StaffRole
    org_id: Optional[UUID] = None  # none: all bodies
    body_name: Optional[str] = None
    is_active: bool = True
    email: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    # no_code, code_waiting, code_expired, ready (has a password) or blocked (too many wrong tries)
    login_state: Optional[str] = None
    can_make_code: bool = False
    is_me: bool = False


class StaffPersonWithCode(StaffPerson):
    """The one-time code is only in this answer. None if they already have a password."""
    code: Optional[str] = None
    code_expires_at: Optional[datetime] = None


def _clean_name(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = " ".join(value.split())
    if not value:
        raise ValueError("Give the person's name.")
    return value


class _Address(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _lowercase(cls, value: str) -> str:
        return value.strip().lower()


class StaffSignIn(_Address):
    password: str = Field(min_length=1, max_length=100)


class StaffCode(_Address):
    code: str = Field(min_length=1, max_length=20)

    @field_validator("code")
    @classmethod
    def _digits(cls, value: str) -> str:
        return "".join(value.split())  # "123 456" as people write it


class StaffChoosePassword(StaffCode):
    password: str = Field(max_length=100)  # the rules: staff_login_service.check_password_rules


class StaffSession(BaseModel):
    access_token: str
    expires_in: int  # seconds


class StaffPersonCreate(_Address):
    full_name: str = Field(max_length=255)
    role: StaffRole
    org_id: Optional[UUID] = None

    _name = field_validator("full_name")(_clean_name)

    @model_validator(mode="after")
    def _role_matches_body(self):
        if self.role in ALL_BODIES_ROLES and self.org_id:
            raise ValueError("Superadmins and HR work across all bodies, so don't choose a body.")
        if self.role not in ALL_BODIES_ROLES and not self.org_id:
            raise ValueError("Choose the body this person works for.")
        return self


class StaffPersonUpdate(BaseModel):
    full_name: Optional[str] = Field(None, max_length=255)
    role: Optional[StaffRole] = None
    is_active: Optional[bool] = None

    _name = field_validator("full_name")(_clean_name)


class StaffBodyUpdate(BaseModel):
    description: Optional[str] = Field(None, max_length=2000)
    website: Optional[str] = Field(None, max_length=255)
    contact_email: Optional[EmailStr] = None
    country: Optional[str] = Field(None, min_length=2, max_length=100)

    @field_validator("description", "website", "country")
    @classmethod
    def _trim(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value is not None else None

    @field_validator("website")
    @classmethod
    def _web_address(cls, value: Optional[str]) -> Optional[str]:
        return _check_link(value, "The website")


def _check_link(value: Optional[str], what: str) -> Optional[str]:
    if value and not value.lower().startswith(("https://", "http://")):
        raise ValueError(f"{what} must start with https://")
    return value


# ----------------------------------------------------------------------
# Directory
# ----------------------------------------------------------------------
ContractType = Literal["staff", "contributor", "intern", "volunteer", "consultant"]
MAX_SKILLS = 5


class StaffContract(BaseModel):
    contract_type: Optional[ContractType] = None
    weekly_hours: Optional[float] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class StaffEntry(BaseModel):
    """Someone in the staff directory. One entry for each body they work for."""
    id: UUID
    full_name: str
    all_bodies: bool = False  # a superadmin or HR
    org_id: Optional[UUID] = None  # none: works for all bodies and is not in a department
    body_name: Optional[str] = None
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    lead_id: Optional[UUID] = None  # who they report to, or else their department's lead
    lead_name: Optional[str] = None
    reports_to: Optional[UUID] = None
    hr_id: Optional[UUID] = None
    hr_name: Optional[str] = None
    pronouns: Optional[str] = None
    location: Optional[str] = None
    working_days: Optional[str] = None
    responsibilities: Optional[str] = None
    skills: List[str] = []
    profile_link: Optional[str] = None
    email: Optional[str] = None  # for the person, their lead, HR, superadmins and the body's admins
    contract: Optional[StaffContract] = None  # for the person, their lead and HR; none for anyone else
    is_me: bool = False
    can_edit_about: bool = False
    can_edit_place: bool = False
    can_edit_contract: bool = False


class StaffEntryUpdate(BaseModel):
    """Only the fields that are sent change; an empty one is cleared."""
    job_title: Optional[str] = Field(None, max_length=120)
    department_id: Optional[UUID] = None
    reports_to: Optional[UUID] = None
    pronouns: Optional[str] = Field(None, max_length=40)
    location: Optional[str] = Field(None, max_length=120)
    working_days: Optional[str] = Field(None, max_length=120)
    responsibilities: Optional[str] = Field(None, max_length=1000)
    skills: List[str] = Field(default_factory=list, max_length=20)
    profile_link: Optional[str] = Field(None, max_length=255)
    contract_type: Optional[ContractType] = None
    weekly_hours: Optional[Decimal] = Field(None, gt=0, le=80, max_digits=4, decimal_places=1)
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @field_validator("job_title", "pronouns", "location", "working_days", "responsibilities", "profile_link")
    @classmethod
    def _trim(cls, value: Optional[str]) -> Optional[str]:
        return (value or "").strip() or None

    @field_validator("profile_link")
    @classmethod
    def _web_address(cls, value: Optional[str]) -> Optional[str]:
        return _check_link(value, "The link")

    @field_validator("skills")
    @classmethod
    def _each_skill_once(cls, value: List[str]) -> List[str]:
        skills = {" ".join(skill.split()).lower(): " ".join(skill.split()) for skill in reversed(value) if skill.strip()}
        if len(skills) > MAX_SKILLS:
            raise ValueError(f"Choose up to {MAX_SKILLS} skills.")
        if any(len(skill) > 50 for skill in skills):
            raise ValueError("Keep each skill under 50 characters.")
        return list(reversed(skills.values()))


# ----------------------------------------------------------------------
# Departments
# ----------------------------------------------------------------------
class StaffDepartment(BaseModel):
    id: UUID
    name: str
    org_id: UUID
    body_name: str
    lead_id: Optional[UUID] = None
    lead_name: Optional[str] = None
    hr_id: Optional[UUID] = None
    hr_name: Optional[str] = None
    people_count: int


def _clean_department(value: Optional[str]) -> Optional[str]:
    if value is not None and not (value := " ".join(value.split())):
        raise ValueError("Give the department a name.")
    return value


class StaffDepartmentCreate(BaseModel):
    org_id: UUID
    name: str = Field(max_length=100)
    lead_id: Optional[UUID] = None
    hr_id: Optional[UUID] = None

    _name = field_validator("name")(_clean_department)


class StaffDepartmentUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    lead_id: Optional[UUID] = None
    hr_id: Optional[UUID] = None

    _name = field_validator("name")(_clean_department)
