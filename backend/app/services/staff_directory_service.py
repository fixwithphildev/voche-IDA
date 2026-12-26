"""
The staff directory (migration 019): who works where, who their lead and HR contact are, and the
departments of each body. Who gets into the staff area at all: staff_service.py.

Everyone sees the people of their own bodies; superadmins, HR and management see everybody. A person's details
are in three groups:

  about     location, skills...            the person fills them in, HR can too
  place     job title, department, lead    HR and superadmins
  contract  type, hours, dates             only HR changes them, and only the person, their lead, HR and
                                           management see them. Not superadmins, not the body's admins

The lead is the person someone reports to, or otherwise the lead of their department.
"""
from typing import Any, Dict, List, Optional

import asyncpg
from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_service import Staff

ABOUT = ("pronouns", "location", "working_days", "responsibilities", "skills", "profile_link")
PLACE = ("job_title", "department_id", "reports_to")
CONTRACT = ("contract_type", "weekly_hours", "start_date", "end_date")

# Where someone (staff_access s) works, and who their lead and HR contact are.
# Those with a role for all bodies have no body of their own, but they can be placed in a department.
# A lead or HR contact whose access is off no longer counts, and nobody is their own lead.
WORKPLACE = """
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    LEFT JOIN staff_departments d ON d.id = p.department_id
    LEFT JOIN organizations o ON o.org_id = COALESCE(s.org_id, d.org_id)
    LEFT JOIN staff_access boss ON boss.id = p.reports_to AND boss.is_active AND boss.email <> s.email
    LEFT JOIN staff_access lead ON lead.id = d.lead_id AND lead.is_active AND lead.email <> s.email
    LEFT JOIN staff_access hr ON hr.id = d.hr_id AND hr.is_active AND hr.role = 'hr'
"""
_ENTRY = f"""
    SELECT s.id, s.full_name, s.email, s.org_id AS access_org_id, COALESCE(s.org_id, d.org_id) AS org_id,
           COALESCE(o.short_name, o.org_name) AS body_name,
           d.id AS department_id, d.name AS department_name, p.job_title, p.reports_to,
           p.pronouns, p.location, p.working_days, p.responsibilities, COALESCE(p.skills, '{{}}') AS skills, p.profile_link,
           p.contract_type, p.weekly_hours, p.start_date, p.end_date,
           COALESCE(boss.id, lead.id) AS lead_id, COALESCE(boss.full_name, lead.full_name) AS lead_name,
           COALESCE(boss.email, lead.email) AS lead_email,
           hr.id AS hr_id, hr.full_name AS hr_name
    FROM staff_access s
    {WORKPLACE}
    WHERE s.is_active AND ($1 OR COALESCE(s.org_id, d.org_id) = ANY($2::uuid[]) OR s.email = $3)
"""
_DEPARTMENT = """
    SELECT d.id, d.name, d.org_id, COALESCE(o.short_name, o.org_name) AS body_name,
           lead.id AS lead_id, lead.full_name AS lead_name, hr.id AS hr_id, hr.full_name AS hr_name,
           (SELECT COUNT(*) FROM staff_profiles p JOIN staff_access s ON s.id = p.staff_id
            WHERE p.department_id = d.id AND s.is_active) AS people_count
    FROM staff_departments d
    JOIN organizations o ON o.org_id = d.org_id
    LEFT JOIN staff_access lead ON lead.id = d.lead_id AND lead.is_active
    LEFT JOIN staff_access hr ON hr.id = d.hr_id AND hr.is_active AND hr.role = 'hr'
    WHERE ($1 OR d.org_id = ANY($2::uuid[]))
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


# ----------------------------------------------------------------------
# People
# ----------------------------------------------------------------------
def own_address(staff: Staff) -> Optional[str]:
    """Only a staff login proves whose address it is; a VOCHE account with the same one doesn't."""
    return staff.email if staff.login_id else None


def _entry(row, staff: Staff) -> Dict[str, Any]:
    entry = dict(row)
    me = own_address(staff)
    is_me = me is not None and row["email"] == me
    is_my_report = me is not None and row["lead_email"] == me
    entry.update(
        all_bodies=row["access_org_id"] is None,
        is_me=is_me, can_edit_about=is_me or staff.hr, can_edit_place=staff.runs_all, can_edit_contract=staff.hr,
        contract={name: row[name] for name in CONTRACT} if is_me or is_my_report or staff.sees_records else None,
    )
    if not (is_me or is_my_report or staff.sees_details(row["access_org_id"])):
        entry["email"] = None
    return entry


async def _entries(conn, staff: Staff, extra: str = "", *args) -> List[Dict[str, Any]]:
    rows = await conn.fetch(
        f"{_ENTRY} {extra} ORDER BY LOWER(s.full_name), s.id",
        staff.sees_all, list(staff.bodies), own_address(staff), *args,
    )
    return [_entry(row, staff) for row in rows]


async def directory(conn, staff: Staff) -> List[Dict[str, Any]]:
    """My own entry first, then everyone I may see by name."""
    return sorted(await _entries(conn, staff), key=lambda entry: not entry["is_me"])


async def _person(conn, staff: Staff, person_id: str) -> Dict[str, Any]:
    found = await _entries(conn, staff, "AND s.id = $4", person_id)
    if not found:
        raise _refuse(404, "This person is not in your staff directory.")
    return found[0]


async def _check_department(conn, person: Dict[str, Any], department_id: Any) -> None:
    org_id = await conn.fetchval("SELECT org_id FROM staff_departments WHERE id = $1", department_id)
    if not org_id:
        raise _refuse(404, "This department was not found. It may have just been removed.")
    if person["access_org_id"] and person["access_org_id"] != org_id:
        raise _refuse(400, f"This department belongs to another body. {person['full_name']} works for {person['body_name']}.")


async def _check_signer(conn, signer_id: Any, org_id: Any, *, what: str, hr: bool = False) -> None:
    """A lead works for the same body or for all bodies. An HR contact has the HR role."""
    row = await conn.fetchrow("SELECT email, full_name, org_id, role FROM staff_access WHERE id = $1 AND is_active", signer_id)
    if not row:
        raise _refuse(404, f"The {what} you chose is not on the staff list any more.")
    if hr and row["role"] != "hr":
        raise _refuse(400, f"{row['full_name']} doesn't have the HR role, so they can't be the HR contact.")
    if row["org_id"] and org_id and row["org_id"] != org_id:
        raise _refuse(400, f"{row['full_name']} works for another body, so they can't be the {what} here.")


async def update_person(conn, staff: Staff, person_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    before = await _person(conn, staff, person_id)
    # Before anything else, so that the answer never tells what a hidden value is
    for group, allowed, message in (
        (CONTRACT, before["can_edit_contract"], "Only HR can change contract details."),
        (PLACE, before["can_edit_place"], "Only HR and the IT department can change someone's job title, department or lead."),
        (ABOUT, before["can_edit_about"], "Only the person and HR can change these details."),
    ):
        if not allowed and any(name in changes for name in group):
            raise _refuse(403, message)

    changes = {name: value for name, value in changes.items() if value != before[name]}
    if not changes:
        return before
    if changes.get("department_id"):
        await _check_department(conn, before, changes["department_id"])
    if changes.get("reports_to"):
        boss = await conn.fetchval("SELECT email FROM staff_access WHERE id = $1", changes["reports_to"])
        if boss == before["email"]:
            raise _refuse(400, "Someone can't report to themselves.")
        await _check_signer(conn, changes["reports_to"], before["access_org_id"], what="lead")

    names = list(changes)
    try:
        await conn.execute(
            f"INSERT INTO staff_profiles (staff_id, {', '.join(names)}) "
            f"VALUES ($1, {', '.join(f'${i}' for i in range(2, len(names) + 2))}) "
            f"ON CONFLICT (staff_id) DO UPDATE SET {', '.join(f'{name} = EXCLUDED.{name}' for name in names)}, updated_at = NOW()",
            person_id, *changes.values(),
        )
    except asyncpg.CheckViolationError as error:
        if error.constraint_name != "check_staff_dates":
            raise
        raise _refuse(400, "The end date can't be before the start date.")
    except asyncpg.ForeignKeyViolationError:
        raise _refuse(409, "Something changed in the meantime. Load the page again and retry.")
    # Which details, never their values: more people read the audit log than may see a contract
    await area.log(conn, staff, "staff.details_changed", {"body": before["body_name"] or "All bodies", "fields": sorted(names)},
                   target_type="staff_access", target_id=person_id)
    return await _person(conn, staff, person_id)


# ----------------------------------------------------------------------
# Departments
# ----------------------------------------------------------------------
def _managers_only(staff: Staff) -> None:
    if not staff.runs_all:
        raise _refuse(403, "Only HR and the IT department can change departments.")


async def departments(conn, staff: Staff) -> List[Dict[str, Any]]:
    rows = await conn.fetch(f"{_DEPARTMENT} ORDER BY o.created_at, o.org_name, LOWER(d.name)", staff.sees_all, list(staff.bodies))
    return [dict(row) for row in rows]


async def _department(conn, staff: Staff, department_id: str) -> Dict[str, Any]:
    row = await conn.fetchrow(f"{_DEPARTMENT} AND d.id = $3", staff.sees_all, list(staff.bodies), department_id)
    if not row:
        raise _refuse(404, "This department was not found.")
    return dict(row)


async def _check_signers(conn, values: Dict[str, Any], org_id: Any) -> None:
    if values.get("lead_id"):
        await _check_signer(conn, values["lead_id"], org_id, what="lead")
    if values.get("hr_id"):
        await _check_signer(conn, values["hr_id"], org_id, what="HR contact", hr=True)


def _name_taken(name: str) -> HTTPException:
    return _refuse(409, f"This body already has a department called {name}.")


async def add_department(conn, staff: Staff, *, org_id: Any, name: str, lead_id: Any = None, hr_id: Any = None) -> Dict[str, Any]:
    _managers_only(staff)
    await area.body(conn, staff, str(org_id))
    await _check_signers(conn, {"lead_id": lead_id, "hr_id": hr_id}, org_id)
    try:
        department_id = await conn.fetchval(
            "INSERT INTO staff_departments (org_id, name, lead_id, hr_id) VALUES ($1, $2, $3, $4) RETURNING id",
            org_id, name, lead_id, hr_id,
        )
    except asyncpg.UniqueViolationError:
        raise _name_taken(name)
    added = await _department(conn, staff, str(department_id))
    await area.log(conn, staff, "staff.department_added", {"body": added["body_name"], "department": name},
                   target_type="staff_department", target_id=str(department_id))
    return added


async def update_department(conn, staff: Staff, department_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    _managers_only(staff)
    before = await _department(conn, staff, department_id)
    changes = {k: v for k, v in changes.items() if v != before[k] and not (k == "name" and v is None)}
    if not changes:
        return before
    await _check_signers(conn, changes, before["org_id"])
    columns = ", ".join(f"{name} = ${i}" for i, name in enumerate(changes, start=2))
    try:
        await conn.execute(f"UPDATE staff_departments SET {columns}, updated_at = NOW() WHERE id = $1",
                           department_id, *changes.values())
    except asyncpg.UniqueViolationError:
        raise _name_taken(changes["name"])
    after = await _department(conn, staff, department_id)
    await area.log(conn, staff, "staff.department_changed",
                   {"body": after["body_name"], "department": after["name"], "fields": sorted(changes)},
                   target_type="staff_department", target_id=department_id)
    return after


async def remove_department(conn, staff: Staff, department_id: str) -> None:
    """Only an empty one, so that nobody loses their lead without anyone noticing."""
    _managers_only(staff)
    department = await _department(conn, staff, department_id)
    removed = await conn.fetchval(
        "DELETE FROM staff_departments d WHERE d.id = $1 AND NOT EXISTS (SELECT 1 FROM staff_profiles p "
        "JOIN staff_access s ON s.id = p.staff_id WHERE p.department_id = d.id AND s.is_active) RETURNING d.id",
        department_id,
    )
    if not removed:
        raise _refuse(409, f"People still work in {department['name']}. Move them to another department first.")
    await area.log(conn, staff, "staff.department_removed", {"body": department["body_name"], "department": department["name"]},
                   target_type="staff_department", target_id=department_id)
