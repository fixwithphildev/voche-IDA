"""
The staff area. Who gets in is decided by the staff_access table (migration 017), not by the
public sign-up: guests have an account like everyone else, but they are not on that list.

The address checked is the one Google confirmed at this sign-in (google_email in the login
token). Signing in with a password never opens the staff area, because sign-up does not check
that the address is really yours.

  superadmin  the IT department: adds people, sets their role, edits every body
  hr          sees the people of every body
  admin       edits their body and sees its people with their email and last visit
  editor      edits their body
  viewer      looks at their body

VOCHE admins (users.platform_role) are superadmins too, so there is always someone who can
add the first people. Access is looked up on every request: switching it off works at once.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import asyncpg
from fastapi import HTTPException

from app.core.roles import is_admin
from app.schemas.staff import ALL_BODIES_ROLES
from app.services.audit_service import AuditService

EDITS_BODY = ("admin", "editor")

_BODY = """
    SELECT o.org_id, o.org_name AS name, o.short_name, o.country, o.description, o.website, o.contact_email,
           (SELECT COUNT(*) FROM staff_access s WHERE s.org_id = o.org_id AND s.is_active) AS staff_count
    FROM organizations o
    WHERE o.is_lead_body
"""
_PERSON = """
    SELECT s.id, s.full_name, s.role, s.org_id, s.is_active, s.email, s.last_seen_at,
           COALESCE(o.short_name, o.org_name) AS body_name
    FROM staff_access s
    LEFT JOIN organizations o ON o.org_id = s.org_id
"""
# Superadmins and HR first, then by body and role
_PERSON_ORDER = """
    ORDER BY s.org_id IS NOT NULL, o.org_name,
             ARRAY_POSITION(ARRAY['superadmin', 'hr', 'admin', 'editor', 'viewer'], s.role::text), LOWER(s.full_name)
"""


@dataclass
class Staff:
    """What the signed-in person may do in the staff area."""
    user_id: str
    email: str
    superadmin: bool = False
    hr: bool = False
    bodies: Dict[str, str] = field(default_factory=dict)  # org_id: admin, editor or viewer

    @property
    def sees_all(self) -> bool:
        return self.superadmin or self.hr

    def can_edit(self, org_id: Any) -> bool:
        return self.superadmin or self.bodies.get(str(org_id)) in EDITS_BODY

    def sees_details(self, org_id: Any) -> bool:
        """Emails, last visits and people whose access is off."""
        return self.sees_all or self.bodies.get(str(org_id)) == "admin"


async def find_staff(conn, user: dict) -> Optional[Staff]:
    """This person's access, or None if they may not open the staff area."""
    email = (user.get("google_email") or "").lower()
    if not email:
        return None
    rows = await conn.fetch("SELECT role, org_id FROM staff_access WHERE email = $1 AND is_active", email)
    staff = Staff(user_id=str(user["id"]), email=email, superadmin=is_admin(user))
    for row in rows:
        if row["role"] == "superadmin":
            staff.superadmin = True
        elif row["role"] == "hr":
            staff.hr = True
        else:
            staff.bodies[str(row["org_id"])] = row["role"]
    return staff if staff.sees_all or staff.bodies else None


def refusal(user: dict) -> HTTPException:
    email = user.get("google_email")
    if not email:
        return HTTPException(status_code=403, detail={
            "code": "staff_google_only",
            "message": "The staff area only opens when you sign in with Google. Sign out, then choose "
                       "\"Continue with Google\" with your staff address.",
        })
    return HTTPException(status_code=403, detail={
        "code": "not_staff",
        "message": f"{email} is not on the staff list. If you work for one of the bodies, "
                   "ask the IT department to add this address.",
    })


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
    await AuditService(conn).log_action(
        user_id=staff.user_id, action="staff.body_edited", target_type="organisation", target_id=org_id,
        metadata={"body": before["short_name"] or before["name"], "fields": sorted(changes)},
    )
    return await body(conn, staff, org_id)


# ----------------------------------------------------------------------
# People
# ----------------------------------------------------------------------
def _person(row, staff: Staff) -> Dict[str, Any]:
    person = {**dict(row), "is_me": row["email"] == staff.email}
    if not staff.sees_details(row["org_id"]):
        person["email"] = person["last_seen_at"] = None
    return person


async def people(conn, staff: Staff, org_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Everyone for superadmins and HR. Others: the people of their own bodies."""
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


async def add_person(conn, staff: Staff, *, full_name: str, email: str, role: str,
                     org_id: Optional[str] = None) -> Dict[str, Any]:
    _superadmins_only(staff)
    body_name = None
    if org_id:
        found = await body(conn, staff, org_id)
        body_name = found["short_name"] or found["name"]
    try:
        person_id = await conn.fetchval(
            "INSERT INTO staff_access (email, full_name, org_id, role, added_by) VALUES ($1, $2, $3, $4, $5) RETURNING id",
            email, full_name, org_id, role, staff.user_id,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=409,
            detail=f"{email} is already on the staff list for {body_name or 'all bodies'}. "
                   "Change their role, or switch their access back on.",
        )
    await AuditService(conn).log_action(
        user_id=staff.user_id, action="staff.added", target_type="staff_access", target_id=str(person_id),
        metadata={"role": role, "body": body_name or "All bodies"},
    )
    return await _get_person(conn, staff, str(person_id))


async def update_person(conn, staff: Staff, person_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    _superadmins_only(staff)
    before = await _get_person(conn, staff, person_id)
    changes = {k: v for k, v in changes.items() if v is not None and v != before[k]}
    if not changes:
        return before
    if before["is_me"] and ("role" in changes or "is_active" in changes):
        raise HTTPException(status_code=400, detail="You can't change your own access. Ask another superadmin.")
    if "role" in changes and (changes["role"] in ALL_BODIES_ROLES) != (before["role"] in ALL_BODIES_ROLES):
        raise HTTPException(
            status_code=400,
            detail="Roles for all bodies and roles in one body are separate. Add the person again with the other role, "
                   "then switch this one off.",
        )
    columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
    await conn.execute(f"UPDATE staff_access SET {columns}, updated_at = NOW() WHERE id = $1", person_id, *changes.values())

    audit = AuditService(conn)
    about = {"target_type": "staff_access", "target_id": person_id}
    where = before["body_name"] or "All bodies"
    if "role" in changes:
        await audit.log_action(user_id=staff.user_id, action="staff.role_changed", **about,
                               metadata={"body": where, "from": before["role"], "to": changes["role"]})
    if "is_active" in changes:
        action = "staff.switched_on" if changes["is_active"] else "staff.switched_off"
        await audit.log_action(user_id=staff.user_id, action=action, **about,
                               metadata={"body": where, "role": changes.get("role", before["role"])})
    return await _get_person(conn, staff, person_id)


async def note_visit(conn, staff: Staff) -> None:
    """Shown as the last visit. At most one write an hour per person."""
    await conn.execute(
        "UPDATE staff_access SET last_seen_at = NOW() WHERE email = $1 AND is_active "
        "AND (last_seen_at IS NULL OR last_seen_at < NOW() - INTERVAL '1 hour')", staff.email,
    )
