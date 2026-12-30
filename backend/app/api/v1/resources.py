from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from app.core.errors import ApprovalError
from app.core.roles import is_security

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware, auth_middleware_optional, member_middleware
from app.models.resource_model import ResourceModel, can_view_resource
from app.schemas.files import PrivateFileLink
from app.schemas.resources import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    PendingResourceListResponse,
    ResourceListResponse,
    ResourceDetailsResponse,
    ResourceSubmissionListResponse,
    ResourceSubmissionResponse,
    SubmissionAccessResponse,
    TakeOutRequest,
    CreateRatingRequest,
    ProgressUpdateRequest,
    ProgressResponse,
    ResourceSortOption,
    ResourceType,
    ResourceRatingResponse
)
from app.services.storage_service import private_link
from app.services.audit_service import AuditService
from app.services.approval_service import (
    decide_resource,
    delete_resource_file,
    resource_submission_access,
    store_resource_file,
    submitter_organization,
    tell_resource_submitted,
)
from app.services.community_share_service import shows_share_button
from app.services.community_space_service import Access
from app.services.item_access import access_for, access_to_item, appears_at_once, in_community, moderating
from app.services.resource_change_service import buttons, change_resource, put_back, take_out

router = APIRouter(prefix="/resources", tags=["Resources"])


async def _log_review_access(conn, user: Optional[dict], info: Dict[str, Any], resource_id: UUID) -> None:
    """Opening the file of a resource still waiting for review is recorded for the VOCHE Team."""
    if info["approval_status"] != "approved":
        await AuditService(conn).log_team_file_access(
            user, "resource_file", "resource", str(resource_id), owner_id=info["submitted_by"],
        )

_NOT_FOUND = {
    "success": False,
    "error": {"code": "NOT_FOUND", "message": "Resource not found"},
}


def _refused(e: ApprovalError) -> HTTPException:
    return HTTPException(
        status_code=e.status_code,
        detail={"success": False, "error": {"code": e.code, "message": e.message}},
    )


async def _shown(conn, resource_id: UUID, user: Optional[dict]) -> Tuple[Dict[str, Any], Access]:
    """What is stored about the resource, and what this person may do with it. 404 when they may not see it."""
    info = await ResourceModel(conn).get_file_info(str(resource_id))
    access = await access_to_item(conn, user, "resource", resource_id, info["community_id"]) if info else None
    if info and not access and info["event_id"]:  # whoever can open an event can open its recording and slides
        access = await access_to_item(conn, user, "event", info["event_id"], info["community_id"])
    if not info or not can_view_resource(info, user, access):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return info, access


async def _file_link(info: Dict[str, Any], resource_id: UUID, download: bool) -> Dict[str, Any]:
    """An expiring link to the uploaded file. Check who is asking before calling this."""
    link = await private_link(
        info["file_key"],
        file_name=info["file_name"] or f"resource-{resource_id}",
        content_type=info["file_type"] or "application/octet-stream",
        download=download,
    )
    if link is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return asdict(link)


@router.get("/", response_model=ResourceListResponse)
async def list_resources(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    type: Optional[ResourceType] = Query(None, description="Filter by resource type"),
    category: Optional[str] = Query(None, description="Filter by category"),
    language: Optional[str] = Query(None, description="Filter by language"),
    featured: Optional[bool] = Query(None, description="Filter by featured status"),
    disease_area: Optional[str] = Query(None, max_length=100, description="Filter by disease area"),
    search: Optional[str] = Query(None, description="Search resources by title, topic, or description"),
    sort: ResourceSortOption = Query(
        ResourceSortOption.newest, description="Sort resources"
    ),
    community_id: Optional[UUID] = Query(None, description="The resources of this community, for the people who can read it"),
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """The approved resources for all of VOCHE, or those of one community. Public endpoint with optional auth."""
    if not await access_for(conn, current_user, community_id):
        raise _refused(ApprovalError(404, "NOT_FOUND", "Community not found"))
    model = ResourceModel(conn)
    result = await model.list_resources(
        page=page,
        limit=limit,
        resource_type=type.value if type else None,
        category=category,
        language=language,
        featured=featured,
        disease_area=disease_area,
        search=search,
        sort=sort.value,
        community_id=community_id,
    )
    return result


# ======================================================================
# Submissions (these fixed paths come before /{resource_id})
# ======================================================================
@router.get("/can-submit", response_model=SubmissionAccessResponse)
async def can_submit(
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Whether the current user may share resources, and if not, why."""
    allowed, reason = await resource_submission_access(conn, current_user)
    return {"can_submit": allowed, "reason": reason}


def resource_fields(
    title: str = Form(..., min_length=5, max_length=500),
    description: str = Form(..., min_length=20, max_length=5000),
    type: ResourceType = Form(...),
    category: str = Form(..., min_length=2, max_length=100),
    language: str = Form("en", min_length=2, max_length=10),
    url: Optional[str] = Form(None, max_length=500, description="A link, e.g. YouTube or Vimeo for long videos"),
    tags: Optional[str] = Form(None, max_length=500, description="Comma-separated"),
    disease_area: Optional[str] = Form(None, max_length=100),
    version_note: Optional[str] = Form(None, max_length=300, description="E.g. Second edition, June 2026"),
) -> Dict[str, Any]:
    """What someone fills in about a resource, to share it or to correct it."""
    fields = {
        "title": title.strip(),
        "description": description.strip(),
        "type": type.value,
        "category": category.strip(),
        "language": language.strip().lower(),
        "url": (url or "").strip() or None,
        "tags": _parse_tags(tags),
        "disease_area": (disease_area or "").strip() or None,
        "version_note": (version_note or "").strip() or None,
    }
    if fields["url"] and not fields["url"].lower().startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="The link must start with https://")
    if len(fields["title"]) < 5 or len(fields["description"]) < 20:
        raise HTTPException(status_code=422, detail="Add a title (5+ characters) and a description (20+ characters).")
    return fields


@router.post("/submit", response_model=ResourceSubmissionResponse, status_code=status.HTTP_201_CREATED)
async def submit_resource(
    fields: Dict[str, Any] = Depends(resource_fields),
    author: Optional[str] = Form(None, max_length=255),
    duration: Optional[str] = Form(None, max_length=50),
    requires_auth: bool = Form(False),
    community_id: Optional[UUID] = Form(None, description="Only for the people who can read this community"),
    file: Optional[UploadFile] = File(None, description="PDF (5 MB) or MP4/WebM video (20 MB)"),
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Share an educational resource: a file, a link, or both.

    For all of VOCHE: verified HCPs and approved organization members, and an admin approves it.
    For a community: its members, and its moderators approve it. Admins' and moderators' own are published straight away.
    """
    if not community_id:
        allowed, reason = await resource_submission_access(conn, current_user)
        if not allowed:
            raise HTTPException(status_code=403, detail=reason)
    try:
        at_once = await appears_at_once(conn, current_user, "resource", community_id)
    except ApprovalError as e:
        raise _refused(e)

    has_file = file is not None and bool(file.filename)
    if not has_file and not fields["url"]:
        raise HTTPException(status_code=422, detail="Add a file or a link.")

    payload = {
        **fields,
        "author": (author or "").strip() or await conn.fetchval(
            "SELECT COALESCE(display_name, TRIM(CONCAT(first_name, ' ', last_name))) FROM users WHERE id = $1",
            current_user["id"],
        ),
        "duration": (duration or "").strip() or None,
        "requires_auth": requires_auth,
    }
    file_info = await store_resource_file(file, fields["type"]) if has_file else None
    try:
        resource = await ResourceModel(conn).create_submission(
            submitted_by=current_user["id"],
            payload=payload,
            approval_status="approved" if at_once else "pending",
            organization_id=await submitter_organization(conn, current_user["id"]),
            file_info=file_info,
            community_id=community_id,
        )
    except Exception:
        await delete_resource_file((file_info or {}).get("file_key"))
        raise
    if not at_once:
        await tell_resource_submitted(conn, resource)
    else:
        await AuditService(conn).log_action(
            str(current_user["id"]), "resource.published", "resource", str(resource["resource_id"]),
            {"title": resource["title"], **in_community(resource)},
        )
    return resource


@router.get("/mine", response_model=ResourceSubmissionListResponse)
async def my_submissions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Resources I submitted, with their approval status (and the reason if rejected)."""
    return await ResourceModel(conn).list_by_submitter(current_user["id"], page=page, limit=limit)


@router.get("/pending", response_model=PendingResourceListResponse)
async def pending_resources(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    community_id: Optional[UUID] = Query(None, description="Only those of this community"),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Resources waiting for approval, oldest first. All of them for the VOCHE Team; those of one community also for its
    moderators."""
    return await _for_moderators(conn, current_user, ResourceModel(conn).list_pending, page, limit, community_id)


@router.get("/taken-out", response_model=PendingResourceListResponse)
async def taken_out_resources(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    community_id: Optional[UUID] = Query(None, description="Those of this community. Without it: those for all of VOCHE"),
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Resources that a moderator took out, the last one first. For those who can put them back."""
    return await _for_moderators(conn, current_user, ResourceModel(conn).list_taken_out, page, limit, community_id)


async def _for_moderators(conn, user: dict, list_them, page: int, limit: int, community_id: Optional[UUID]) -> Dict[str, Any]:
    try:
        await moderating(conn, user, community_id)
    except ApprovalError as e:
        raise _refused(e)
    found = await list_them(page=page, limit=limit, community_id=community_id)
    if not is_security(user):  # moderators only see the name, like on a post
        for resource in found["data"]:
            resource.update(submitter_email=None, submitter_type=None)
    return found


# ======================================================================
# A single resource
# ======================================================================
@router.get("/{resource_id}", response_model=ResourceDetailsResponse)
async def get_resource(
    resource_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """A resource with ratings, reviews and related resources.

    An approved one is public, or for the people who can read its community or one it was shared with. Pending or rejected
    ones only show to their submitter and to those who approve them.
    """
    _, access = await _shown(conn, resource_id, current_user)
    resource = await ResourceModel(conn).get_resource_details(str(resource_id))
    if access.is_shared:  # the rest of what is in its community stays there
        resource.update(reviews=[], related_resources=[])
    return {
        **resource, "can_rate": access.can_write or not access.is_space,
        "can_share": await shows_share_button(conn, current_user, "resource", resource_id, access),
        **await buttons(conn, resource, current_user, access),
    }


@router.put("/{resource_id}", response_model=ResourceSubmissionResponse)
async def correct_resource(
    resource_id: UUID,
    fields: Dict[str, Any] = Depends(resource_fields),
    file: Optional[UploadFile] = File(None, description="Replaces the file it has"),
    keep_file: bool = Form(True, description="Without a new file: keep the one it has"),
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Correct a resource or replace its file. For those who approve it, at once. For whoever shared it, it waits for
    approval again."""
    try:
        return await change_resource(conn, str(resource_id), current_user, fields, file if file and file.filename else None, keep_file)
    except ApprovalError as e:
        raise _refused(e)


@router.post("/{resource_id}/take-out", status_code=status.HTTP_204_NO_CONTENT)
async def take_resource_out(
    resource_id: UUID,
    request: TakeOutRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Nobody else sees it any more: by whoever shared it, or with a reason by those who approve it."""
    try:
        await take_out(conn, str(resource_id), current_user, request.reason)
    except ApprovalError as e:
        raise _refused(e)


@router.post("/{resource_id}/put-back", status_code=status.HTTP_204_NO_CONTENT)
async def put_resource_back(
    resource_id: UUID,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Publish what was taken out again: those who approve it, but not when whoever shared it took it out."""
    try:
        await put_back(conn, str(resource_id), current_user)
    except ApprovalError as e:
        raise _refused(e)


@router.get("/{resource_id}/download")
async def download_resource(
    resource_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """Where to get the resource: a short-lived link to its uploaded file, or its web link. Counts the download."""
    info, _ = await _shown(conn, resource_id, current_user)
    if info["requires_auth"] and not current_user:
        raise HTTPException(status_code=401, detail="Authentication required to download this resource")

    link = await _file_link(info, resource_id, download=True) if info["file_key"] else None
    if info["approval_status"] == "approved":
        await ResourceModel(conn).count_download(str(resource_id))
    elif link and current_user:
        await _log_review_access(conn, current_user, info, resource_id)

    if link:
        return {
            "success": True,
            "has_file": True,
            "download_url": link["url"],
            "expires_at": link["expires_at"],
            "file_name": info["file_name"],
            "file_type": info["file_type"],
        }
    return {"success": True, "has_file": False, "download_url": info["url"]}


@router.get("/{resource_id}/file", response_model=PrivateFileLink)
async def get_resource_file(
    resource_id: UUID,
    conn=Depends(get_connection),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
):
    """A link to the uploaded file, to view or play it, that works for a few minutes.
    For the same people as the resource."""
    info, _ = await _shown(conn, resource_id, current_user)
    if not info["file_key"]:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    if info["requires_auth"] and not current_user:
        raise HTTPException(status_code=401, detail="Authentication required to download this resource")

    link = await _file_link(info, resource_id, download=False)
    if current_user:
        await _log_review_access(conn, current_user, info, resource_id)
    return link


@router.patch("/{resource_id}/approval", response_model=ApprovalDecisionResponse)
async def decide_on_resource(
    resource_id: UUID,
    request: ApprovalDecisionRequest,
    conn=Depends(get_connection),
    moderator: dict = Depends(auth_middleware),
):
    """Approve or reject a pending resource: the VOCHE Team, or the moderators of its community. The submitter gets a
    notification and an email."""
    try:
        result = await decide_resource(conn, str(resource_id), moderator, request.decision, request.reason)
    except ApprovalError as e:
        raise _refused(e)
    return {"success": True, **result}


@router.post("/{resource_id}/rating", status_code=status.HTTP_201_CREATED)
async def create_rating(
    resource_id: UUID,
    request: CreateRatingRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(member_middleware),
):
    """Rate a resource. In a community, for those who can write in it."""
    _, access = await _shown(conn, resource_id, current_user)
    if not access.can_write:
        raise _refused(ApprovalError(403, "MEMBERS_ONLY", access.why_not("rate its resources")))
    model = ResourceModel(conn)
    try:
        payload = request.model_dump()
        result = await model.create_or_update_rating(
            resource_id=str(resource_id),
            user_id=current_user["id"],
            payload=payload,
        )
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(
            status_code=404,  # Return 404 for resource not found, could be 400 depending on exact issue
            detail={
                "success": False,
                "error": {
                    "code": "NOT_FOUND",
                    "message": str(e),
                },
            },
        )


@router.patch("/{resource_id}/progress", response_model=ProgressResponse)
async def update_progress(
    resource_id: UUID,
    request: ProgressUpdateRequest,
    conn=Depends(get_connection),
    current_user: dict = Depends(auth_middleware),
):
    """Update progress for a resource (e.g., video or course). Auth required."""
    await _shown(conn, resource_id, current_user)
    model = ResourceModel(conn)
    try:
        payload = request.model_dump()
        result = await model.update_progress(
            resource_id=str(resource_id),
            user_id=current_user["id"],
            payload=payload,
        )
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "error": {
                    "code": "NOT_FOUND",
                    "message": str(e),
                },
            },
        )


def _parse_tags(raw: Optional[str]) -> List[str]:
    tags = [t.strip().lstrip("#")[:50] for t in (raw or "").split(",")]
    return list(dict.fromkeys(t for t in tags if t))[:10]
