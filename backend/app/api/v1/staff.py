"""
The staff area: the bodies that run VOCHE together and the people who work for them.
Who may do what: services/staff_service.py. Signing in: services/staff_login_service.py.
The directory and the departments: services/staff_directory_service.py.
Goals and learning agreements: services/staff_agreement_service.py.
Tasks and check-ins: services/staff_task_service.py.
Onboarding checklists: services/staff_onboarding_service.py.
Leaving, and the alumni: services/staff_leaving_service.py.
News: services/staff_news_service.py. The calendar: services/staff_calendar_service.py.
The handbook and the links: services/staff_link_service.py. The emails: services/staff_email_service.py.
Meeting notes: services/staff_meeting_service.py. Projects: services/staff_project_service.py.
The board room: services/staff_board_service.py. Polls: services/staff_poll_service.py. Learning: services/staff_learning_service.py.
The fundraising list: services/staff_funding_service.py. The lists from before VOCHE: services/staff_import_service.py.
The dashboard: services/staff_dashboard_service.py.
"""
from datetime import date, datetime, timezone
from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, Security, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import security_optional
from app.schemas.staff import (
    CalendarDay,
    StaffAgreement, StaffAgreementDecision, StaffAgreementRow, StaffAgreementSign, StaffAgreementStart, StaffAgreementText,
    StaffAlumniChoice, StaffAlumnus, StaffBoardCreate, StaffBoardItem, StaffBoardRoom, StaffBoardValues, StaffBody, StaffBodyUpdate, StaffCalendar, StaffCalendarCreate, StaffCalendarEntry, StaffCalendarValues,
    StaffCertificateValues, StaffCheckin, StaffCheckinSetting, StaffChecklist, StaffChecklists, StaffChoosePassword, StaffCode,
    StaffDashboard, StaffDepartment, StaffDepartmentCreate, StaffDepartmentUpdate, StaffEmailChoice, StaffEmails,
    StaffEntry, StaffEntryUpdate, StaffFunding, StaffFundingCall, StaffFundingCreate, StaffFundingStage, StaffFundingValues, StaffHandover, StaffImport, StaffImportList, StaffImportOutcome, StaffImportSave, StaffItemCreate, StaffItemValues, StaffLastDay, StaffLearning, StaffLearningCreate, StaffLearningValues, StaffLeavingList, StaffLeavingPerson, StaffLink, StaffLinkCreate, StaffLinks, StaffLinkValues, StaffMe,
    StaffMeeting, StaffMeetingCreate, StaffMeetingEdit, StaffMeetingReader, StaffMeetings,
    StaffNews, StaffNewsCreate, StaffNewsEdit, StaffNewsPost, StaffNewsSeen, StaffPerson, StaffPersonCreate, StaffPersonUpdate, StaffPersonWithCode,
    StaffPoll, StaffPollAnswers, StaffPollCreate, StaffPollResults, StaffPolls,
    StaffProject, StaffProjectChoice, StaffProjectCreate, StaffProjects, StaffProjectUpdateCreate, StaffProjectValues, StaffSession,
    StaffSignIn, StaffStep, StaffStepValues, StaffSurvey, StaffTaskComment, StaffTaskCreate, StaffTaskDecision, StaffTaskEdit, StaffTasks, StaffTaskUpdate, StaffTaskWithNotes, StaffTick,
)
from app.services import staff_agreement_service as agreements
from app.services import staff_board_service as board
from app.services import staff_calendar_service as calendars
from app.services import staff_dashboard_service as dashboards
from app.services import staff_directory_service as directory
from app.services import staff_email_service as emails
from app.services import staff_funding_service as funding
from app.services import staff_import_service as imports
from app.services import staff_learning_service as learning
from app.services import staff_leaving_service as leaving
from app.services import staff_link_service as links
from app.services import staff_login_service as logins
from app.services import staff_meeting_service as meetings
from app.services import staff_news_service as news
from app.services import staff_onboarding_service as onboarding
from app.services import staff_poll_service as polls
from app.services import staff_project_service as projects
from app.services import staff_service as service
from app.services import staff_task_service as tasks
from app.services.storage_service import content_disposition

router = APIRouter(prefix="/staff", tags=["Staff area"])


async def require_staff(token: Optional[HTTPAuthorizationCredentials] = Security(security_optional),
                        conn=Depends(get_connection)) -> service.Staff:
    return await service.staff_for_token(conn, token.credentials if token else None)


@router.post("/login", response_model=StaffSession)
async def sign_in(data: StaffSignIn, conn=Depends(get_connection)):
    """With the staff address and the password they chose. 409 choose_password: this is their one-time code, and it is right."""
    return await logins.sign_in(conn, data.email, data.password)


@router.post("/login/code", status_code=status.HTTP_204_NO_CONTENT)
async def check_code(data: StaffCode, conn=Depends(get_connection)):
    """Is this one-time code right? Asked before showing the form to choose a password."""
    await logins.check_code(conn, data.email, data.code)


@router.post("/login/password", response_model=StaffSession)
async def choose_password(data: StaffChoosePassword, conn=Depends(get_connection)):
    """Use the one-time code to choose a password. Signs them in."""
    return await logins.choose_password(conn, data.email, data.code, data.password)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Signs the staff login out on every device."""
    if staff.login_id:
        await logins.end_sessions(conn, staff.login_id)


@router.get("/me", response_model=StaffMe)
async def my_access(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What I may do, and the bodies I see."""
    await service.note_visit(conn, staff)
    return {
        "email": staff.email, "full_name": staff.full_name, "staff_login": bool(staff.login_id),
        "superadmin": staff.superadmin, "hr": staff.hr, "management": staff.management,
        "sees_all_bodies": staff.sees_all, "sees_records": staff.sees_records,
        "can_manage_people": staff.superadmin, "can_make_codes": staff.runs_all,
        "can_manage_departments": staff.runs_all, "can_set_checkins": staff.runs_all,
        "agreements_waiting": await agreements.waiting_for_me(conn, staff),
        "tasks_waiting": await tasks.waiting_for_me(conn, staff),
        **await onboarding.for_me(conn, staff),
        **await leaving.for_me(conn, staff),
        "news_unread": await news.unread(conn, staff),
        "funding_waiting": await funding.waiting_for_me(conn, staff),
        "projects_waiting": await projects.waiting_for_me(conn, staff),
        "board": staff.board, "board_new": len(await board.new_items(conn, staff)),
        "polls_waiting": len(await polls.for_me(conn, staff)),
        "bodies": await service.bodies(conn, staff),
    }


@router.patch("/bodies/{org_id}", response_model=StaffBody)
async def update_body(org_id: UUID, data: StaffBodyUpdate, staff: service.Staff = Depends(require_staff),
                      conn=Depends(get_connection)):
    """Superadmins, and the body's admins and editors."""
    return await service.update_body(conn, staff, str(org_id), data.model_dump(exclude_unset=True))


@router.put("/bodies/{org_id}/checkins", response_model=StaffBody)
async def set_checkins(org_id: UUID, data: StaffCheckinSetting, staff: service.Staff = Depends(require_staff),
                       conn=Depends(get_connection)):
    """HR and superadmins: how often the people of this body go through their tasks."""
    return await tasks.set_checkins(conn, staff, str(org_id), data.every)


@router.get("/people", response_model=List[StaffPerson])
async def list_people(org_id: Optional[UUID] = Query(None, description="Only this body"),
                      staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone for superadmins, HR and management; my own bodies for others."""
    return await service.people(conn, staff, str(org_id) if org_id else None)


@router.post("/people", response_model=StaffPersonWithCode, status_code=status.HTTP_201_CREATED)
async def add_person(data: StaffPersonCreate, staff: service.Staff = Depends(require_staff),
                     conn=Depends(get_connection)):
    """Superadmins only. The answer has the one-time code to give to the person."""
    return await service.add_person(
        conn, staff, full_name=data.full_name, email=data.email, role=data.role,
        org_id=str(data.org_id) if data.org_id else None, leads=data.leads, board=data.board,
    )


@router.post("/people/{person_id}/code", response_model=StaffPersonWithCode)
async def make_code(person_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The IT department and HR: a new one-time code, for a first login or a forgotten password."""
    return await service.make_code(conn, staff, str(person_id))


@router.patch("/people/{person_id}", response_model=StaffPerson)
async def update_person(person_id: UUID, data: StaffPersonUpdate, staff: service.Staff = Depends(require_staff),
                        conn=Depends(get_connection)):
    """Superadmins only: change a name, a role, which departments they lead or if they are on the board, or switch access off and on."""
    return await service.update_person(conn, staff, str(person_id), data.model_dump(exclude_unset=True))


@router.get("/directory", response_model=List[StaffEntry])
async def staff_directory(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone with access for superadmins, HR and management; the people of my own bodies for others. My own entry first."""
    return await directory.directory(conn, staff)


@router.patch("/directory/{person_id}", response_model=StaffEntry)
async def update_details(person_id: UUID, data: StaffEntryUpdate, staff: service.Staff = Depends(require_staff),
                         conn=Depends(get_connection)):
    """The person: about themselves. HR: everything. Superadmins: job title, department and lead."""
    return await directory.update_person(conn, staff, str(person_id), data.model_dump(exclude_unset=True))


@router.get("/departments", response_model=List[StaffDepartment])
async def list_departments(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await directory.departments(conn, staff)


@router.post("/departments", response_model=StaffDepartment, status_code=status.HTTP_201_CREATED)
async def add_department(data: StaffDepartmentCreate, staff: service.Staff = Depends(require_staff),
                         conn=Depends(get_connection)):
    """HR and superadmins only, like the next two."""
    return await directory.add_department(conn, staff, **data.model_dump())


@router.patch("/departments/{department_id}", response_model=StaffDepartment)
async def update_department(department_id: UUID, data: StaffDepartmentUpdate, staff: service.Staff = Depends(require_staff),
                            conn=Depends(get_connection)):
    """Change the name, the lead or the HR contact."""
    return await directory.update_department(conn, staff, str(department_id), data.model_dump(exclude_unset=True))


@router.delete("/departments/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_department(department_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Only when nobody works there."""
    await directory.remove_department(conn, staff, str(department_id))


@router.get("/agreements", response_model=List[StaffAgreementRow])
async def list_agreements(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Mine, those of the people I lead, and everyone's for HR and management. Also who doesn't have one yet."""
    return await agreements.overview(conn, staff)


@router.post("/agreements", response_model=StaffAgreement, status_code=status.HTTP_201_CREATED)
async def start_agreement(data: StaffAgreementStart, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """My own. If I am already working on one, the answer is that one."""
    return await agreements.start(conn, staff, str(data.staff_id))


@router.get("/agreements/{agreement_id}", response_model=StaffAgreement)
async def read_agreement(agreement_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await agreements.agreement(conn, staff, str(agreement_id))


@router.put("/agreements/{agreement_id}", response_model=StaffAgreement)
async def save_agreement(agreement_id: UUID, data: StaffAgreementText, staff: service.Staff = Depends(require_staff),
                         conn=Depends(get_connection)):
    """The person, until they sign and when changes are asked for."""
    return await agreements.save(conn, staff, str(agreement_id), data.model_dump(mode="json"))


@router.post("/agreements/{agreement_id}/sign", response_model=StaffAgreement)
async def sign_agreement(agreement_id: UUID, data: StaffAgreementSign, staff: service.Staff = Depends(require_staff),
                         conn=Depends(get_connection)):
    """The person signs what is saved. It goes to their lead."""
    return await agreements.sign(conn, staff, str(agreement_id), data.signature)


@router.post("/agreements/{agreement_id}/decision", response_model=StaffAgreement)
async def decide_agreement(agreement_id: UUID, data: StaffAgreementDecision, staff: service.Staff = Depends(require_staff),
                           conn=Depends(get_connection)):
    """The lead, then HR: sign it, or ask for changes."""
    if data.approve:
        return await agreements.approve(conn, staff, str(agreement_id), round_read=data.round, signature=data.signature)
    return await agreements.ask_for_changes(conn, staff, str(agreement_id), round_read=data.round, comment=data.comment)


@router.get("/agreements/{agreement_id}/pdf")
async def agreement_pdf(agreement_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The signed PDF, once HR has approved."""
    file_name, document = await agreements.pdf(conn, staff, str(agreement_id))
    return Response(document, media_type="application/pdf", headers={
        "Content-Disposition": content_disposition(file_name, download=True), "Cache-Control": "private, no-store",
    })


@router.get("/tasks", response_model=StaffTasks)
async def list_tasks(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Mine, those of the people I lead, everyone's for HR and management, and what my team shares."""
    return await tasks.overview(conn, staff)


@router.post("/tasks", response_model=StaffTaskWithNotes, status_code=status.HTTP_201_CREATED)
async def add_task(data: StaffTaskCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For myself, or for someone I lead. HR: for anyone."""
    return await tasks.add(conn, staff, **data.model_dump())


@router.post("/tasks/checkin", response_model=StaffTasks)
async def check_in(data: StaffCheckin, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """How all my open tasks are going."""
    return await tasks.check_in(conn, staff, [task.model_dump() for task in data.tasks])


@router.get("/tasks/{task_id}", response_model=StaffTaskWithNotes)
async def read_task(task_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await tasks.task(conn, staff, str(task_id))


@router.patch("/tasks/{task_id}", response_model=StaffTaskWithNotes)
async def edit_task(task_id: UUID, data: StaffTaskEdit, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """My own task, or as the lead or HR one that isn't. Of a deliverable only the due date."""
    return await tasks.edit(conn, staff, str(task_id), data.model_dump(exclude_unset=True))


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_task(task_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can edit it."""
    await tasks.remove(conn, staff, str(task_id))


@router.post("/tasks/{task_id}/status", response_model=StaffTaskWithNotes)
async def update_task(task_id: UUID, data: StaffTaskUpdate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The person says how it is going."""
    return await tasks.update(conn, staff, str(task_id), status=data.status, text=data.text)


@router.post("/tasks/{task_id}/decision", response_model=StaffTaskWithNotes)
async def decide_task(task_id: UUID, data: StaffTaskDecision, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The lead or HR: confirm that it is done, or send it back."""
    return await tasks.decide(conn, staff, str(task_id), confirm=data.confirm, text=data.text)


@router.post("/tasks/{task_id}/comments", response_model=StaffTaskWithNotes, status_code=status.HTTP_201_CREATED)
async def comment_on_task(task_id: UUID, data: StaffTaskComment, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone who can see it."""
    return await tasks.comment(conn, staff, str(task_id), data.text)


@router.get("/onboarding", response_model=StaffChecklists)
async def list_checklists(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Mine, those of the people I lead, and everyone's for HR and management."""
    return await onboarding.checklists(conn, staff)


@router.get("/onboarding/steps", response_model=List[StaffStep])
async def list_steps(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What everyone who starts goes through. HR, management and superadmins."""
    return await onboarding.steps(conn, staff)


@router.post("/onboarding/steps", response_model=StaffStep, status_code=status.HTTP_201_CREATED)
async def add_step(data: StaffStepValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and superadmins. Everyone who is still busy gets it too."""
    return await onboarding.add_step(conn, staff, data.model_dump())


@router.put("/onboarding/steps/{step_id}", response_model=StaffStep)
async def edit_step(step_id: UUID, data: StaffStepValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await onboarding.edit_step(conn, staff, str(step_id), data.model_dump())


@router.delete("/onboarding/steps/{step_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_step(step_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Those who ticked it keep it."""
    await onboarding.remove_step(conn, staff, str(step_id))


@router.post("/onboarding/{staff_id}", response_model=StaffChecklist, status_code=status.HTTP_201_CREATED)
async def start_checklist(staff_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR only, for those whose checklist didn't start by itself."""
    return await onboarding.start(conn, staff, str(staff_id))


@router.delete("/onboarding/{staff_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_checklist(staff_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR only."""
    await onboarding.remove(conn, staff, str(staff_id))


@router.put("/onboarding/{staff_id}/steps/{step_id}", response_model=StaffChecklist)
async def tick_step(staff_id: UUID, step_id: UUID, data: StaffTick, staff: service.Staff = Depends(require_staff),
                    conn=Depends(get_connection)):
    """This step is done, or not after all."""
    return await onboarding.tick(conn, staff, str(staff_id), str(step_id), data.done)


@router.get("/leaving", response_model=StaffLeavingList)
async def list_leaving(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Myself, the people I lead, and everyone who leaves for HR and management. The IT department: who has left."""
    return await leaving.leaving(conn, staff)


@router.get("/alumni", response_model=List[StaffAlumnus])
async def list_alumni(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Those who agreed to it; everyone who has left for HR and management."""
    return await leaving.alumni(conn, staff)


@router.put("/leaving/{staff_id}/last-day", response_model=StaffLeavingList)
async def set_last_day(staff_id: UUID, data: StaffLastDay, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR only: someone leaves, leaves later, or stays after all."""
    return await leaving.set_last_day(conn, staff, str(staff_id), data.last_day)


@router.put("/leaving/{staff_id}/steps/{step}", response_model=StaffLeavingPerson)
async def tick_leaving_step(staff_id: UUID, step: str, data: StaffTick, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await leaving.tick(conn, staff, str(staff_id), step, data.done)


@router.put("/leaving/{staff_id}/handover", response_model=StaffLeavingPerson)
async def write_handover(staff_id: UUID, data: StaffHandover, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The person who leaves. Their lead, HR and management read it."""
    return await leaving.write_handover(conn, staff, str(staff_id), data.text)


@router.put("/leaving/{staff_id}/survey", response_model=StaffLeavingPerson)
async def answer_survey(staff_id: UUID, data: StaffSurvey, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The person who leaves. Only HR reads it."""
    return await leaving.answer_survey(conn, staff, str(staff_id), data.model_dump())


@router.put("/leaving/{staff_id}/alumni", response_model=StaffLeavingPerson)
async def set_alumni(staff_id: UUID, data: StaffAlumniChoice, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The person, or HR for them: may former colleagues find them in the alumni list, and how to reach them."""
    return await leaving.set_alumni(conn, staff, str(staff_id), **data.model_dump())


@router.post("/leaving/{staff_id}/certificate", response_model=StaffLeavingPerson, status_code=status.HTTP_201_CREATED)
async def make_certificate(staff_id: UUID, data: StaffCertificateValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR only. It replaces the one that was made before."""
    return await leaving.make_certificate(conn, staff, str(staff_id), **data.model_dump())


@router.get("/leaving/{staff_id}/certificate")
async def read_certificate(staff_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The PDF, for the person, HR and management."""
    file_name, document = await leaving.certificate(conn, staff, str(staff_id))
    return Response(document, media_type="application/pdf", headers={
        "Content-Disposition": content_disposition(file_name, download=True), "Cache-Control": "private, no-store",
    })


@router.get("/news", response_model=StaffNews)
async def list_news(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What is posted for everyone, my bodies and my department. HR, management and superadmins: everything."""
    return await news.news(conn, staff)


@router.post("/news", response_model=StaffNewsPost, status_code=status.HTTP_201_CREATED)
async def post_news(data: StaffNewsCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For one of the audiences that come with the list."""
    return await news.add(conn, staff, **data.model_dump())


@router.put("/news/seen", status_code=status.HTTP_204_NO_CONTENT)
async def news_seen(data: StaffNewsSeen, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """I have read the list as it was then."""
    await news.seen(conn, staff, data.as_of)


@router.patch("/news/{post_id}", response_model=StaffNewsPost)
async def edit_news(post_id: UUID, data: StaffNewsEdit, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever wrote it. A welcome post: the new colleague and HR. HR and superadmins can also pin and unpin."""
    return await news.edit(conn, staff, str(post_id), data.model_dump(exclude_unset=True))


@router.delete("/news/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_news(post_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can edit it, HR and superadmins."""
    await news.remove(conn, staff, str(post_id))


@router.get("/calendar", response_model=StaffCalendar)
async def read_calendar(first: CalendarDay, last: CalendarDay, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What is on these days for everyone, my bodies and my department, who of them is away, the tasks that are due of me and the people I lead, and the deadlines of the calls I look after."""
    return await calendars.calendar(conn, staff, first, last)


@router.post("/calendar", response_model=StaffCalendarEntry, status_code=status.HTTP_201_CREATED)
async def add_to_calendar(data: StaffCalendarCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For one of the audiences that come with the calendar, or when I am away myself."""
    return await calendars.add(conn, staff, **data.model_dump())


@router.put("/calendar/{entry_id}", response_model=StaffCalendarEntry)
async def edit_calendar(entry_id: UUID, data: StaffCalendarValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever added it, HR and superadmins. When someone is away: that person and HR."""
    return await calendars.edit(conn, staff, str(entry_id), data.model_dump())


@router.delete("/calendar/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_calendar(entry_id: UUID, day: Optional[date] = Query(None, description="Only the one on this day, if it repeats"),
                               staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change it."""
    await calendars.remove(conn, staff, str(entry_id), day)


@router.get("/meetings", response_model=StaffMeetings)
async def list_meetings(search: Optional[str] = Query(None, max_length=100), staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The meeting notes for everyone, my bodies and my department, newest first, and what still has to be done. HR, management and superadmins: all of them."""
    return await meetings.overview(conn, staff, (search or "").strip() or None)


@router.get("/meetings/people", response_model=List[StaffMeetingReader])
async def who_can_be_there(org_id: Optional[UUID] = None, department_id: Optional[UUID] = None,
                           staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Those who can read the notes of a meeting of this body or department, or of everyone."""
    return await meetings.people(conn, staff, org_id, department_id)


@router.post("/meetings", response_model=StaffMeeting, status_code=status.HTTP_201_CREATED)
async def add_meeting(data: StaffMeetingCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For one of the places that come with the list. 409 if this meeting on the calendar has notes already."""
    return await meetings.add(conn, staff, **data.model_dump())


@router.get("/meetings/{meeting_id}", response_model=StaffMeeting)
async def read_meeting(meeting_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await meetings.meeting(conn, staff, meeting_id)


@router.put("/meetings/{meeting_id}", response_model=StaffMeeting)
async def edit_meeting(meeting_id: UUID, data: StaffMeetingEdit, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever wrote the notes, and those who can post news for the same people. 409 if someone else changed them in the meantime."""
    return await meetings.edit(conn, staff, str(meeting_id), **data.model_dump())


@router.delete("/meetings/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_meeting(meeting_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change them. The action items stay with the people who do them."""
    await meetings.remove(conn, staff, str(meeting_id))


@router.post("/meetings/{meeting_id}/items", response_model=StaffMeeting, status_code=status.HTTP_201_CREATED)
async def add_action_item(meeting_id: UUID, data: StaffItemCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change the notes, for someone who can read them. It becomes a task of that person."""
    return await meetings.add_item(conn, staff, str(meeting_id), **data.model_dump())


@router.put("/meetings/{meeting_id}/items/{task_id}", response_model=StaffMeeting)
async def edit_action_item(meeting_id: UUID, task_id: UUID, data: StaffItemValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Until it is done."""
    return await meetings.edit_item(conn, staff, str(meeting_id), str(task_id), **data.model_dump())


@router.delete("/meetings/{meeting_id}/items/{task_id}", response_model=StaffMeeting)
async def remove_action_item(meeting_id: UUID, task_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Until it is done."""
    return await meetings.remove_item(conn, staff, str(meeting_id), str(task_id))


@router.get("/projects", response_model=StaffProjects)
async def list_projects(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Those of my bodies and of all bodies together, by deadline. HR, management and superadmins: all of them."""
    return await projects.overview(conn, staff)


@router.get("/projects/people", response_model=List[StaffProjectChoice])
async def who_can_work_on_it(org_id: Optional[UUID] = None, project_id: Optional[UUID] = None,
                             staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For a new project of this body, or of all of them, or for a project that I can change."""
    return await projects.people(conn, staff, org_id, project_id)


@router.post("/projects", response_model=StaffProject, status_code=status.HTTP_201_CREATED)
async def add_project(data: StaffProjectCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For one of the places that come with the list."""
    return await projects.add(conn, staff, **data.model_dump())


@router.get("/projects/{project_id}", response_model=StaffProject)
async def read_project(project_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    return await projects.project(conn, staff, project_id)


@router.put("/projects/{project_id}", response_model=StaffProject)
async def edit_project(project_id: UUID, data: StaffProjectValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everything but how it is going. Its leads, whoever started it, and those who can start one for this body."""
    return await projects.edit(conn, staff, str(project_id), **data.model_dump())


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_project(project_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Not its leads. The tasks stay with the people who do them."""
    await projects.remove(conn, staff, str(project_id))


@router.post("/projects/{project_id}/updates", response_model=StaffProject, status_code=status.HTTP_201_CREATED)
async def update_project(project_id: UUID, data: StaffProjectUpdateCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """How it is going: whoever can change it. Needs a text when it isn't on track."""
    return await projects.update(conn, staff, str(project_id), **data.model_dump())


@router.post("/projects/{project_id}/tasks", response_model=StaffProject, status_code=status.HTTP_201_CREATED)
async def add_project_task(project_id: UUID, data: StaffItemCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change the project, for someone who works on it. It becomes a task of that person."""
    return await projects.add_task(conn, staff, str(project_id), **data.model_dump())


@router.put("/projects/{project_id}/tasks/{task_id}", response_model=StaffProject)
async def edit_project_task(project_id: UUID, task_id: UUID, data: StaffItemValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Until it is done."""
    return await projects.edit_task(conn, staff, str(project_id), str(task_id), **data.model_dump())


@router.delete("/projects/{project_id}/tasks/{task_id}", response_model=StaffProject)
async def remove_project_task(project_id: UUID, task_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Until it is done."""
    return await projects.remove_task(conn, staff, str(project_id), str(task_id))


@router.get("/links", response_model=StaffLinks)
async def list_links(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The handbook, the policies and the links for everyone, my bodies and my department. HR, management and superadmins: all of them."""
    return await links.links(conn, staff)


@router.post("/links", response_model=StaffLink, status_code=status.HTTP_201_CREATED)
async def add_link(data: StaffLinkCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """For one of the audiences that come with the list. The handbook and the policies: HR and superadmins."""
    return await links.add(conn, staff, **data.model_dump())


@router.put("/links/{link_id}", response_model=StaffLink)
async def edit_link(link_id: UUID, data: StaffLinkValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever could add it."""
    return await links.edit(conn, staff, str(link_id), data.model_dump())


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_link(link_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever could add it."""
    await links.remove(conn, staff, str(link_id))


@router.get("/fundraising", response_model=StaffFunding)
async def list_funding_calls(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The calls for proposals of my bodies, and who can look after them. HR, management and superadmins: of every body."""
    return await funding.overview(conn, staff)


@router.post("/fundraising", response_model=StaffFundingCall, status_code=status.HTTP_201_CREATED)
async def add_funding_call(data: StaffFundingCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone, for a body they work for."""
    return await funding.add(conn, staff, **data.model_dump())


@router.put("/fundraising/{call_id}", response_model=StaffFundingCall)
async def edit_funding_call(call_id: UUID, data: StaffFundingValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everything but the stage. Its focal points, whoever added it, the body's admins, editors and leads, HR, management and superadmins."""
    return await funding.edit(conn, staff, str(call_id), **data.model_dump())


@router.put("/fundraising/{call_id}/stage", response_model=StaffFundingCall)
async def set_funding_stage(call_id: UUID, data: StaffFundingStage, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change it."""
    return await funding.set_stage(conn, staff, str(call_id), data.stage)


@router.delete("/fundraising/{call_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_funding_call(call_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever can change it."""
    await funding.remove(conn, staff, str(call_id))


@router.get("/board", response_model=StaffBoardRoom)
async def read_board_room(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Only for the members of the board, whatever their role is."""
    return await board.room(conn, staff)


@router.post("/board", response_model=StaffBoardItem, status_code=status.HTTP_201_CREATED)
async def add_to_board_room(data: StaffBoardCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The members who keep the papers."""
    return await board.add(conn, staff, **data.model_dump())


@router.put("/board/seen", status_code=status.HTTP_204_NO_CONTENT)
async def board_room_seen(data: StaffNewsSeen, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """I have read the list as it was then."""
    await board.seen(conn, staff, data.as_of)


@router.put("/board/{item_id}", response_model=StaffBoardItem)
async def edit_board_item(item_id: UUID, data: StaffBoardValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The members who keep the papers. What kind of thing it is stays the same."""
    return await board.edit(conn, staff, str(item_id), data.model_dump())


@router.delete("/board/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_board_item(item_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The members who keep the papers."""
    await board.remove(conn, staff, str(item_id))


@router.get("/polls", response_model=StaffPolls)
async def list_polls(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The open polls that ask me. HR and management: every poll."""
    return await polls.polls(conn, staff)


@router.post("/polls", response_model=StaffPoll, status_code=status.HTTP_201_CREATED)
async def start_poll(data: StaffPollCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and management."""
    return await polls.add(conn, staff, **data.model_dump())


@router.post("/polls/{poll_id}/answers", status_code=status.HTTP_204_NO_CONTENT)
async def answer_poll(poll_id: UUID, data: StaffPollAnswers, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Whoever is asked, once."""
    await polls.answer(conn, staff, str(poll_id), data.answers)


@router.get("/polls/{poll_id}/results", response_model=StaffPollResults)
async def poll_results(poll_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and management. Of an anonymous poll only once it is closed, if enough people have answered."""
    return await polls.results(conn, staff, str(poll_id))


@router.post("/polls/{poll_id}/close", response_model=StaffPoll)
async def close_poll(poll_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and management, before its last day. It never opens again."""
    return await polls.close(conn, staff, str(poll_id))


@router.delete("/polls/{poll_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_poll(poll_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and management. The answers go with it."""
    await polls.remove(conn, staff, str(poll_id))


@router.get("/learning", response_model=StaffLearning)
async def list_learning(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """My learning goals, courses and what I have finished. A lead also sees their people, HR and management everyone."""
    return await learning.learning(conn, staff)


@router.post("/learning", response_model=StaffLearning, status_code=status.HTTP_201_CREATED)
async def add_learning(data: StaffLearningCreate, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Something I have finished myself: a learning goal, a course, or a training of my own."""
    await learning.add(conn, staff, **data.model_dump())
    return await learning.learning(conn, staff)


@router.put("/learning/{record_id}", response_model=StaffLearning)
async def edit_learning(record_id: UUID, data: StaffLearningValues, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Only my own. The name of a goal or a course stays as it was."""
    await learning.edit(conn, staff, str(record_id), **data.model_dump())
    return await learning.learning(conn, staff)


@router.delete("/learning/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_learning(record_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Only my own."""
    await learning.remove(conn, staff, str(record_id))


@router.get("/import", response_model=List[StaffImportList])
async def what_can_be_imported(staff: service.Staff = Depends(require_staff)):
    """The lists from before VOCHE that I can bring in, and the columns they can have."""
    return imports.what_can_be_imported(staff)


@router.post("/import/check", response_model=StaffImportOutcome)
async def check_import(data: StaffImport, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What importing these lists would do, row by row. Nothing is saved. The fundraising list: whoever can change all its calls. The others: HR."""
    return await imports.run(conn, staff, org_id=str(data.org_id), texts=data.lists)


@router.post("/import", response_model=StaffImportOutcome)
async def import_lists(data: StaffImportSave, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Import them. 409 if it would do something else than the check said."""
    return await imports.run(conn, staff, org_id=str(data.org_id), texts=data.lists, fingerprint=data.fingerprint)


@router.get("/emails", response_model=StaffEmails)
async def my_emails(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Which emails I get."""
    return await emails.choice(conn, staff)


@router.put("/emails", response_model=StaffEmails)
async def choose_emails(data: StaffEmailChoice, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone with a staff login, for themselves."""
    return await emails.choose(conn, staff, how_often=data.how_often, topics=data.topics)


@router.post("/emails/test", status_code=status.HTTP_204_NO_CONTENT)
async def send_test_email(staff: service.Staff = Depends(require_staff)):
    """Superadmins only, to themselves. 502 says why it didn't work."""
    await emails.send_test(staff)


@router.get("/dashboard", response_model=StaffDashboard)
async def dashboard(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """HR and management only: how everyone is doing, who joins and leaves, and who hasn't checked in."""
    return await dashboards.dashboard(conn, staff)


@router.get("/dashboard/export")
async def export_dashboard(what: Literal["people", "tasks", "projects"], org_id: Optional[UUID] = Query(None, description="Only this body"),
                           staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The same as a CSV file, one row for each person, task or project. It is recorded in the audit log."""
    text = await dashboards.export(conn, staff, what, str(org_id) if org_id else None)
    file_name = f"voche-staff-{what}-{datetime.now(timezone.utc):%Y-%m-%d}.csv"
    return Response("\ufeff" + text, media_type="text/csv; charset=utf-8", headers={  # so that spreadsheets read accents correctly
        "Content-Disposition": content_disposition(file_name, download=True), "Cache-Control": "private, no-store",
    })
