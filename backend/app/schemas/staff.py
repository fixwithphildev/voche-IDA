"""The staff area: the bodies, who may do what in them, the staff directory, the departments, the agreements, the tasks, the checklists
for joining and leaving, the news, the calendar, the fundraising list, the board room, the polls, what people learn, the lists from before
VOCHE, the emails, and the dashboard."""
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Dict, List, Literal, Optional, Union
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, EmailStr, Field, StrictInt, StrictStr, field_validator, model_validator

StaffRole = Literal["superadmin", "hr", "management", "admin", "lead", "editor", "viewer"]
ALL_BODIES_ROLES = ("superadmin", "hr", "management")
BoardPlace = Literal["no", "reads", "keeps"]  # keeps: adds and changes the papers of the board room
CheckinEvery = Literal["two_weeks", "month"]  # month: from the 1st
TaskKind = Literal["deliverable", "assigned", "own", "meeting", "project"]


class StaffBody(BaseModel):
    org_id: UUID
    name: str
    short_name: Optional[str] = None
    country: str
    description: Optional[str] = None
    website: Optional[str] = None
    contact_email: str
    staff_count: int  # people with access now; those with a role for all bodies only if they are in one of its departments
    my_role: Optional[StaffRole] = None  # none for those with a role for all bodies
    can_edit: bool
    checkin_every: CheckinEvery


class StaffMe(BaseModel):
    email: str
    full_name: Optional[str] = None
    staff_login: bool  # signed in as staff; otherwise a VOCHE admin with their own account
    superadmin: bool
    hr: bool
    management: bool
    can_manage_people: bool
    can_make_codes: bool
    can_manage_departments: bool
    can_set_checkins: bool
    sees_all_bodies: bool
    sees_records: bool  # everyone's contract, agreements and tasks, and the dashboard
    agreements_waiting: int  # for me to sign, or to change
    tasks_waiting: int  # late, for me to confirm, or a check-in
    sees_onboarding: bool  # there is a checklist I may see, or I may change the steps
    onboarding_open: bool  # my own checklist isn't finished
    onboarding_waiting: int  # steps for me to tick
    sees_leaving: bool  # someone leaves whom I may see
    leaving_myself: bool
    leaving_waiting: int  # steps for me
    news_unread: int
    funding_waiting: int  # calls I look after whose deadline has passed, and nobody has said how it went
    projects_waiting: int  # projects I lead whose deadline has passed, or without news for a month
    board: BoardPlace
    board_new: int  # added to the board room since I last opened it
    polls_waiting: int  # that I haven't answered yet
    bodies: List[StaffBody]


class StaffPerson(BaseModel):
    """Email, access, last visit and the board are only there for superadmins, HR, management and the body's admins."""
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
    board: Optional[BoardPlace] = None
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
    leads: Optional[List[UUID]] = Field(None, max_length=50)  # the departments they lead
    board: BoardPlace = "no"

    _name = field_validator("full_name")(_clean_name)

    @model_validator(mode="after")
    def _role_matches_body(self):
        if self.role in ALL_BODIES_ROLES and self.org_id:
            raise ValueError("Superadmins, HR and management work across all bodies, so don't choose a body.")
        if self.role not in ALL_BODIES_ROLES and not self.org_id:
            raise ValueError("Choose the body this person works for.")
        return self


class StaffPersonUpdate(BaseModel):
    full_name: Optional[str] = Field(None, max_length=255)
    role: Optional[StaffRole] = None
    is_active: Optional[bool] = None
    leads: Optional[List[UUID]] = Field(None, max_length=50)  # the departments they lead, and no others
    board: Optional[BoardPlace] = None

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
    all_bodies: bool = False  # a superadmin, HR or management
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
    email: Optional[str] = None  # for the person, their lead, HR, management, superadmins and the body's admins
    contract: Optional[StaffContract] = None  # for the person, their lead, HR and management; none for anyone else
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


# ----------------------------------------------------------------------
# Goals and learning agreements
# ----------------------------------------------------------------------
AgreementStatus = Literal["not_started", "draft", "waiting_for_lead", "changes_requested", "waiting_for_hr", "approved"]
LearningType = Literal["on_the_job", "training"]


class _Written(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class StaffDeliverable(_Written):
    what: str = Field("", max_length=500)
    done_when: str = Field("", max_length=500)
    target_date: Optional[date] = None


class StaffLearningGoal(_Written):
    goal: str = Field("", max_length=500)
    type: Optional[LearningType] = None


class StaffAgreementText(_Written):
    """All of it, finished or not: what is missing only matters when the person signs. Empty rows are left out."""
    summary: Optional[str] = Field(None, max_length=2000)
    deliverables: List[StaffDeliverable] = Field(default_factory=list, max_length=5)
    learning_goals: List[StaffLearningGoal] = Field(default_factory=list, max_length=3)

    @field_validator("deliverables", "learning_goals")
    @classmethod
    def _without_empty_rows(cls, rows):
        return [row for row in rows if any(row.model_dump().values())]


class StaffAgreementStart(BaseModel):
    staff_id: UUID  # my own entry in the directory; someone who works for two bodies has two


class StaffAgreementSign(BaseModel):
    signature: str = Field(max_length=255)


class StaffAgreementDecision(BaseModel):
    """The lead's or HR's answer: a signature, or what has to change."""
    approve: bool
    round: int  # of the text they read
    signature: Optional[str] = Field(None, max_length=255)
    comment: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _says_what_to_change(self):
        self.comment = (self.comment or "").strip() or None
        if not self.approve and not self.comment:
            raise ValueError("Write what should change.")
        return self


class StaffAgreementRow(BaseModel):
    id: Optional[UUID] = None  # none: not started
    status: AgreementStatus
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    lead_name: Optional[str] = None  # who signs now; who signed is in lead_signature
    hr_name: Optional[str] = None
    lead_signature: Optional[str] = None
    hr_signature: Optional[str] = None
    person_signed_at: Optional[datetime] = None
    hr_signed_at: Optional[datetime] = None
    is_mine: bool
    is_lead: bool
    my_turn: bool  # it waits for me
    can_open: bool


class StaffAgreement(StaffAgreementRow):
    contract_type: Optional[ContractType] = None
    start_date: Optional[date] = None
    summary: Optional[str] = None
    deliverables: List[StaffDeliverable]
    learning_goals: List[StaffLearningGoal]
    round: int
    person_signature: Optional[str] = None
    lead_signed_at: Optional[datetime] = None
    changes_text: Optional[str] = None
    changes_by: Optional[str] = None
    changes_at: Optional[datetime] = None
    step: Optional[Literal["person", "lead", "hr"]] = None  # what I can do now: write it, or sign it as the lead or HR
    sign_as: Optional[str] = None  # the name I type to sign
    # It comes from HR's list, until they sign it here. If it is approved, it was signed before VOCHE and has no PDF here
    imported_at: Optional[datetime] = None
    old_link: Optional[str] = None  # where the signed PDF is then
    missing: List[str]  # what I still have to write before I can sign


# ----------------------------------------------------------------------
# Tasks and check-ins
# ----------------------------------------------------------------------
TaskStatus = Literal["not_started", "in_progress", "blocked", "done", "confirmed"]
TaskProgress = Literal["not_started", "in_progress", "blocked", "done"]  # what the person can say themselves


class _Task(_Written):
    @field_validator("text", "details", check_fields=False)
    @classmethod
    def _empty_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class _Note(_Task):
    text: Optional[str] = Field(None, max_length=1000)


class StaffTaskCreate(_Task):
    staff_id: UUID  # whose task it is: mine, or someone I lead
    title: str = Field(min_length=1, max_length=500)
    details: Optional[str] = Field(None, max_length=2000)
    due_date: date
    shared: bool = False


class StaffTaskEdit(_Task):
    """Only the fields that are sent change."""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    details: Optional[str] = Field(None, max_length=2000)
    due_date: Optional[date] = None
    shared: Optional[bool] = None


class StaffTaskUpdate(_Note):
    status: TaskProgress


class StaffTaskDecision(_Note):
    """The lead or HR: it is done, or not yet and why."""
    confirm: bool

    @model_validator(mode="after")
    def _says_what_is_missing(self):
        if not self.confirm and not self.text:
            raise ValueError("Write what is still missing.")
        return self


class StaffTaskComment(_Written):
    text: str = Field(min_length=1, max_length=1000)


class StaffCheckinTask(StaffTaskUpdate):
    id: UUID


class StaffCheckin(BaseModel):
    tasks: List[StaffCheckinTask] = Field(max_length=200)  # all my open tasks


class StaffCheckinSetting(BaseModel):
    every: CheckinEvery


class StaffTask(BaseModel):
    id: UUID
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    lead_name: Optional[str] = None
    hr_name: Optional[str] = None
    kind: TaskKind
    title: str
    details: Optional[str] = None  # for a deliverable: how you know it is done
    due_date: date
    status: TaskStatus
    shared: bool  # with the person's team
    assigned_by_name: Optional[str] = None
    meeting_id: Optional[UUID] = None  # these three: an action item. None once the notes are removed
    meeting_title: Optional[str] = None
    meeting_on: Optional[date] = None
    project_id: Optional[UUID] = None  # these two: a task of a project. None once the project is removed
    project_title: Optional[str] = None
    done_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    confirmed_by_name: Optional[str] = None
    comments: int
    overdue: bool
    finished: bool  # confirmed, or done if nobody has to confirm it
    is_mine: bool
    is_lead: bool
    my_turn: bool  # it waits for me to confirm
    can_update: bool
    can_confirm: bool
    can_reopen: bool
    can_edit: bool


class StaffTaskNote(BaseModel):
    id: UUID
    author_name: Optional[str] = None
    status: Optional[TaskStatus] = None  # the new one, if it changed
    text: Optional[str] = None
    created_at: datetime


class StaffTaskWithNotes(StaffTask):
    notes: List[StaffTaskNote]


class StaffTaskPerson(BaseModel):
    """Me, someone I lead, or anyone for HR."""
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    lead_name: Optional[str] = None
    is_mine: bool
    is_lead: bool
    checkin_every: CheckinEvery
    last_checkin_at: Optional[datetime] = None
    next_checkin_on: Optional[date] = None  # none: no open tasks
    checkin_due: bool


class StaffTasks(BaseModel):
    tasks: List[StaffTask]
    people: List[StaffTaskPerson]


# ----------------------------------------------------------------------
# Onboarding
# ----------------------------------------------------------------------
# The last three VOCHE ticks by itself: they have a password, filled in their details, and their agreement is approved
StepTickedBy = Literal["person", "lead", "hr", "signed_in", "details", "agreement"]
OnboardingStatus = Literal["in_progress", "late", "finished"]  # late: a step is past its date


class StaffStepValues(_Task):
    """A step for everyone who starts, or only for one body, department or role."""
    title: str = Field(min_length=1, max_length=200)
    details: Optional[str] = Field(None, max_length=1000)
    link: Optional[str] = Field(None, max_length=500)
    days: int = Field(ge=0, le=365)  # due this many days after the start date
    org_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    role: Optional[StaffRole] = None
    ticked_by: StepTickedBy

    @field_validator("link")
    @classmethod
    def _is_link(cls, value: Optional[str]) -> Optional[str]:
        return _check_link(value or None, "The link")

    @model_validator(mode="after")
    def _department_needs_body(self):
        if self.department_id and not self.org_id:
            raise ValueError("Choose the body of this department too.")
        return self


class StaffStep(BaseModel):
    id: UUID
    title: str
    details: Optional[str] = None
    link: Optional[str] = None
    days: int
    org_id: Optional[UUID] = None
    body_name: Optional[str] = None
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None
    role: Optional[StaffRole] = None
    ticked_by: StepTickedBy


class StaffTick(BaseModel):
    done: bool


class StaffChecklistStep(BaseModel):
    """A step on someone's checklist."""
    id: UUID
    title: str
    details: Optional[str] = None
    link: Optional[str] = None
    ticked_by: StepTickedBy
    due_date: date
    overdue: bool
    done_at: Optional[datetime] = None
    done_by_name: Optional[str] = None  # none: VOCHE itself
    can_tick: bool
    can_untick: bool
    my_turn: bool


class StaffChecklist(BaseModel):
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    lead_name: Optional[str] = None
    is_mine: bool
    is_lead: bool
    status: OnboardingStatus
    starts_on: date  # the steps count from here
    finished_at: Optional[datetime] = None
    steps: List[StaffChecklistStep]


class StaffWithoutChecklist(BaseModel):
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None


class StaffChecklists(BaseModel):
    people: List[StaffChecklist]
    without: List[StaffWithoutChecklist]  # only for HR, who can start one


# ----------------------------------------------------------------------
# Leaving
# ----------------------------------------------------------------------
LeavingStep = Literal["handover", "files", "handover_checked", "successor", "survey", "certificate", "access", "slack", "drive"]
LeavingReason = Literal["contract_ended", "new_job", "studies", "time", "work", "personal", "other"]


class StaffLastDay(BaseModel):
    last_day: Optional[date] = None  # none: they stay


class StaffHandover(_Written):
    text: str = Field(min_length=1, max_length=5000)


class StaffSurvey(_Written):
    reason: LeavingReason
    rating: int = Field(ge=1, le=5)  # 5 is very good
    went_well: Optional[str] = Field(None, max_length=2000)
    could_be_better: Optional[str] = Field(None, max_length=2000)

    @field_validator("went_well", "could_be_better")
    @classmethod
    def _empty_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class StaffAlumniChoice(_Written):
    show_as_alumni: bool
    contact: Optional[str] = Field(None, max_length=255)  # an email address or a link

    @field_validator("contact")
    @classmethod
    def _empty_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class StaffCertificateValues(_Written):
    job_title: str = Field(min_length=1, max_length=120)
    start_date: date


class StaffLeavingStep(BaseModel):
    key: LeavingStep
    by: Literal["person", "lead", "hr", "it", "voche"]
    title: str
    details: Optional[str] = None
    due_date: date
    overdue: bool
    done_at: Optional[datetime] = None
    done_by_name: Optional[str] = None  # only for a step that was ticked
    can_tick: bool
    can_untick: bool
    my_turn: bool


class StaffOpenTask(BaseModel):
    id: UUID
    kind: TaskKind
    title: str
    due_date: date
    status: TaskStatus


class StaffLeavingPerson(BaseModel):
    """Someone who leaves, or has left. The IT department only gets the first part, with its own steps."""
    staff_id: UUID
    full_name: str
    email: Optional[str] = None
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    last_day: date
    has_left: bool
    is_mine: bool
    is_lead: bool
    status: OnboardingStatus
    steps: List[StaffLeavingStep]
    can_set_last_day: bool
    can_make_certificate: bool
    lead_name: Optional[str] = None
    contract_type: Optional[ContractType] = None
    start_date: Optional[date] = None
    handover: Optional[str] = None
    handover_at: Optional[datetime] = None
    open_tasks: List[StaffOpenTask]
    delivered: List[str]  # confirmed deliverables, for the certificate
    has_certificate: bool  # that I may open
    certificate_at: Optional[datetime] = None
    certificate_by_name: Optional[str] = None
    # Only for the person and HR
    survey: Optional[StaffSurvey] = None
    show_as_alumni: Optional[bool] = None
    contact: Optional[str] = None


class StaffNotLeaving(BaseModel):
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    last_day: Optional[date] = None  # more than 30 days away
    is_active: bool


class StaffLeavingList(BaseModel):
    people: List[StaffLeavingPerson]
    others: List[StaffNotLeaving]  # only for HR


class StaffAlumnus(BaseModel):
    staff_id: UUID
    full_name: str
    job_title: Optional[str] = None
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    left_on: date
    show_as_alumni: bool  # not: only HR and management see them here
    contact: Optional[str] = None


# ----------------------------------------------------------------------
# News
# ----------------------------------------------------------------------
class StaffAudience(BaseModel):
    """Who a post, something on the calendar, a link or meeting notes are for: everyone, one body, or one department of it."""
    org_id: Optional[UUID] = None
    department_id: Optional[UUID] = None


class StaffAudienceChoice(StaffAudience):
    body_name: Optional[str] = None
    department_name: Optional[str] = None


class _News(_Task):
    link: Optional[str] = Field(None, max_length=500)

    @field_validator("link")
    @classmethod
    def _is_link(cls, value: Optional[str]) -> Optional[str]:
        return _check_link(value or None, "The link")


class StaffNewsCreate(StaffAudience, _News):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=5000)
    pinned: bool = False


class StaffNewsEdit(_News):
    """Only the fields that are sent change. Without a text, a welcome post gets the one VOCHE writes."""
    title: Optional[str] = Field(None, max_length=200)
    text: Optional[str] = Field(None, max_length=5000)
    pinned: bool = False


class StaffNewsPost(StaffAudienceChoice):
    id: UUID
    welcome: bool  # for a new colleague, posted by VOCHE itself
    title: str
    text: str
    link: Optional[str] = None
    pinned: bool
    author_name: Optional[str] = None  # none: VOCHE itself, or the IT department
    author_title: Optional[str] = None
    created_at: datetime
    edited_at: Optional[datetime] = None
    is_new: bool  # since I last opened the news
    can_edit: bool
    can_pin: bool
    can_remove: bool


class StaffNews(BaseModel):
    posts: List[StaffNewsPost]
    audiences: List[StaffAudienceChoice]  # for whom I can post
    as_of: datetime  # send it back once the list is on the screen


class StaffNewsSeen(BaseModel):
    as_of: AwareDatetime


# ----------------------------------------------------------------------
# The calendar
# ----------------------------------------------------------------------
CalendarKind = Literal["meeting", "deadline", "event", "day_off", "away"]
CalendarRepeats = Literal["week", "two_weeks", "month"]  # month: such as every second Tuesday
CalendarDay = Annotated[date, Field(ge=date(2020, 1, 1), le=date(2100, 12, 31))]


class StaffCalendarValues(_News):
    """What doesn't belong to this kind is left out, such as the title when someone is away."""
    title: Optional[str] = Field(None, max_length=200)
    text: Optional[str] = Field(None, max_length=2000)
    starts_on: CalendarDay  # the first one, if it repeats
    ends_on: Optional[CalendarDay] = None  # none: the same day
    start_time: Optional[time] = None  # these three: only a meeting
    end_time: Optional[time] = None
    time_zone: Optional[str] = Field(None, max_length=60)
    repeats: Optional[CalendarRepeats] = None  # only a meeting or a deadline
    repeats_until: Optional[CalendarDay] = None

    @field_validator("start_time", "end_time")
    @classmethod
    def _on_that_clock(cls, value: Optional[time]) -> Optional[time]:
        return value and value.replace(second=0, microsecond=0, tzinfo=None)


class StaffCalendarCreate(StaffAudience, StaffCalendarValues):
    kind: CalendarKind


class StaffCalendarEntry(StaffAudienceChoice):
    """One day of the calendar, or several in a row. Of what repeats there is one for each time."""
    id: UUID
    kind: Literal[CalendarKind, "task", "funding", "project"]  # these three come from the tasks, the fundraising list and the projects
    day: date  # a meeting: where it was planned
    last_day: date
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    title: Optional[str] = None
    text: Optional[str] = None
    link: Optional[str] = None
    person_name: Optional[str] = None  # who is away, or whose task it is
    is_mine: bool
    org_ids: List[UUID]  # the bodies that see it. Empty: all of them
    author_name: Optional[str] = None  # none: the IT department
    can_edit: bool
    # As it was planned, to change it. The first one, if it repeats
    starts_on: date
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    time_zone: Optional[str] = None
    repeats: Optional[CalendarRepeats] = None
    repeats_until: Optional[date] = None
    # A meeting: its notes of this day, or whether I can start them
    notes_id: Optional[UUID] = None
    can_write_notes: bool = False


class StaffCalendar(BaseModel):
    entries: List[StaffCalendarEntry]
    audiences: List[StaffAudienceChoice]  # for whom I can add something
    can_be_away: bool  # not an admin with their own account


# ----------------------------------------------------------------------
# The handbook and the links
# ----------------------------------------------------------------------
LinkKind = Literal["policy", "course", "report", "template", "drive", "slack", "other"]


class StaffLinkValues(_News):
    title: str = Field(min_length=1, max_length=200)
    text: Optional[str] = Field(None, max_length=500)
    link: str = Field(min_length=1, max_length=500)
    version: Optional[str] = Field(None, max_length=50)  # these two: only the handbook and the policies
    dated: Optional[CalendarDay] = None


class StaffLinkCreate(StaffAudience, StaffLinkValues):
    kind: LinkKind


class StaffLink(StaffAudienceChoice):
    id: UUID
    kind: LinkKind
    title: str
    text: Optional[str] = None
    link: str
    version: Optional[str] = None
    dated: Optional[date] = None
    can_edit: bool


class StaffLinks(BaseModel):
    links: List[StaffLink]
    audiences: List[StaffAudienceChoice]  # for whom I can add a link
    can_add_policies: bool


# ----------------------------------------------------------------------
# The fundraising list
# ----------------------------------------------------------------------
FundingStage = Literal["forthcoming", "available", "pursuing_coordinator", "coordinator_found", "in_consortium", "writing",
                       "submitted", "awarded", "unsuccessful", "no_go"]


class StaffFundingStage(BaseModel):
    stage: FundingStage


class StaffFundingValues(_Written):
    funder: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    call_ref: Optional[str] = Field(None, max_length=120)
    deadline: Optional[CalendarDay] = None
    second_deadline: Optional[CalendarDay] = None  # when there is a first stage
    people: List[UUID] = Field(default_factory=list, max_length=20)  # the focal points
    budget: Optional[str] = Field(None, max_length=200)
    coordinator: Optional[str] = Field(None, max_length=500)
    partners: Optional[str] = Field(None, max_length=2000)
    work_packages: Optional[str] = Field(None, max_length=300)
    link: Optional[str] = Field(None, max_length=2000)
    proposal_link: Optional[str] = Field(None, max_length=2000)
    notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("call_ref", "budget", "coordinator", "partners", "work_packages", "link", "proposal_link", "notes")
    @classmethod
    def _empty_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None

    @field_validator("link", "proposal_link")
    @classmethod
    def _is_link(cls, value: Optional[str]) -> Optional[str]:
        return _check_link(value or None, "The link")


class StaffFundingCreate(StaffFundingStage, StaffFundingValues):
    org_id: UUID


class StaffFundingPerson(BaseModel):
    staff_id: UUID
    full_name: str


class StaffFundingChoice(StaffFundingPerson):
    org_id: UUID  # the body they work for
    is_me: bool


class StaffFundingCall(StaffFundingStage):
    id: UUID
    org_id: UUID
    body_name: str
    funder: str
    title: str
    call_ref: Optional[str] = None
    deadline: Optional[date] = None
    second_deadline: Optional[date] = None
    next_deadline: Optional[date] = None  # the first one that is still to come, or else the last
    passed: bool  # it isn't submitted, and there is no deadline left
    people: List[StaffFundingPerson]
    budget: Optional[str] = None
    coordinator: Optional[str] = None
    partners: Optional[str] = None
    work_packages: Optional[str] = None
    link: Optional[str] = None
    proposal_link: Optional[str] = None
    notes: Optional[str] = None
    author_name: Optional[str] = None  # none: the IT department, or someone who is gone
    created_at: datetime
    edited_at: Optional[datetime] = None
    is_mine: bool  # I am a focal point
    can_edit: bool


class StaffFunding(BaseModel):
    calls: List[StaffFundingCall]
    people: List[StaffFundingChoice]  # who can be a focal point
    can_import: List[UUID]  # the bodies whose old list I can bring in


# ----------------------------------------------------------------------
# Meeting notes
# ----------------------------------------------------------------------
class StaffMeetingValues(_News):
    title: str = Field(min_length=1, max_length=200)
    held_on: CalendarDay
    people: List[UUID] = Field(default_factory=list, max_length=300)  # who was there
    guests: Optional[str] = Field(None, max_length=500)  # and isn't in the staff area, or not for these notes
    agenda: Optional[str] = Field(None, max_length=5000)
    minutes: Optional[str] = Field(None, max_length=20000)
    decisions: Optional[str] = Field(None, max_length=5000)

    @field_validator("guests", "agenda", "minutes", "decisions")
    @classmethod
    def _nothing_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class StaffMeetingCreate(StaffAudience, StaffMeetingValues):
    calendar_id: Optional[UUID] = None  # then it says who the meeting is for


class StaffMeetingEdit(StaffMeetingValues):
    version: int  # of the notes that were changed: 409 if they are different by now


class StaffItemValues(_Written):
    title: str = Field(min_length=1, max_length=500)
    due_date: date


class StaffItemCreate(StaffItemValues):
    staff_id: UUID


class StaffItem(BaseModel):
    """What someone has to do for a project, or after a meeting. id is the task."""
    id: UUID
    staff_id: UUID
    full_name: str
    has_left: bool
    title: str
    due_date: date
    status: TaskStatus
    done_at: Optional[datetime] = None
    overdue: bool
    is_mine: bool
    can_open: bool  # the task, with what was written about it


class StaffMeetingItem(StaffItem):
    meeting_id: UUID
    meeting_title: str
    meeting_on: date


class StaffMeetingRow(StaffAudienceChoice):
    id: UUID
    title: str
    held_on: date
    author_name: Optional[str] = None  # none: the IT department, or someone who is gone
    has_minutes: bool  # more than an agenda
    open_items: int


class StaffMeetings(BaseModel):
    meetings: List[StaffMeetingRow]
    more: bool  # there are older ones
    items: List[StaffMeetingItem]  # still open, of all meetings
    places: List[StaffAudienceChoice]  # for whom I can write notes


class StaffMeetingPerson(BaseModel):
    staff_id: UUID
    full_name: str


class StaffMeetingReader(StaffMeetingPerson):
    is_me: bool
    works_there: bool  # not only reads the notes, like HR


class StaffMeeting(StaffAudienceChoice):
    id: UUID
    calendar_id: Optional[UUID] = None
    title: str
    held_on: date
    link: Optional[str] = None
    agenda: Optional[str] = None
    minutes: Optional[str] = None
    decisions: Optional[str] = None
    guests: Optional[str] = None
    people: List[StaffMeetingPerson]
    items: List[StaffMeetingItem]
    earlier_items: List[StaffMeetingItem]  # still open from the days before of the same meeting
    version: int
    author_name: Optional[str] = None
    created_at: datetime
    edited_by_name: Optional[str] = None
    edited_at: Optional[datetime] = None
    can_edit: bool


# ----------------------------------------------------------------------
# Projects
# ----------------------------------------------------------------------
ProjectStage = Literal["planned", "running", "on_hold", "finished", "stopped"]
ProjectHealth = Literal["green", "amber", "red"]  # on track, needs attention, needs help


class StaffProjectValues(_News):
    title: str = Field(min_length=1, max_length=200)
    details: Optional[str] = Field(None, max_length=5000)
    department_id: Optional[UUID] = None  # which one runs it. The whole body sees it
    deadline: Optional[CalendarDay] = None
    leads: List[UUID] = Field(min_length=1, max_length=10)
    team: List[UUID] = Field(default_factory=list, max_length=300)  # the others who work on it


class StaffProjectCreate(StaffProjectValues):
    org_id: Optional[UUID] = None  # none: of all bodies together
    stage: ProjectStage = "planned"


class StaffProjectUpdateCreate(_Task):
    stage: ProjectStage
    health: ProjectHealth
    text: Optional[str] = Field(None, max_length=2000)


class StaffProjectUpdate(BaseModel):
    """Without a stage and a health: something else changed, such as the deadline."""
    id: UUID
    author_name: Optional[str] = None  # none: the IT department, or someone who is gone
    stage: Optional[ProjectStage] = None
    health: Optional[ProjectHealth] = None
    text: Optional[str] = None
    created_at: datetime


class StaffProjectPerson(BaseModel):
    staff_id: UUID
    full_name: str
    leads: bool
    is_me: bool


class StaffProjectChoice(BaseModel):
    staff_id: UUID
    full_name: str
    is_me: bool
    works_there: bool  # not only sees it, like HR


class StaffProjectRow(BaseModel):
    id: UUID
    org_id: Optional[UUID] = None
    body_name: Optional[str] = None
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None
    title: str
    details: Optional[str] = None
    deadline: Optional[date] = None
    link: Optional[str] = None
    stage: ProjectStage
    health: ProjectHealth
    people: List[StaffProjectPerson]  # the leads first
    tasks: int
    tasks_done: int
    update_text: Optional[str] = None  # what the last update said
    updated_by_name: Optional[str] = None
    updated_at: datetime  # without updates: when it was started here
    author_name: Optional[str] = None
    created_at: datetime
    edited_at: Optional[datetime] = None
    passed: bool  # the deadline, and it isn't finished
    quiet: bool  # it is running, and nobody has said how for a month
    waiting: bool  # for me, because I lead it
    is_mine: bool  # I work on it
    is_lead: bool
    can_edit: bool  # also give tasks, and say how it is going
    can_remove: bool


class StaffProject(StaffProjectRow):
    updates: List[StaffProjectUpdate]
    items: List[StaffItem]  # its tasks


class StaffProjectPlace(BaseModel):
    org_id: Optional[UUID] = None  # none: all bodies together
    body_name: Optional[str] = None


class StaffProjects(BaseModel):
    projects: List[StaffProjectRow]
    places: List[StaffProjectPlace]  # for whom I can start one


# ----------------------------------------------------------------------
# The board room
# ----------------------------------------------------------------------
BoardOutcome = Literal["proposed", "adopted", "rejected"]


class StaffBoardValues(_News):
    title: str = Field(min_length=1, max_length=200)
    dated: CalendarDay  # of the meeting, or of the decision
    text: Optional[str] = Field(None, max_length=10000)
    outcome: Optional[BoardOutcome] = None  # only a resolution


class StaffBoardCreate(StaffBoardValues):
    kind: Literal["paper", "minutes", "resolution"]


class StaffBoardItem(BaseModel):
    id: UUID
    kind: str
    title: str
    dated: date
    text: Optional[str] = None
    link: Optional[str] = None
    outcome: Optional[BoardOutcome] = None
    author_name: Optional[str] = None  # none: someone who is gone
    created_at: datetime
    edited_at: Optional[datetime] = None
    is_new: bool  # since I last opened the board room


class StaffBoardMember(BaseModel):
    staff_id: UUID
    full_name: str
    keeps: bool  # adds and changes the papers
    is_me: bool


class StaffBoardRoom(BaseModel):
    items: List[StaffBoardItem]
    members: List[StaffBoardMember]
    can_edit: bool
    as_of: datetime  # send it back once the list is on the screen


# ----------------------------------------------------------------------
# Polls
# ----------------------------------------------------------------------
class StaffPollQuestion(_Written):
    kind: Literal["choice", "rating", "text"]  # rating: from 1 to 5
    question: str = Field(min_length=1, max_length=500)
    choices: List[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=10)  # only for a choice

    @field_validator("choices")
    @classmethod
    def _without_empty_rows(cls, choices):
        return [choice.strip() for choice in choices if choice.strip()]

    @model_validator(mode="after")
    def _has_choices(self):
        if self.kind != "choice":
            self.choices = []
        elif len(self.choices) < 2 or len({choice.casefold() for choice in self.choices}) < len(self.choices):
            raise ValueError("Give at least two different answers to choose from.")
        return self


class StaffPollCreate(StaffAudience, _Task):
    title: str = Field(min_length=1, max_length=200)
    text: Optional[str] = Field(None, max_length=2000)
    anonymous: bool
    closes_on: CalendarDay  # the last day to answer
    questions: List[StaffPollQuestion] = Field(min_length=1, max_length=10)


class StaffPollAnswers(BaseModel):
    """One for each question, in the same order: the number of the choice (0 is the first), 1 to 5, or a text."""
    answers: List[Optional[Union[StrictInt, Annotated[StrictStr, Field(max_length=2000)]]]] = Field(max_length=10)


class StaffPoll(StaffAudienceChoice):
    id: UUID
    title: str
    text: Optional[str] = None
    anonymous: bool
    closes_on: date
    closed: bool
    questions: List[StaffPollQuestion]
    author_name: Optional[str] = None
    created_at: datetime
    answered: bool  # by me
    my_turn: bool
    people_asked: Optional[int] = None  # these two: only for HR and management
    people_answered: Optional[int] = None


class StaffPolls(BaseModel):
    polls: List[StaffPoll]
    can_make: bool
    audiences: List[StaffAudienceChoice]  # whom I can ask


class StaffPollCount(BaseModel):
    count: int
    names: List[str]  # empty in an anonymous poll


class StaffPollText(BaseModel):
    text: str
    full_name: Optional[str] = None


class StaffPollResult(StaffPollQuestion):
    answered: int
    counts: List[StaffPollCount]  # for each choice, or for 1 to 5
    average: Optional[float] = None  # of a rating
    texts: List[StaffPollText]


class StaffPollResults(BaseModel):
    poll: StaffPoll
    hidden: Optional[Literal["open", "few"]] = None  # an anonymous poll that is still open, or with too few answers
    questions: List[StaffPollResult]


# ----------------------------------------------------------------------
# What people learn
# ----------------------------------------------------------------------
class StaffLearningValues(_News):
    title: Optional[str] = Field(None, max_length=200)  # only a training of their own has one
    finished_on: CalendarDay
    text: Optional[str] = Field(None, max_length=2000)


class StaffLearningCreate(StaffLearningValues):
    """A goal of my agreement, a course, or a training of my own."""
    agreement_id: Optional[UUID] = None
    goal: Optional[int] = Field(None, ge=0, le=2)  # 0 is the first one
    course_id: Optional[UUID] = None

    @model_validator(mode="after")
    def _is_one_thing(self):
        if (self.agreement_id is None) != (self.goal is None) or [bool(self.agreement_id), bool(self.course_id), bool(self.title)].count(True) != 1:
            raise ValueError("Say what you finished: a learning goal, a course, or the name of a training.")
        return self


class StaffLearningRecord(BaseModel):
    id: UUID
    goal: Optional[int] = None  # it was a learning goal of an agreement
    course_id: Optional[UUID] = None
    title: str
    finished_on: date
    text: Optional[str] = None
    link: Optional[str] = None


class StaffLearningGoalState(StaffLearningGoal):
    agreement_id: UUID
    number: int
    finished_on: Optional[date] = None


class StaffLearner(BaseModel):
    staff_id: UUID
    full_name: str
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    is_mine: bool
    goals: List[StaffLearningGoalState]
    records: List[StaffLearningRecord]


class StaffLearning(BaseModel):
    people: List[StaffLearner]
    courses: List[StaffLink]
    can_record: bool


# ----------------------------------------------------------------------
# The lists from before VOCHE
# ----------------------------------------------------------------------
ListName = Literal["people", "departments", "agreements", "deliverables", "fundraising"]


class StaffImportColumn(BaseModel):
    label: str
    needed: bool
    hint: Optional[str] = None


class StaffImportList(BaseModel):
    key: ListName
    columns: List[StaffImportColumn]


class StaffImport(BaseModel):
    org_id: UUID  # the body the lists are from
    # The text of a CSV file, or copied from a sheet
    lists: Dict[ListName, Annotated[str, Field(max_length=2_000_000)]]


class StaffImportSave(StaffImport):
    fingerprint: str = Field(min_length=1, max_length=64)  # of the check: what they saw is what is saved


class StaffImportRow(BaseModel):
    line: int  # as in the sheet
    label: str
    about: str
    result: Literal["new", "changed", "same", "left_out"]  # changed: something that was empty is filled in
    notes: List[str]


class StaffImportColumnRead(BaseModel):
    name: str  # as in the sheet
    read_as: Optional[str] = None  # none: VOCHE doesn't know this column


class StaffImportListOutcome(BaseModel):
    key: ListName
    problem: Optional[str] = None  # why none of it can be read
    columns: List[StaffImportColumnRead]
    rows: List[StaffImportRow]
    new: int
    changed: int
    same: int
    left_out: int


class StaffImportOutcome(BaseModel):
    saved: bool
    fingerprint: str
    lists: List[StaffImportListOutcome]


# ----------------------------------------------------------------------
# The emails
# ----------------------------------------------------------------------
EmailTopic = Literal["tasks", "lists", "calendar", "news"]  # lists: agreements, polls, onboarding and leaving


class StaffEmailChoice(BaseModel):
    how_often: Literal["daily", "weekly", "never"]
    topics: List[EmailTopic] = Field(max_length=10)


class StaffEmails(BaseModel):
    how_often: Optional[Literal["daily", "weekly", "never"]] = None  # none: no staff login, so no morning email
    topics: List[EmailTopic]
    sending: bool  # VOCHE can write to this person
    why_not: Optional[str] = None  # only for the IT department


# ----------------------------------------------------------------------
# The dashboard
# ----------------------------------------------------------------------
class StaffDashboardPerson(BaseModel):
    staff_id: UUID
    full_name: str
    email: Optional[str] = None
    job_title: Optional[str] = None
    org_id: Optional[UUID] = None
    body_name: Optional[str] = None
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None
    lead_name: Optional[str] = None
    hr_name: Optional[str] = None
    # Deliverables and tasks given by the lead or HR. Each is counted once, and what is late only as late
    on_track: int
    blocked: int
    late: int
    to_confirm: int
    confirmed: int
    # None: management, who don't need one
    agreement_status: Optional[AgreementStatus] = None
    agreement_since: Optional[date] = None  # nothing has happened since then
    agreement_stuck: bool = False
    onboarding_status: Optional[OnboardingStatus] = None  # none: they have no checklist
    onboarding_done: int = 0
    onboarding_steps: int = 0
    onboarding_next: Optional[str] = None  # the first step that is still open
    leaving_status: Optional[OnboardingStatus] = None  # none: they don't leave in the next 30 days
    leaving_done: int = 0
    leaving_steps: int = 0
    leaving_next: Optional[str] = None
    contract_type: Optional[ContractType] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    joining: Optional[Literal["soon", "new"]] = None  # in the next 30 days, in the last 30 days
    last_checkin_at: Optional[datetime] = None
    next_checkin_on: Optional[date] = None
    checkin_due: bool = False


class StaffLeaver(BaseModel):
    """Someone whose access ended in the last 30 days. The steps are there if they had a last day."""
    staff_id: UUID
    full_name: str
    job_title: Optional[str] = None
    org_id: Optional[UUID] = None
    body_name: Optional[str] = None
    department_name: Optional[str] = None
    left_on: date
    leaving_status: Optional[OnboardingStatus] = None
    leaving_done: int = 0
    leaving_steps: int = 0
    leaving_next: Optional[str] = None


class StaffDashboard(BaseModel):
    people: List[StaffDashboardPerson]
    left: List[StaffLeaver]
