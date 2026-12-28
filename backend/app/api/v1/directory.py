"""The people directory: who is in it and who sees whom is decided in directory_service."""
from contextlib import contextmanager
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.admin_middleware import team_required
from app.api.middleware.auth_middleware import auth_middleware, member_middleware
from app.core.errors import ApprovalError
from app.schemas.directory import (
    DirectoryDecision, DirectoryFilters, DirectoryPage, DirectoryPerson, DirectoryProfileIn, MyDirectoryProfile, TakeOut,
    WaitingProfiles,
)
from app.services import directory_service as directory

router = APIRouter(prefix="/directory", tags=["People directory"])


@contextmanager
def _refusals():
    try:
        yield
    except ApprovalError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail={"success": False, "error": {"code": e.code, "message": e.message}},
        )


@router.get("", response_model=DirectoryPage)
async def search(
    q: Optional[str] = Query(None, max_length=100, description="Words in their name, role, text, topics or organisations"),
    user_type: Optional[str] = Query(None, max_length=50),
    country: Optional[str] = Query(None, max_length=2),
    organisation_id: Optional[UUID] = Query(None),
    community: Optional[str] = Query(None, max_length=60, description="The address of a community you are in"),
    page: int = Query(1, ge=1, le=1000),
    limit: int = Query(24, ge=1, le=48),
    conn=Depends(get_connection),
    user: dict = Depends(auth_middleware),
):
    with _refusals():
        return await directory.search(
            conn, user, text=q, user_type=user_type, country=country,
            organisation_id=str(organisation_id) if organisation_id else None, community=community, page=page, limit=limit,
        )


@router.get("/filters", response_model=DirectoryFilters)
async def filters(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        return await directory.filters(conn, user)


@router.get("/me", response_model=MyDirectoryProfile)
async def my_profile(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    return await directory.mine(conn, user)


@router.put("/me", response_model=MyDirectoryProfile)
async def save_my_profile(request: DirectoryProfileIn, conn=Depends(get_connection), user: dict = Depends(member_middleware)):
    """Ask to be in the directory, or change what it says about me."""
    with _refusals():
        return await directory.save(conn, user, request.model_dump())


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave(conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        await directory.leave(conn, user)


@router.get("/waiting", response_model=WaitingProfiles)
async def waiting(conn=Depends(get_connection), _: dict = Depends(team_required)):
    """The profiles the VOCHE Team still has to read, the oldest first."""
    return await directory.waiting(conn)


@router.get("/{user_id}", response_model=DirectoryPerson)
async def show(user_id: UUID, conn=Depends(get_connection), user: dict = Depends(auth_middleware)):
    with _refusals():
        return await directory.show(conn, user, str(user_id))


@router.post("/{user_id}/decision", status_code=status.HTTP_204_NO_CONTENT)
async def decide(user_id: UUID, request: DirectoryDecision, conn=Depends(get_connection), user: dict = Depends(team_required)):
    with _refusals():
        await directory.decide(conn, user, str(user_id), request.decision == "approve", request.reason, request.submitted_at)


@router.post("/{user_id}/take-out", status_code=status.HTTP_204_NO_CONTENT)
async def take_out(user_id: UUID, request: TakeOut, conn=Depends(get_connection), user: dict = Depends(team_required)):
    """Someone who shouldn't be in the directory any more. They are told why, and can send another profile."""
    with _refusals():
        await directory.take_out(conn, user, str(user_id), request.reason)
