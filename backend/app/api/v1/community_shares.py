"""Sharing posts, events and resources between communities: who may do what is decided in community_share_service."""
from contextlib import contextmanager
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware, member_middleware
from app.core.errors import ApprovalError
from app.schemas.community_shares import ItemKind, ItemShares, NewShare, ReceivedShare, ShareDecision, ShareResult
from app.services import community_share_service as shares

router = APIRouter(prefix="/community/shares", tags=["Community shares"])


@contextmanager
def _refusals():
    try:
        yield
    except ApprovalError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail={"success": False, "error": {"code": e.code, "message": e.message}},
        )


@router.get("", response_model=List[ReceivedShare])
async def list_received(
    community: Optional[str] = Query(None, max_length=60, description="Its address. Without one: what was shared with all of VOCHE"),
    conn=Depends(get_connection),
    user: dict = Depends(auth_middleware),
):
    """What others shared, for the moderators who decide about it: what waits, and what they accepted."""
    with _refusals():
        return await shares.list_received(conn, user, community)


@router.put("/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
async def decide(share_id: UUID, request: ShareDecision, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Accept it or not, or take out what was accepted earlier."""
    with _refusals():
        await shares.decide(conn, str(share_id), user, request.accept)


@router.delete("/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
async def stop(share_id: UUID, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """Stop sharing it: whoever shared or wrote it, and the moderators of the community it comes from."""
    with _refusals():
        await shares.stop(conn, str(share_id), user)


@router.get("/{kind}/{item_id}", response_model=ItemShares)
async def list_places(kind: ItemKind, item_id: UUID, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """Where something is shared, and whether this person can share it."""
    with _refusals():
        return await shares.list_places(conn, kind, str(item_id), user)


@router.post("/{kind}/{item_id}", response_model=ShareResult, status_code=status.HTTP_201_CREATED)
async def share(
    kind: ItemKind, item_id: UUID, request: NewShare, conn=Depends(get_connection), user: dict = Depends(member_middleware)
):
    """It shows there once a moderator of the other side said yes. At once when that is this person."""
    with _refusals():
        return {"status": await shares.share(conn, kind, str(item_id), user, request.community)}
