"""Asking for a community, and what the VOCHE admins do with it: community_hosting_service."""
from contextlib import contextmanager
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.admin_middleware import admin_required
from app.api.middleware.auth_middleware import auth_middleware, member_middleware
from app.core.errors import ApprovalError
from app.schemas.community_spaces import (
    Application, ApplicationDecision, ApplicationIn, CommitteeAddress, HostingChange, HostingOverview, NewCommunity,
)
from app.services import community_committee_service as committees
from app.services import community_hosting_service as hosting

router = APIRouter(prefix="/community/hosting", tags=["New communities"])


@contextmanager
def _refusals():
    try:
        yield
    except ApprovalError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail={"success": False, "error": {"code": e.code, "message": e.message}},
        )


# ── For who asks ────────────────────────────────────────────────────────────
@router.get("/mine", response_model=List[Application])
async def my_requests(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    """What I asked for, the last one first."""
    return await hosting.mine(conn, user)


@router.put("/mine", response_model=List[Application])
async def ask(request: ApplicationIn, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Ask for a community, or change a request that still waits."""
    with _refusals():
        return await hosting.ask(conn, user, request.model_dump())


@router.delete("/mine", status_code=status.HTTP_204_NO_CONTENT)
async def take_back(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        await hosting.take_back(conn, user)


# ── For the VOCHE admins ────────────────────────────────────────────────────
@router.get("", response_model=HostingOverview)
async def overview(conn=Depends(get_connection), _: dict = Depends(admin_required)):
    """Who asks for a community, and the communities there are, also closed ones."""
    return await hosting.overview(conn)


@router.post("", response_model=CommitteeAddress, status_code=status.HTTP_201_CREATED)
async def start(request: NewCommunity, conn=Depends(get_connection), user: dict = Depends(admin_required)):
    """Start a community without a request."""
    with _refusals():
        return await hosting.start(conn, user, request.model_dump())


@router.post("/requests/{request_id}/decision", status_code=status.HTTP_204_NO_CONTENT)
async def decide(request_id: UUID, request: ApplicationDecision, conn=Depends(get_connection), user: dict = Depends(admin_required)):
    with _refusals():
        await hosting.decide(conn, user, str(request_id), request.approve, request.submitted_at, hosting=request.hosting,
                             reason=request.reason or None, name=request.name)


@router.put("/communities/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def set_hosting(slug: str, request: HostingChange, conn=Depends(get_connection), user: dict = Depends(admin_required)):
    """What was agreed with the organisation. Only written down: VOCHE takes no payments."""
    with _refusals():
        await hosting.set_hosting(conn, user, slug, request.hosting)


@router.post("/communities/{slug}/open", status_code=status.HTTP_204_NO_CONTENT)
async def open_again(slug: str, conn=Depends(get_connection), user: dict = Depends(admin_required)):
    """A closed community, with everything that was closed with it. Closing one: POST /community/spaces/{slug}/close."""
    with _refusals():
        await committees.reopen(conn, None, slug, user)
