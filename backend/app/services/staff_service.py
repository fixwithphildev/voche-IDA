"""
The staff area. Who gets in is decided by the staff_access table (migration 017), not by the
public sign-up: guests have a VOCHE account, but they are not on that list. Staff sign in with
their own staff login: staff_login_service.py.

  superadmin  the IT department: adds people, sets their role, edits every body, makes codes
  hr          sees the people of every body, and makes codes for everyone who works for one body
  management  sees everything HR sees, and the dashboard, without changing it, posts news and adds to the calendar and the links: the executive director
  admin       edits their body and sees its people with their email and last visit
  lead        looks at their body, and signs the agreements and confirms the tasks of the people who report to them
  editor      edits their body
  viewer      looks at their body

VOCHE admins (users.platform_role) get in as superadmins with their own account, so there is
always someone who can add the first people and make a code. Access is looked up on every
request: switching it off works at once, and it ends by itself after someone's last day.

Departments and what people do: staff_directory_service.py. Leaving: staff_leaving_service.py.
Who posts news and adds to the calendar and the links for whom: staff_audience_service.py.
The fundraising list, where everyone can add a call: staff_funding_service.py. Projects: staff_project_service.py.
The emails: staff_email_service.py. The lists from before VOCHE: staff_import_service.py.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import asyncpg
from fastapi import HTTPException

from app.api.middleware.auth_middleware import is_active, user_for_token
from app.core.roles import is_admin
from app.core.security import decode_jwt
from app.schemas.staff import ALL_BODIES_ROLES
from app.services import staff_login_service as logins
from app.services.audit_service import AuditService

EDITS_BODY = ("admin", "editor")

_BODY = """
    SELECT o.org_id, o.org_name AS name, o.short_name, o.country, o.description, o.website, o.contact_email, o.checkin_every,
           (SELECT COUNT(*) FROM staff_access s LEFT JOIN staff_profiles p ON p.staff_id = s.id
            LEFT JOIN staff_departments d ON d.id = p.department_id
            WHERE COALESCE(s.org_id, d.org_id) = o.org_id AND s.is_active) AS staff_count
    FROM organizations o
    WHERE o.is_lead_body
"""
_PERSON = f"""
    SELECT s.id, s.full_name, s.role, s.org_id, s.board, s.is_active, s.email, s.last_seen_at,
           COALESCE(o.short_name, o.org_name) AS body_name,
           CASE WHEN l.failed_tries >= {logins.TRIES_BEFORE_BLOCK} THEN 'blocked'
                WHEN l.password_hash IS NOT NULL THEN 'ready'
                WHEN l.code_expires_at > NOW() THEN 'code_waiting'
                WHEN l.code_expires_at IS NOT NULL THEN 'code_expired'
                ELSE 'no_code' END AS login_state,
           EXISTS (SELECT 1 FROM staff_access x WHERE x.email = s.email AND (x.org_id IS NULL OR x.board <> 'no')) AS more_than_hr
    FROM staff_access s
    LEFT JOIN organizations o ON o.org_id = s.org_id
    LEFT JOIN staff_logins l ON l.email = s.email
"""
# Those who work across all bodies first, then by body and role
_PERSON_ORDER = """
    ORDER BY s.org_id IS NOT NULL, o.org_name,
             ARRAY_POSITION(ARRAY['superadmin', 'hr', 'management', 'admin', 'lead', 'editor', 'viewer'], s.role::text), LOWER(s.full_name)
"""


@dataclass
class Staff:
    """What the signed-in person may do in the staff area."""
    email: str
    user_id: Optional[str] = None  # a VOCHE admin with their own account
    login_id: Optional[str] = None  # everyone else: their staff login
    full_name: Optional[str] = None
    superadmin: bool = False
    hr: bool = False
    management: bool = False
    board: str = "no"  # reads or keeps: a member of the board (staff_board_service.py)
    bodies: Dict[str, str] = field(default_factory=dict)  # org_id: admin, editor or viewer

    @property
    def runs_all(self) -> bool:
        """Changes the departments, who works where and how often people check in, in every body."""
        return self.superadmin or self.hr

    @property
    def sees_all(self) -> bool:
        return self.runs_all or self.management

    @property
    def sees_records(self) -> bool:
        """Everyone's contract, agreements and tasks. The IT department doesn't."""
        return self.hr or self.management

    def can_edit(self, org_id: Any) -> bool:
        return self.superadmin or self.bodies.get(str(org_id)) in EDITS_BODY

    def sees_details(self, org_id: Any) -> bool:
        """Emails, last visits and people whose access is off."""
        return self.sees_all or self.bodies.get(str(org_id)) == "admin"


def _sign_in_first(message: str = "Sign in to the staff area.") -> HTTPException:
    return HTTPException(status_code=401, detail={"code": "staff_sign_in", "message": message})


async def staff_for_token(conn, token: Optional[str]) -> Staff:
    """Whose login token this is and what they may do. Raises if they may not open the staff area."""
    if not token:
        raise _sign_in_first()
    try:
        payload = decode_jwt(token)
    except HTTPException:
        raise _sign_in_first("Your session has ended. Sign in again.")
    await logins.end_access(conn)

    if payload.get("area") != logins.AREA:
        user = await user_for_token(token, conn)
        if user and is_active(user) and is_admin(user):
            return Staff(email=user["email"], user_id=str(user["id"]), superadmin=True)
        raise _sign_in_first()

    login = await conn.fetchrow("SELECT id, email, session_version FROM staff_logins WHERE id = $1", payload["sub"])
    if not login or login["session_version"] != payload.get("v"):
        raise _sign_in_first("Your session has ended. Sign in again.")
    return await staff_for_login(conn, login)


async def staff_for_login(conn, login) -> Staff:
    """What the person with this staff login may do. login has its id and email."""
    rows = await conn.fetch("SELECT role, org_id, full_name, board FROM staff_access WHERE email = $1 AND is_active", login["email"])
    if not rows:
        raise logins.access_off()
    staff = Staff(email=login["email"], login_id=str(login["id"]), full_name=rows[0]["full_name"])
    for row in rows:
        if row["board"] == "keeps" or staff.board == "no":
            staff.board = row["board"]
        if row["role"] == "superadmin":
            staff.superadmin = True
        elif row["role"] == "hr":
            staff.hr = True
        elif row["role"] == "management":
            staff.management = True
        else:
            staff.bodies[str(row["org_id"])] = row["role"]
    return staff


async def log(conn, staff: Staff, action: str, metadata: Dict[str, Any], **target) -> None:
    """Staff have no VOCHE account to point at, so the entry carries their staff login instead."""
    if staff.login_id:
        metadata = {**metadata, "staff_login": staff.login_id}
    await AuditService(conn).log_action(user_id=staff.user_id, action=action, metadata=metadata, **target)


def _superadmins_only(staff: Staff) -> None:
    if not staff.superadmin:
        raise HTTPException(status_code=403, detail="Only the IT department (superadmins) can do this.")


# ----------------------------------------------------------------------
# Bodies
# ----------------------------------------------------------------------
def _body(row, staff: Staff) -> Dict[str, Any]:
    return {**dict(row), "my_role": staff.bodies.get(str(row["org_id"])), "can_edit": staff.can_edit(row["org_id"])}


async def bodies(conn, staff: Staff) -> List[Dict[str, Any]]:
    rows = await conn.fetch(
        f"{_BODY} AND ($1 OR o.org_id = ANY($2::uuid[])) ORDER BY o.created_at, o.org_name",
        staff.sees_all, list(staff.bodies),
    )
    return [_body(row, staff) for row in rows]


async def body(conn, staff: Staff, org_id: str) -> Dict[str, Any]:
    """The same answer for a body that doesn't exist and one this person may not see."""
    row = await conn.fetchrow(f"{_BODY} AND o.org_id = $1", org_id)
    if not row or not (staff.sees_all or org_id in staff.bodies):
        raise HTTPException(status_code=404, detail="This body was not found, or you don't work for it.")
    return _body(row, staff)


async def update_body(conn, staff: Staff, org_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    before = await body(conn, staff, org_id)
    if not staff.can_edit(org_id):
        raise HTTPException(status_code=403, detail="Viewers can't change a body's details.")
    # These two can be emptied; a body always has a contact address and a country
    changes = {k: (v or None) if k in ("description", "website") else v for k, v in changes.items()}
    changes = {k: v for k, v in changes.items() if v != before[k] and (v or k in ("description", "website"))}
    if not changes:
        return before
    columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
    await conn.execute(f"UPDATE organizations SET {columns}, updated_at = NOW() WHERE org_id = $1", org_id, *changes.values())
    await log(conn, staff, "staff.body_edited", {"body": before["short_name"] or before["name"], "fields": sorted(changes)},
               target_type="organisation", target_id=org_id)
    return await body(conn, staff, org_id)


# ----------------------------------------------------------------------
# People
# ----------------------------------------------------------------------
def _person(row, staff: Staff) -> Dict[str, Any]:
    person = {**dict(row), "is_me": bool(staff.login_id) and row["email"] == staff.email}
    # HR can't make a code for someone who sees more than HR, or they could sign in as them
    person["can_make_code"] = row["is_active"] and (staff.superadmin or (staff.hr and not row["more_than_hr"]))
    if not staff.sees_details(row["org_id"]):
        person["email"] = person["last_seen_at"] = person["login_state"] = person["board"] = None
    return person


async def people(conn, staff: Staff, org_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Everyone for superadmins, HR and management. Others: the people of their own bodies."""
    if org_id:
        await body(conn, staff, org_id)
    rows = await conn.fetch(
        f"{_PERSON} WHERE ($1 OR s.org_id = ANY($2::uuid[])) AND ($3::uuid IS NULL OR s.org_id = $3) {_PERSON_ORDER}",
        staff.sees_all, list(staff.bodies), org_id,
    )
    return [_person(row, staff) for row in rows if row["is_active"] or staff.sees_details(row["org_id"])]


async def _get_person(conn, staff: Staff, person_id: str) -> Dict[str, Any]:
    row = await conn.fetchrow(f"{_PERSON} WHERE s.id = $1", person_id)
    if not row:
        raise HTTPException(status_code=404, detail="This person is not on the staff list.")
    return _person(row, staff)


async def _set_leads(conn, staff: Staff, person_id: str, org_id: Any, department_ids: List[Any]) -> None:
    """Makes them the lead of these departments, and of no others."""
    wanted = list(set(department_ids))
    found = await conn.fetchval(
        "SELECT COUNT(*) FROM staff_departments WHERE id = ANY($1::uuid[]) AND ($2::uuid IS NULL OR org_id = $2)", wanted, org_id)
    if found != len(wanted):
        raise HTTPException(status_code=400, detail="One of these departments belongs to another body, or was just removed.")
    changed = await conn.fetch(
        "UPDATE staff_departments d SET lead_id = CASE WHEN d.id = ANY($2::uuid[]) THEN $1::uuid END, updated_at = NOW() "
        "FROM organizations o WHERE o.org_id = d.org_id AND (d.lead_id IS NOT DISTINCT FROM $1::uuid) <> (d.id = ANY($2::uuid[])) "
        "RETURNING d.id, d.name, COALESCE(o.short_name, o.org_name) AS body_name", person_id, wanted)
    for row in changed:
        await log(conn, staff, "staff.department_changed", {"body": row["body_name"], "department": row["name"], "fields": ["lead_id"]},
                  target_type="staff_department", target_id=str(row["id"]))


async def add_person(conn, staff: Staff, *, full_name: str, email: str, role: str,
                     org_id: Optional[str] = None, leads: Optional[List[Any]] = None, board: str = "no") -> Dict[str, Any]:
    _superadmins_only(staff)
    body_name = None
    if org_id:
        found = await body(conn, staff, org_id)
        body_name = found["short_name"] or found["name"]
    code: Dict[str, Any] = {}
    try:
        async with conn.transaction():
            person_id = await conn.fetchval(
                "INSERT INTO staff_access (email, full_name, org_id, role, added_by, board) VALUES ($1, $2, $3, $4, $5, $6) RETURNING id",
                email, full_name, org_id, role, staff.user_id, board,
            )
            # Someone who already works for another body keeps their password. Roles for all bodies and the board always start
            # with a new code: whoever knew the old password must not get the bigger rights with it
            if role in ALL_BODIES_ROLES or board != "no" or not await logins.has_password(conn, email):
                code = await logins.new_code(conn, email)
            if leads:
                await _set_leads(conn, staff, person_id, org_id, leads)
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=409,
            detail=f"{email} is already on the staff list for {body_name or 'all bodies'}. "
                   "Change their role, or switch their access back on.",
        )
    await log(conn, staff, "staff.added", {"role": role, "body": body_name or "All bodies", **({"board": board} if board != "no" else {})},
               target_type="staff_access", target_id=str(person_id))
    return {**await _get_person(conn, staff, str(person_id)), **code}


async def make_code(conn, staff: Staff, person_id: str) -> Dict[str, Any]:
    """A new one-time code. Their old password stops working and they are signed out everywhere."""
    if not staff.runs_all:
        raise HTTPException(status_code=403, detail="Only the IT department and HR can make a code.")
    person = await _get_person(conn, staff, person_id)
    if not person["is_active"]:
        raise HTTPException(status_code=400, detail="Switch their access on first.")
    if not person["can_make_code"]:
        raise HTTPException(status_code=403, detail="Only the IT department can make a code for superadmins, HR, management and the board.")
    code = await logins.new_code(conn, person["email"])
    await log(conn, staff, "staff.code_made", {"body": person["body_name"] or "All bodies", "role": person["role"]},
               target_type="staff_access", target_id=person_id)
    return {**await _get_person(conn, staff, person_id), **code}


async def update_person(conn, staff: Staff, person_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    _superadmins_only(staff)
    before = await _get_person(conn, staff, person_id)
    leads = changes.pop("leads", None)
    changes = {k: v for k, v in changes.items() if v is not None and v != before[k]}
    if not changes and leads is None:
        return before
    if before["is_me"] and changes.keys() & {"role", "is_active", "board"}:
        raise HTTPException(status_code=400, detail="You can't change your own access. Ask another superadmin.")
    if "role" in changes and (changes["role"] in ALL_BODIES_ROLES) != (before["role"] in ALL_BODIES_ROLES):
        raise HTTPException(
            status_code=400,
            detail="Roles for all bodies and roles in one body are separate. Add the person again with the other role, "
                   "then switch this one off.",
        )
    if leads and not changes.get("is_active", before["is_active"]):
        raise HTTPException(status_code=400, detail="Switch their access on first: a lead has to be able to sign in.")
    if changes.get("is_active") and await conn.fetchval(
            "SELECT end_date < (NOW() AT TIME ZONE 'UTC' - INTERVAL '12 hours')::date FROM staff_profiles WHERE staff_id = $1", person_id):
        raise HTTPException(status_code=409, detail="Their last day is over, so their access has ended. HR can change the last day under Leaving.")
    async with conn.transaction():
        if changes:
            columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
            await conn.execute(f"UPDATE staff_access SET {columns}, updated_at = NOW() WHERE id = $1", person_id, *changes.values())
        if leads is not None:
            await _set_leads(conn, staff, person_id, before["org_id"], leads)

    about = {"target_type": "staff_access", "target_id": person_id}
    where = before["body_name"] or "All bodies"
    if "role" in changes:
        await log(conn, staff, "staff.role_changed", {"body": where, "from": before["role"], "to": changes["role"]}, **about)
    if "board" in changes:
        await log(conn, staff, "staff.board_changed", {"body": where, "from": before["board"], "to": changes["board"]}, **about)
    if "is_active" in changes:
        action = "staff.switched_on" if changes["is_active"] else "staff.switched_off"
        await log(conn, staff, action, {"body": where, "role": changes.get("role", before["role"])}, **about)
    return await _get_person(conn, staff, person_id)


async def note_visit(conn, staff: Staff) -> None:
    """Shown as the last visit. At most one write an hour per person."""
    if not staff.login_id:
        return
    await conn.execute(
        "UPDATE staff_access SET last_seen_at = NOW() WHERE email = $1 AND is_active "
        "AND (last_seen_at IS NULL OR last_seen_at < NOW() - INTERVAL '1 hour')", staff.email,
    )
