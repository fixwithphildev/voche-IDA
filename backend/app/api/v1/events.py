"""
Events & Webinars API Routes.

Routes MUST NOT interact with the database directly.
They validate input, call model functions, and return schema responses.
"""

from datetime import date
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status as http_status
from app.core.errors import ApprovalError
from app.core.roles import is_security

from app.api.dependencies.connections import get_connection
from app.services.audit_service import AuditService
from app.api.middleware.auth_middleware import auth_middleware, auth_middleware_optional, member_middleware
from app.models.event_model import EventModel, can_join_event, can_view_event
from app.models.resource_model import ResourceModel
from app.schemas.events import (
    EventCancelRequest,
    EventChangeResponse,
    EventDetailResponse,
    EventFields,
    EventListResponse,
    EventStatus,
    EventSubmissionListResponse,
    EventSubmissionResponse,
    EventSuggestionRequest,
    EventType,
    PendingEventListResponse,
    RecordingRequest,
    RecordingResponse,
    RegisteredPeopleResponse,
    RegistrationActionResponse,
    SlidesResponse,
    UserEventListResponse,
    check_full_link,
)
from app.schemas.resources import ApprovalDecisionRequest, ApprovalDecisionResponse
from app.services.approval_service import decide_event, tell_event_suggested
from app.services.community_share_service import shows_share_button
from app.services.community_space_service import Access
from app.services.event_calendar_service import (
    add_start_times, calendar_file, calendar_key, end_of_day, file_name, key_opens, last_day_to_register,
)
from app.services.event_change_service import cancel_event, change_event
from app.services.event_recording_service import remove_recording, remove_slides, set_recording, set_slides
from app.services.item_access import access_for, access_to_item, appears_at_once, in_community, moderating
from app.services.storage_service import content_disposition

router = APIRouter(prefix="/events", tags=["Events"])


def _refused(e: ApprovalError) -> HTTPException:
    return HTTPException(
        status_code=e.status_code,
        detail={"success": False, "error": {"code": e.code, "message": e.message}},
    )


async def _shown(conn, event_id: UUID, user: Optional[dict]) -> Tuple[Dict[str, Any], Access]:
    """The event, and what this person may do with it. 404 when they may not see it."""
    event = await EventModel(conn).get_event_details(str(event_id), user_id=user["id"] if user else None)
    access = await access_to_item(conn, user, "event", event_id, event["community_id"]) if event else None
    if not event or not can_view_event(event, user, access):
        raise _refused(ApprovalError(404, "NOT_FOUND", "Event not found"))
    return event, access


# ─── 1. List Events (Public, optional auth for registration_status) ─────────

@router.get("/", response_model=EventListResponse)
async def list_events(
    page: Optional[int] = Query(None, ge=1, description="Page number"),
    limit: Optional[int] = Query(None, ge=1, le=100, description="Items per page"),
    type: Optional[EventType] = Query(None, description="Filter by event type"),
    date_from: Optional[date] = Query(None, description="Filter events from this date"),
    date_to: Optional[date] = Query(None, description="Filter events up to this date"),
    location: Optional[str] = Query(None, description="Filter by location (partial match)"),
    organizer: Optional[str] = Query(None, description="Filter by organizer (partial match)"),
    status: Optional[EventStatus] = Query(None, description="Filter by event status"),
    community_id: Optional[UUID] = Query(None, description="The events of this community, for the people who can read it"),
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """The events for all of VOCHE, or those of one community. Public endpoint with optional auth."""
    if not await access_for(conn, current_user, community_id):
        raise _refused(ApprovalError(404, "NOT_FOUND", "Community not found"))
    model = EventModel(conn)
    user_id = current_user["id"] if current_user else None

    result = await model.list_events(
        page=page,
        limit=limit,
        event_type=type.value if type else None,
        date_from=date_from,
        date_to=date_to,
        location=location,
        organizer=organizer,
        status=status.value if status else None,
        user_id=user_id,
        community_id=community_id,
    )
    await add_start_times(conn, result["data"])
    return result


# ─── 1b. Suggest an event (Auth required) ────────────────────────────────────

@router.post("/", response_model=EventSubmissionResponse, status_code=http_status.HTTP_201_CREATED)
async def suggest_event(
    request: EventSuggestionRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Suggest an event, for all of VOCHE or for one community. It waits for approval, except when it comes from an admin,
    or in a community from one of its moderators."""
    try:
        at_once = await appears_at_once(conn, current_user, "event", request.community_id)
    except ApprovalError as e:
        raise _refused(e)
    if request.recording_link and not at_once:
        raise HTTPException(status_code=403, detail="Only admins can add an event with a recording")
    deadline = await end_of_day(conn, request.last_day_to_register, request.timezone)
    async with conn.transaction():
        event = await EventModel(conn).create_event(
            created_by=current_user["id"],
            payload={**request.model_dump(), "registration_deadline": deadline},
            approval_status="approved" if at_once else "pending",
            community_id=request.community_id,
        )
        if event["recording_link"]:
            await ResourceModel(conn).save_event_part(event, "recording", str(current_user["id"]), url=event["recording_link"])
    if not at_once:
        await tell_event_suggested(conn, event)
    else:
        await AuditService(conn).log_action(
            str(current_user["id"]), "event.published", "event", str(event["event_id"]),
            {"title": event["title"], **in_community(event)},
        )
    return event


@router.get("/my-suggestions", response_model=EventSubmissionListResponse)
async def my_suggestions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Events I suggested, with their approval status (and the reason if rejected)."""
    return await EventModel(conn).list_by_creator(current_user["id"], page=page, limit=limit)


@router.get("/pending", response_model=PendingEventListResponse)
async def pending_events(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    community_id: Optional[UUID] = Query(None, description="Only those of this community"),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Suggested events waiting for approval, oldest first. All of them for the VOCHE Team; those of one community also
    for its moderators."""
    try:
        await moderating(conn, current_user, community_id)
    except ApprovalError as e:
        raise _refused(e)
    pending = await EventModel(conn).list_pending(page=page, limit=limit, community_id=community_id)
    for event in pending["data"]:
        event["last_day_to_register"] = await last_day_to_register(conn, event)
    if not is_security(current_user):  # moderators only see the name, like on a post
        for event in pending["data"]:
            event.update(suggester_email=None, suggester_type=None)
    return pending


@router.patch("/{event_id}/approval", response_model=ApprovalDecisionResponse)
async def decide_on_event(
    event_id: UUID,
    request: ApprovalDecisionRequest,
    conn=Depends(get_connection),
    moderator: dict = Depends(auth_middleware),
):
    """Approve or reject a suggested event: the VOCHE Team, or the moderators of its community. The person who
    suggested it gets a notification and an email."""
    try:
        result = await decide_event(conn, str(event_id), moderator, request.decision, request.reason)
    except ApprovalError as e:
        raise _refused(e)
    return {"success": True, **result}


@router.put("/{event_id}", response_model=EventChangeResponse)
async def correct_event(
    event_id: UUID,
    request: EventFields,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Correct a published event: the VOCHE Team, or the moderators of its community. Everyone who registered gets a
    notification when the date, the time, the place or the link to join changes."""
    try:
        return await change_event(conn, str(event_id), member, request.sent())
    except ApprovalError as e:
        raise _refused(e)


@router.post("/{event_id}/cancel", response_model=EventChangeResponse)
async def call_off_event(
    event_id: UUID,
    request: EventCancelRequest,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Cancel an event: the VOCHE Team, or the moderators of its community. It stays on VOCHE, marked as cancelled, and
    everyone who registered gets a notification."""
    try:
        return await cancel_event(conn, str(event_id), member, request.reason)
    except ApprovalError as e:
        raise _refused(e)


@router.put("/{event_id}/recording", response_model=RecordingResponse)
async def add_recording(
    event_id: UUID,
    request: RecordingRequest,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Add or correct the link to an event's recording: the VOCHE Team, or the moderators of its community. The first
    time, everyone who registered gets a notification."""
    try:
        return await set_recording(conn, str(event_id), member, request.link)
    except ApprovalError as e:
        raise _refused(e)


@router.delete("/{event_id}/recording", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_recording(
    event_id: UUID,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Take the link to the recording away: the VOCHE Team, or the moderators of its community."""
    try:
        await remove_recording(conn, str(event_id), member)
    except ApprovalError as e:
        raise _refused(e)


@router.put("/{event_id}/slides", response_model=SlidesResponse)
async def add_slides(
    event_id: UUID,
    link: Optional[str] = Form(None, max_length=500),
    file: Optional[UploadFile] = File(None, description="PDF (5 MB)"),
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Add or replace the slides of an event, a PDF or a link: the VOCHE Team, or the moderators of its community. The
    first time, everyone who registered gets a notification."""
    file = file if file and file.filename else None
    link = (link or "").strip() or None
    if bool(file) == bool(link):
        raise HTTPException(status_code=422, detail="Add a PDF or a link.")
    try:
        link = check_full_link(link, "The slides need") if link else None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        return await set_slides(conn, str(event_id), member, link, file)
    except ApprovalError as e:
        raise _refused(e)


@router.delete("/{event_id}/slides", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_slides(
    event_id: UUID,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """Take the slides away: the VOCHE Team, or the moderators of its community."""
    try:
        await remove_slides(conn, str(event_id), member)
    except ApprovalError as e:
        raise _refused(e)


@router.get("/{event_id}/registrations", response_model=RegisteredPeopleResponse)
async def people_who_registered(
    event_id: UUID,
    conn=Depends(get_connection),
    member: dict = Depends(auth_middleware),
):
    """The names of the people who registered, only for those who run the event: the VOCHE Team, or the moderators of
    its community. Not for whoever suggested it."""
    try:
        event, _ = await _shown(conn, event_id, member)
        await moderating(conn, member, event["community_id"], "Event")
    except ApprovalError as e:
        raise _refused(e)
    return {"data": await EventModel(conn).registered_people(str(event_id))}


# ─── 2. Get Event Details (Public, optional auth for registration_status) ───

@router.get("/{event_id}", response_model=EventDetailResponse)
async def get_event_details(
    event_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Get full details for a single event. An approved one is public, or for the people who can read its community or
    one it was shared with.
    A pending one only shows to the person who suggested it and to those who approve it."""
    event, access = await _shown(conn, event_id, current_user)
    await add_start_times(conn, [event])
    event["is_online"] = bool(event["virtual_link"])
    event["last_day_to_register"] = await last_day_to_register(conn, event)
    event["slides"] = await ResourceModel(conn).get_event_part(event_id, "slides")
    if not can_join_event(event, current_user, access):
        event["virtual_link"] = None
    event["can_change"] = access.can_moderate
    event["can_share"] = await shows_share_button(conn, current_user, "event", event_id, access)
    event["calendar_key"] = calendar_key(event_id) if event["community_id"] else None
    return event


@router.get("/{event_id}/calendar.ics", response_class=Response)
async def event_for_a_calendar(
    event_id: UUID,
    key: Optional[str] = Query(None, max_length=500, description="The calendar_key of an event of a community"),
    conn=Depends(get_connection),
):
    """A published event as a calendar file. Public, because phones and calendar programs open it without a sign-in."""
    event = await EventModel(conn).get_event_details(str(event_id))
    if event and event["community_id"] and not key_opens(key, event_id):
        event = None
    if event:
        await add_start_times(conn, [event])
    if not event or event["approval_status"] != "approved" or event["status"] == "cancelled" or not event["starts_at"]:
        raise HTTPException(status_code=404, detail="Event not found")
    # "inline", or an iPhone saves a file instead of asking to add the event
    return Response(calendar_file(event), media_type="text/calendar; charset=utf-8", headers={
        "Content-Disposition": content_disposition(file_name(event), download=False),
        "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff",
    })


# ─── 3. Register for Event (Auth required) ──────────────────────────────────

@router.post("/{event_id}/register", response_model=RegistrationActionResponse)
async def register_for_event(
    event_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Register the authenticated user for an event."""
    await _shown(conn, event_id, current_user)
    model = EventModel(conn)
    try:
        result = await model.register_for_event(
            event_id=str(event_id),
            user_id=current_user["id"],
        )
        return result
    except ValueError as e:
        error_msg = str(e)
        # Map specific errors to appropriate HTTP status codes
        if "not found" in error_msg.lower():
            raise HTTPException(status_code=404, detail=error_msg)
        elif "already registered" in error_msg.lower():
            raise HTTPException(status_code=409, detail=error_msg)
        elif "full" in error_msg.lower():
            raise HTTPException(status_code=409, detail=error_msg)
        elif "deadline" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        elif "cancelled" in error_msg.lower() or "completed" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        else:
            raise HTTPException(status_code=400, detail=error_msg)


# ─── 4. Cancel Registration (Auth required) ─────────────────────────────────

@router.delete("/{event_id}/register", response_model=RegistrationActionResponse)
async def cancel_registration(
    event_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Cancel the authenticated user's registration for an event."""
    model = EventModel(conn)
    try:
        result = await model.cancel_registration(
            event_id=str(event_id),
            user_id=current_user["id"],
        )
        return result
    except ValueError as e:
        error_msg = str(e)
        if "no registration" in error_msg.lower():
            raise HTTPException(status_code=404, detail=error_msg)
        elif "already cancelled" in error_msg.lower():
            raise HTTPException(status_code=400, detail=error_msg)
        else:
            raise HTTPException(status_code=400, detail=error_msg)


# ─── 5. My Events (Auth required, mounted under /users) ─────────────────────

user_events_router = APIRouter(prefix="/users", tags=["Events"])


@user_events_router.get("/me/events", response_model=UserEventListResponse)
async def get_my_events(
    page: Optional[int] = Query(None, ge=1, description="Page number"),
    limit: Optional[int] = Query(None, ge=1, le=100, description="Items per page"),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Get all events the authenticated user is registered for."""
    model = EventModel(conn)
    result = await model.get_user_events(
        user_id=current_user["id"],
        page=page,
        limit=limit,
    )
    return result
