"""The staff area: the bodies, and who may do what in them."""
from datetime import datetime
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
    staff_count: int  # people with access now, without superadmins and HR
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
        if value and not value.lower().startswith(("https://", "http://")):
            raise ValueError("The website must start with https://")
        return value
