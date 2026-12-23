"""
The staff area: the bodies that run VOCHE together and the people who work for them.
Who may do what: services/staff_service.py. Signing in: services/staff_login_service.py.
The directory and the departments: services/staff_directory_service.py.
"""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Security, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import security_optional
from app.schemas.staff import (
    StaffBody, StaffBodyUpdate, StaffChoosePassword, StaffCode, StaffDepartment, StaffDepartmentCreate, StaffDepartmentUpdate,
    StaffEntry, StaffEntryUpdate, StaffMe, StaffPerson, StaffPersonCreate, StaffPersonUpdate, StaffPersonWithCode, StaffSession,
    StaffSignIn,
)
from app.services import staff_directory_service as directory
from app.services import staff_login_service as logins
from app.services import staff_service as service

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
        "superadmin": staff.superadmin, "hr": staff.hr, "sees_all_bodies": staff.sees_all,
        "can_manage_people": staff.superadmin, "can_make_codes": staff.sees_all,
        "can_manage_departments": staff.sees_all,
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


@router.post("/people", response_model=StaffPersonWithCode, status_code=status.HTTP_201_CREATED)
async def add_person(data: StaffPersonCreate, staff: service.Staff = Depends(require_staff),
                     conn=Depends(get_connection)):
    """Superadmins only. The answer has the one-time code to give to the person."""
    return await service.add_person(
        conn, staff, full_name=data.full_name, email=data.email, role=data.role,
        org_id=str(data.org_id) if data.org_id else None,
    )


@router.post("/people/{person_id}/code", response_model=StaffPersonWithCode)
async def make_code(person_id: UUID, staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """The IT department and HR: a new one-time code, for a first login or a forgotten password."""
    return await service.make_code(conn, staff, str(person_id))


@router.patch("/people/{person_id}", response_model=StaffPerson)
async def update_person(person_id: UUID, data: StaffPersonUpdate, staff: service.Staff = Depends(require_staff),
                        conn=Depends(get_connection)):
    """Superadmins only: change a name or role, or switch access off and on."""
    return await service.update_person(conn, staff, str(person_id), data.model_dump(exclude_unset=True))


@router.get("/directory", response_model=List[StaffEntry])
async def staff_directory(staff: service.Staff = Depends(require_staff), conn=Depends(get_connection)):
    """Everyone with access for superadmins and HR; the people of my own bodies for others. My own entry first."""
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
