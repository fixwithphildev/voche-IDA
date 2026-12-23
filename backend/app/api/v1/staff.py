"""
The staff area: the bodies that run VOCHE together and the people who work for them.
Who may do what: services/staff_service.py.
"""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware
from app.schemas.staff import (
    StaffBody, StaffBodyUpdate, StaffMe, StaffPerson, StaffPersonCreate, StaffPersonUpdate,
)
from app.services import staff_service as service

router = APIRouter(prefix="/staff", tags=["Staff area"])


async def require_staff(current_user: dict = Depends(auth_middleware), conn=Depends(get_connection)) -> service.Staff:
    staff = await service.find_staff(conn, current_user)
    if not staff:
        raise service.refusal(current_user)
    return staff


@router.get("/me", response_model=StaffMe)
async def my_access(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """What I may do, and the bodies I see."""
    await service.note_visit(conn, staff)
    return {
        "email": staff.email, "superadmin": staff.superadmin, "hr": staff.hr,
        "can_manage_people": staff.superadmin, "sees_all_bodies": staff.sees_all,
        "bodies": await service.bodies(conn, staff),
    }


@router.patch("/bodies/{org_id}", response_model=StaffBody)
async def update_body(org_id: UUID, data: StaffBodyUpdate, staff: service.Staff = Depends(require_staff),
                      conn=Depends(get_connection)):
    """Superadmins, and the body's admins and editors."""
    return await service.update_body(conn, staff, str(org_id), data.model_dump(exclude_unset=True))


@router.get("/people", response_model=List[StaffPerson])
async def list_people(org_id: Optional[UUID] = Query(None, description="Only this body"),
                      staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone for superadmins and HR; my own bodies for others."""
    return await service.people(conn, staff, str(org_id) if org_id else None)


@router.post("/people", response_model=StaffPerson, status_code=status.HTTP_201_CREATED)
async def add_person(data: StaffPersonCreate, staff: service.Staff = Depends(require_staff),
                     conn=Depends(get_connection)):
    """Superadmins only. The person gets in the next time they sign in with Google."""
    return await service.add_person(
        conn, staff, full_name=data.full_name, email=data.email, role=data.role,
        org_id=str(data.org_id) if data.org_id else None,
    )


@router.patch("/people/{person_id}", response_model=StaffPerson)
async def update_person(person_id: UUID, data: StaffPersonUpdate, staff: service.Staff = Depends(require_staff),
                        conn=Depends(get_connection)):
    """Superadmins only: change a name or role, or switch access off and on."""
    return await service.update_person(conn, staff, str(person_id), data.model_dump(exclude_unset=True))
