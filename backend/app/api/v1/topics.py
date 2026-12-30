"""Topics: the list, the hub of each topic, following, and what admins link to them."""
from typing import List, Optional
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.admin_middleware import admin_required
from app.api.middleware.auth_middleware import auth_middleware, auth_middleware_optional
from app.models.topic_model import BLOCKS, TopicModel
from app.schemas.blocks import Audience, Language
from app.schemas.topics import TopicCard, TopicCreate, TopicDetail, TopicHub, TopicLinks, TopicUpdate
from app.services.audit_service import AuditService
from app.services.ordering import viewer_for
from app.services.request_service import audiences_for

router = APIRouter(prefix="/topics", tags=["Topics"])

_NOT_FOUND = "Topic not found"
_SLUG_TAKEN = "Another topic already uses this slug"


async def _require_topic(model: TopicModel, topic_id: UUID) -> None:
    if not await model.exists(str(topic_id)):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)


@router.get("", response_model=List[TopicCard])
async def list_topics(featured: Optional[bool] = None, conn=Depends(get_connection)):
    """Every topic, featured ones first."""
    return await TopicModel(conn).listed(featured)


@router.get("/{slug}", response_model=TopicHub)
async def topic_hub(
    slug: str,
    place: Optional[str] = Query(None, max_length=20, description="A place code, such as KE or EAST_AFRICA"),
    language: Optional[Language] = None,
    audience: Optional[Audience] = None,
    current_user: Optional[dict] = Depends(auth_middleware_optional),
    conn=Depends(get_connection),
):
    """A topic, with up to 3 of each kind of block and how many there are of each."""
    model = TopicModel(conn)
    topic = await model.by_slug(slug)
    if not topic:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    profile = None
    request_audiences = ["everyone"]
    if current_user:
        profile = dict(await conn.fetchrow("SELECT country, audience FROM users WHERE id = $1", current_user["id"]))
        request_audiences = audiences_for(current_user)
        topic["following"] = await model.is_following(current_user["id"], topic["id"])
    viewer = viewer_for(
        profile, place, language.value if language else None, audience.value if audience else None,
    )
    sections = {
        block.section: await model.hub_section(
            topic["id"], block_type, viewer, request_audiences=request_audiences,
        )
        for block_type, block in BLOCKS.items()
    }
    return {"topic": topic, "sections": sections}


async def _record(conn, admin: dict, action: str, topic_id, metadata: dict) -> None:
    await AuditService(conn).log_action(
        user_id=str(admin["id"]), action=action, target_type="topic", target_id=str(topic_id), metadata=metadata,
    )


@router.post("", response_model=TopicDetail, status_code=status.HTTP_201_CREATED)
async def create_topic(body: TopicCreate, admin: dict = Depends(admin_required), conn=Depends(get_connection)):
    try:
        topic = await TopicModel(conn).create(body.model_dump(mode="json", exclude={"topic_ids"}))
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail=_SLUG_TAKEN)
    await _record(conn, admin, "topic.created", topic["id"], {"title": topic["name"]})
    return topic


@router.patch("/{topic_id}", response_model=TopicDetail)
async def update_topic(
    topic_id: UUID, body: TopicUpdate,
    admin: dict = Depends(admin_required), conn=Depends(get_connection),
):
    fields = body.model_dump(mode="json", exclude_unset=True, exclude={"topic_ids"})
    try:
        topic = await TopicModel(conn).update(str(topic_id), fields)
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail=_SLUG_TAKEN)
    if not topic:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    await _record(conn, admin, "topic.updated", topic_id, {"title": topic["name"]})
    return topic


@router.post("/{topic_id}/follow", status_code=status.HTTP_204_NO_CONTENT)
async def follow_topic(topic_id: UUID, current_user: dict = Depends(auth_middleware), conn=Depends(get_connection)):
    model = TopicModel(conn)
    await _require_topic(model, topic_id)
    await model.follow(current_user["id"], str(topic_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{topic_id}/follow", status_code=status.HTTP_204_NO_CONTENT)
async def unfollow_topic(topic_id: UUID, current_user: dict = Depends(auth_middleware), conn=Depends(get_connection)):
    model = TopicModel(conn)
    await _require_topic(model, topic_id)
    await model.unfollow(current_user["id"], str(topic_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{topic_id}/links", status_code=status.HTTP_204_NO_CONTENT)
async def set_topic_links(
    topic_id: UUID, body: TopicLinks,
    admin: dict = Depends(admin_required), conn=Depends(get_connection),
):
    """Set which blocks of one type belong to the topic. Requests carry their own topics."""
    block = BLOCKS.get(body.block_type)
    if not block or not block.table:
        linkable = ", ".join(name for name, entry in BLOCKS.items() if entry.table)
        raise HTTPException(status_code=400, detail=f"block_type must be one of: {linkable}")
    model = TopicModel(conn)
    await _require_topic(model, topic_id)
    if not await model.set_links(str(topic_id), body.block_type, body.block_ids):
        raise HTTPException(status_code=400, detail=f"Some of these ids are not {block.section}")
    await _record(conn, admin, "topic.links_changed", topic_id, {
        "title": await conn.fetchval("SELECT name FROM topics WHERE id = $1", topic_id),
        "block_type": body.block_type, "count": len(set(body.block_ids)),
    })
    return Response(status_code=status.HTTP_204_NO_CONTENT)
