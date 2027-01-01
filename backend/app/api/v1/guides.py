"""Guides: the directory, each guide's page, and what admins write."""
from typing import List, Optional
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.admin_middleware import admin_required
from app.api.middleware.auth_middleware import auth_middleware_optional
from app.core.roles import is_admin
from app.models.guide_model import GuideModel
from app.models.topic_model import TopicModel
from app.schemas.blocks import Audience, Language
from app.schemas.guides import GuideCard, GuideCreate, GuideDetail, GuideRow, GuideStatus, GuideUpdate, Reviewer
from app.schemas.notification import NotificationType
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService
from app.services.ordering import viewer_of

router = APIRouter(prefix="/guides", tags=["Guides"])

_NOT_FOUND = "Guide not found"
_SLUG_TAKEN = "Another guide already uses this address"
_CHANGED = "Someone else changed this guide while you were writing"
_BAD_REVIEWER = "Every reviewer must be a verified health worker"


@router.get("", response_model=List[GuideCard])
async def list_guides(
    topic_id: Optional[UUID] = None,
    q: Optional[str] = Query(None, max_length=200, description="Words in the title or text"),
    status_filter: Optional[GuideStatus] = Query(None, alias="status", description="Admins only"),
    place: Optional[str] = Query(None, max_length=20, description="A place code, such as KE or EAST_AFRICA"),
    language: Optional[Language] = None,
    audience: Optional[Audience] = None,
    current_user: Optional[dict] = Depends(auth_middleware_optional),
    conn=Depends(get_connection),
):
    """Published guides, those that fit the reader first. Admins can ask for drafts or archived ones."""
    viewer = await viewer_of(conn, current_user, place, language, audience)
    shown = status_filter if status_filter and is_admin(current_user) else "published"
    return await GuideModel(conn).listed(viewer, shown, topic_id, (q or "").strip() or None)


@router.get("/admin/all", response_model=List[GuideRow])
async def list_all_guides(admin: dict = Depends(admin_required), conn=Depends(get_connection)):
    """Every guide, also drafts and archived ones, the last changed first."""
    return await GuideModel(conn).all_rows()


@router.get("/admin/reviewers", response_model=List[Reviewer])
async def find_reviewers(
    q: Optional[str] = Query(None, max_length=100, description="Words in the name"),
    admin: dict = Depends(admin_required), conn=Depends(get_connection),
):
    """The verified health workers who can be named as reviewers."""
    return await GuideModel(conn).possible_reviewers((q or "").strip())


@router.get("/{slug}", response_model=GuideDetail)
async def get_guide(
    slug: str,
    current_user: Optional[dict] = Depends(auth_middleware_optional),
    conn=Depends(get_connection),
):
    guide = await GuideModel(conn).detail(slug=slug, include_unpublished=is_admin(current_user))
    if not guide:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return guide


async def _save_links(conn, guide_id, body, fields) -> None:
    """Reviewers and topics, for the fields that were sent. Call inside the guide's transaction."""
    if "reviewer_ids" in fields:
        await GuideModel(conn).set_reviewers(guide_id, body.reviewer_ids)
    if "topic_ids" in fields and not await TopicModel(conn).set_block_topics("guide", guide_id, body.topic_ids):
        raise HTTPException(status_code=400, detail="Unknown topic")


async def _require_reviewers(conn, reviewer_ids) -> None:
    if reviewer_ids and not await GuideModel(conn).all_verified_health_workers(reviewer_ids):
        raise HTTPException(status_code=400, detail=_BAD_REVIEWER)


async def _tell_new_reviewers(conn, guide: dict, named_before: set) -> None:
    """Nobody's name should stand under a public guide without them knowing."""
    if guide["status"] != "published":
        return
    new = [str(reviewer["id"]) for reviewer in guide["reviewers"] if reviewer["id"] not in named_before]
    await NotificationService(conn).notify_bulk(new, NotificationType.VERIFICATION_UPDATE, {
        "title": "You are named as a reviewer",
        "message": f'The guide "{guide["title"]}" says that you reviewed it. If that is wrong, tell the VOCHE Team with the Feedback button.',
        "link": f"/guides/{guide['slug']}",
    })


async def _record(conn, admin: dict, action: str, guide: dict) -> None:
    await AuditService(conn).log_action(
        user_id=str(admin["id"]), action=action, target_type="guide", target_id=str(guide["id"]),
        metadata={"title": guide["title"]},
    )


@router.post("", response_model=GuideDetail, status_code=status.HTTP_201_CREATED)
async def create_guide(body: GuideCreate, admin: dict = Depends(admin_required), conn=Depends(get_connection)):
    model = GuideModel(conn)
    try:
        async with conn.transaction():
            await _require_reviewers(conn, body.reviewer_ids)
            fields = body.model_dump(mode="json")
            guide_id = await model.create(fields, admin["id"])
            await _save_links(conn, guide_id, body, fields)
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail=_SLUG_TAKEN)
    guide = await model.detail(guide_id=guide_id, include_unpublished=True)
    await _record(conn, admin, "guide.published" if body.status == "published" else "guide.created", guide)
    await _tell_new_reviewers(conn, guide, set())
    return guide


@router.patch("/{guide_id}", response_model=GuideDetail)
async def update_guide(
    guide_id: UUID, body: GuideUpdate,
    admin: dict = Depends(admin_required), conn=Depends(get_connection),
):
    model = GuideModel(conn)
    fields = body.model_dump(mode="json", exclude_unset=True)
    try:
        async with conn.transaction():
            await _require_reviewers(conn, body.reviewer_ids)
            previous = await conn.fetchrow("SELECT status, updated_at FROM guides WHERE id = $1 FOR UPDATE", guide_id)
            if not previous:
                raise HTTPException(status_code=404, detail=_NOT_FOUND)
            if body.version and body.version != previous["updated_at"]:
                raise HTTPException(status_code=409, detail=_CHANGED)
            was_public = previous["status"] == "published"
            named_before = {reviewer["id"] for reviewer in await model.reviewers(guide_id)} if was_public else set()
            await model.update(guide_id, fields)
            await _save_links(conn, guide_id, body, fields)
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail=_SLUG_TAKEN)
    guide = await model.detail(guide_id=guide_id, include_unpublished=True)
    is_public = guide["status"] == "published"
    await _record(conn, admin, "guide.updated" if is_public == was_public else "guide.published" if is_public else "guide.hidden", guide)
    await _tell_new_reviewers(conn, guide, named_before)
    return guide
