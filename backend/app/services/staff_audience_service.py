"""
For whom the news, the calendar, the links and the meeting notes are, and who can post for them. They start projects too:

  everyone      HR, management and the IT department
  a body        they, and the body's admins, editors and leads
  a department  they, the body's admins and editors, and the department's lead

What is for a department is for the people who work there, and for those who can post in it.
HR, management and the IT department see everything. Meeting notes can be written by everyone, for the
body and the department they work in (own_places).
"""
from typing import Any, Dict, List, Optional

from app.services.staff_directory_service import own_address
from app.services.staff_service import EDITS_BODY, Staff

POSTS_FOR_BODY = (*EDITS_BODY, "lead")

# n is the table with org_id and department_id
JOINS = """
    LEFT JOIN organizations body ON body.org_id = n.org_id
    LEFT JOIN staff_departments team ON team.id = n.department_id
    LEFT JOIN staff_access lead ON lead.id = team.lead_id AND lead.is_active
"""
AUTHOR = "LEFT JOIN staff_access author ON author.id = n.author_id"
# $1 to $4 are reader()
FOR_ME = """
    ($1 OR n.org_id IS NULL OR (n.org_id = ANY($2::uuid[]) AND (
     n.department_id IS NULL OR n.org_id = ANY($4::uuid[]) OR lead.email = $3
     OR EXISTS (SELECT 1 FROM staff_access me JOIN staff_profiles mine ON mine.staff_id = me.id
                WHERE me.email = $3 AND me.is_active AND mine.department_id = n.department_id))))
"""

# The other way round: who sees what is for $1 and $2, a body and a department, or neither for everyone.
# Someone who works for several bodies is there once
_READERS = """
    SELECT DISTINCT ON (s.email) s.id AS staff_id, s.full_name, s.email,
           $1::uuid IS NULL OR (s.org_id IS NOT DISTINCT FROM $1 AND ($2::uuid IS NULL OR p.department_id IS NOT DISTINCT FROM $2)) AS works_there
    FROM staff_access s
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    WHERE s.is_active AND ($1::uuid IS NULL OR s.org_id IS NULL OR (s.org_id = $1 AND (
          $2::uuid IS NULL OR p.department_id = $2 OR s.role = ANY($3::text[])
          OR EXISTS (SELECT 1 FROM staff_departments team JOIN staff_access lead ON lead.id = team.lead_id
                     WHERE team.id = $2 AND lead.is_active AND lead.email = s.email))))
    ORDER BY s.email, s.org_id IS NOT DISTINCT FROM $1 DESC, s.org_id NULLS FIRST, s.id
"""


def reader(staff: Staff) -> tuple:
    edits = [org_id for org_id, role in staff.bodies.items() if role in EDITS_BODY]
    return staff.sees_all, list(staff.bodies), own_address(staff), edits


async def audiences(conn, staff: Staff) -> List[Dict[str, Any]]:
    """For whom I can post, everyone first."""
    rows = await conn.fetch(
        """
        SELECT o.org_id, COALESCE(o.short_name, o.org_name) AS body_name, d.id AS department_id, d.name AS department_name,
               COALESCE(lead.email = $3, FALSE) AS leads
        FROM organizations o
        LEFT JOIN staff_departments d ON d.org_id = o.org_id
        LEFT JOIN staff_access lead ON lead.id = d.lead_id AND lead.is_active
        WHERE o.is_lead_body AND ($1 OR o.org_id = ANY($2::uuid[]))
        ORDER BY o.created_at, o.org_name, LOWER(d.name)
        """, staff.sees_all, list(staff.bodies), own_address(staff))
    everyone = {"org_id": None, "body_name": None, "department_id": None, "department_name": None}
    found = [everyone] if staff.sees_all else []
    bodies: Dict[Any, List[Any]] = {}
    for row in rows:
        bodies.setdefault(row["org_id"], []).append(row)
    for org_id, departments in bodies.items():
        role = staff.bodies.get(str(org_id))
        if staff.sees_all or role in POSTS_FOR_BODY or any(row["leads"] for row in departments):
            found.append({**everyone, "org_id": org_id, "body_name": departments[0]["body_name"]})
        found += [{name: row[name] for name in everyone} for row in departments
                  if row["department_id"] and (staff.sees_all or role in EDITS_BODY or row["leads"])]
    return found


async def can_post(conn, staff: Staff, org_id: Any, department_id: Any) -> bool:
    return any((a["org_id"], a["department_id"]) == (org_id, department_id) for a in await audiences(conn, staff))


async def own_places(conn, staff: Staff) -> List[Dict[str, Any]]:
    """For whom I can write meeting notes: also for the body and the department I work in, everyone first."""
    found = await audiences(conn, staff)
    if not staff.sees_all:
        known = {(a["org_id"], a["department_id"]) for a in found}
        for place in await conn.fetch(
                """
                SELECT o.org_id, COALESCE(o.short_name, o.org_name) AS body_name, d.id AS department_id, d.name AS department_name
                FROM staff_access s
                JOIN organizations o ON o.org_id = s.org_id AND o.is_lead_body
                LEFT JOIN staff_profiles p ON p.staff_id = s.id
                LEFT JOIN staff_departments d ON d.id = p.department_id AND d.org_id = o.org_id
                WHERE s.email = $1 AND s.is_active
                """, own_address(staff)):
            body = {**place, "department_id": None, "department_name": None}
            for choice in (body, dict(place)):
                if (choice["org_id"], choice["department_id"]) not in known:
                    known.add((choice["org_id"], choice["department_id"]))
                    found.append(choice)
        found.sort(key=lambda a: (a["body_name"].lower(), (a["department_name"] or "").lower()))
    return found


async def readers(conn, org_id: Any, department_id: Any = None) -> List[Any]:
    """Those who see what is for this body or department, or for everyone. Those who work there first."""
    rows = await conn.fetch(_READERS, org_id, department_id, list(EDITS_BODY))
    return sorted(rows, key=lambda row: (not row["works_there"], row["full_name"].casefold(), str(row["staff_id"])))


async def own_place(conn, staff: Staff, org_id: Any = None) -> Optional[Any]:
    """My place on the staff list, in this body if I work for several. None for an admin with their own account."""
    return await conn.fetchval(
        "SELECT id FROM staff_access WHERE email = $1 AND is_active "
        "ORDER BY org_id IS NOT DISTINCT FROM $2::uuid DESC, org_id NULLS FIRST LIMIT 1", own_address(staff), org_id)
