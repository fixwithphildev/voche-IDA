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
from app.schemas.guides import GuideCard, GuideCreate, GuideDetail, GuideStatus, GuideUpdate
from app.services.audit_service import AuditService
from app.services.ordering import viewer_of

router = APIRouter(prefix="/guides", tags=["Guides"])

_NOT_FOUND = "Guide not found"
_SLUG_TAKEN = "Another guide already uses this slug"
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
            previous = await conn.fetchval("SELECT status FROM guides WHERE id = $1 FOR UPDATE", guide_id)
            if not await model.update(guide_id, fields):
                raise HTTPException(status_code=404, detail=_NOT_FOUND)
            await _save_links(conn, guide_id, body, fields)
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail=_SLUG_TAKEN)
    guide = await model.detail(guide_id=guide_id, include_unpublished=True)
    published = body.status == "published" and previous != "published"
    await _record(conn, admin, "guide.published" if published else "guide.updated", guide)
    return guide
