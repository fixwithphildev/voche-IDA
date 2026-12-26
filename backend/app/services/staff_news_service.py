"""
News for the staff (migration 026).

Who can post, and for whom:

  everyone      HR, management and the IT department
  a body        they, and the body's admins, editors and leads
  a department  they, the body's admins and editors, and the department's lead

A department's news is read by the people who work there and by those who can post in it.
HR, management and the IT department read everything. What is older than a year is only
shown while it is pinned.

A welcome post appears by itself on the day someone starts, for the people of their body. It
says their name, job title and department, and nothing about their contract. They and HR can
change the text or remove it.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import EDITS_BODY, Staff

POSTS_FOR_BODY = (*EDITS_BODY, "lead")
WELCOME_FOR = timedelta(days=14)  # someone who started longer ago isn't new any more

# The posts I may read. s is the new colleague of a welcome post
_POSTS = """
    FROM staff_news n
    LEFT JOIN organizations body ON body.org_id = n.org_id
    LEFT JOIN staff_departments team ON team.id = n.department_id
    LEFT JOIN staff_access lead ON lead.id = team.lead_id AND lead.is_active
    LEFT JOIN staff_access author ON author.id = n.author_id
    LEFT JOIN staff_profiles writes ON writes.staff_id = author.id
    LEFT JOIN staff_access s ON s.id = n.about_id
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    LEFT JOIN staff_departments d ON d.id = p.department_id
    LEFT JOIN staff_logins reader ON reader.email = $3
    WHERE n.removed_at IS NULL
      AND (n.about_id IS NULL OR (s.is_active AND p.start_date <= $5))
      AND (n.is_pinned OR n.created_at > NOW() - INTERVAL '1 year')
      AND ($1 OR n.org_id IS NULL OR (n.org_id = ANY($2::uuid[]) AND (
           n.department_id IS NULL OR n.org_id = ANY($4::uuid[]) OR lead.email = $3
           OR EXISTS (SELECT 1 FROM staff_access me JOIN staff_profiles mine ON mine.staff_id = me.id
                      WHERE me.email = $3 AND me.is_active AND mine.department_id = n.department_id))))
"""
# Not what I wrote, or what is about me
_IS_NEW = """
    COALESCE(n.created_at > COALESCE(reader.news_seen_at, reader.created_at), FALSE)
    AND author.email IS DISTINCT FROM $3 AND s.email IS DISTINCT FROM $3
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def _today():
    return datetime.now(timezone.utc).date()


def _reader(staff: Staff) -> tuple:
    edits = [org_id for org_id, role in staff.bodies.items() if role in EDITS_BODY]
    return staff.sees_all, list(staff.bodies), own_address(staff), edits, _today()


async def catch_up(conn) -> None:
    """Welcome those who have started. Called whenever someone looks, like the onboarding checklists."""
    await conn.execute(
        f"INSERT INTO staff_news (org_id, about_id) SELECT COALESCE(s.org_id, d.org_id), s.id FROM staff_access s {WORKPLACE} "
        "WHERE s.is_active AND p.start_date BETWEEN $1 AND $2 ORDER BY s.id ON CONFLICT (about_id) DO NOTHING",
        _today() - WELCOME_FOR, _today())


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _welcome(row) -> str:
    place = f" as {row['job_title']}" if row["job_title"] else ""
    if row["works_in"]:
        place += f" in the {row['works_in']} department"
    return f"{row['full_name']} has joined us{place}. Say hello!"


def _post(row, staff: Staff) -> Dict[str, Any]:
    me, welcome = own_address(staff), row["about_id"] is not None
    if welcome:
        writes = staff.hr or (me is not None and row["about_email"] == me)
    elif row["author_id"] is None:  # posted by an admin with their own account
        writes = staff.superadmin
    else:
        writes = me is not None and row["author_email"] == me
    return {
        **{name: row[name] for name in ("id", "org_id", "body_name", "department_id", "department_name", "link", "author_name",
                                        "author_title", "created_at", "edited_at", "is_new")},
        "welcome": welcome, "pinned": row["is_pinned"],
        "title": f"Welcome, {row['full_name']}!" if welcome else row["title"],
        "text": row["text"] or _welcome(row),
        "can_edit": writes, "can_pin": not welcome and (writes or staff.runs_all), "can_remove": writes or staff.runs_all,
    }


async def _posts(conn, staff: Staff, extra: str = "", *args) -> List[Dict[str, Any]]:
    rows = await conn.fetch(
        f"""
        SELECT n.*, COALESCE(body.short_name, body.org_name) AS body_name, team.name AS department_name,
               author.full_name AS author_name, author.email AS author_email, writes.job_title AS author_title,
               s.full_name, s.email AS about_email, p.job_title, d.name AS works_in, {_IS_NEW} AS is_new
        {_POSTS} {extra} ORDER BY n.is_pinned DESC, n.created_at DESC, n.id
        """, *_reader(staff), *args)
    return [_post(row, staff) for row in rows]


async def _one(conn, staff: Staff, post_id: str) -> Dict[str, Any]:
    found = await _posts(conn, staff, "AND n.id = $6", post_id)
    if not found:
        raise _refuse(404, "This post is not there any more, or it isn't for you.")
    return found[0]


async def _audiences(conn, staff: Staff) -> List[Dict[str, Any]]:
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


async def unread(conn, staff: Staff) -> int:
    await catch_up(conn)
    return await conn.fetchval(f"SELECT COUNT(*) {_POSTS} AND {_IS_NEW}", *_reader(staff))


async def news(conn, staff: Staff) -> Dict[str, Any]:
    await catch_up(conn)
    as_of = await conn.fetchval("SELECT NOW()")
    return {"posts": await _posts(conn, staff), "audiences": await _audiences(conn, staff), "as_of": as_of}


async def seen(conn, staff: Staff, as_of: datetime) -> None:
    """They have read the list as it was then, so what came later stays new."""
    if staff.login_id:
        await conn.execute("UPDATE staff_logins SET news_seen_at = GREATEST(news_seen_at, LEAST($2, NOW())) WHERE id = $1",
                           staff.login_id, as_of)


# ----------------------------------------------------------------------
# Posting
# ----------------------------------------------------------------------
async def _log(conn, staff: Staff, action: str, post: Dict[str, Any]) -> None:
    """For whom it was, not what it says: others read the audit log than the post."""
    about = {"body": post["body_name"] or "Everyone", **({"department": post["department_name"]} if post["department_name"] else {}),
             **({"welcome": True} if post["welcome"] else {})}
    await area.log(conn, staff, action, about, target_type="staff_news", target_id=str(post["id"]))


async def _author(conn, staff: Staff, org_id: Any) -> Optional[Any]:
    """My place on the staff list, in this body if I work for several. None for an admin with their own account."""
    return await conn.fetchval(
        "SELECT id FROM staff_access WHERE email = $1 AND is_active "
        "ORDER BY org_id IS NOT DISTINCT FROM $2::uuid DESC, org_id NULLS FIRST LIMIT 1", own_address(staff), org_id)


async def add(conn, staff: Staff, *, org_id: Any, department_id: Any, title: str, text: str, link: Optional[str],
              pinned: bool) -> Dict[str, Any]:
    if not any((a["org_id"], a["department_id"]) == (org_id, department_id) for a in await _audiences(conn, staff)):
        raise _refuse(403, "You can't post news for them.")
    post_id = await conn.fetchval(
        "INSERT INTO staff_news (org_id, department_id, title, text, link, is_pinned, author_id) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
        org_id, department_id, title, text, link, pinned, await _author(conn, staff, org_id))
    added = await _one(conn, staff, str(post_id))
    await _log(conn, staff, "staff.news_posted", added)
    return added


async def edit(conn, staff: Staff, post_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
    before = await _one(conn, staff, post_id)
    changes = {name: value for name, value in changes.items() if value != before[name]}
    words = {name: value for name, value in changes.items() if name != "pinned"}
    if words and not before["can_edit"]:
        raise _refuse(403, "Only the new colleague and HR can change this post." if before["welcome"] else "Only the person who wrote it can change this post.")
    if "pinned" in changes and not before["can_pin"]:
        raise _refuse(403, "You can't pin this post.")
    if before["welcome"]:
        if "title" in words:
            raise _refuse(400, "The title of a welcome post can't be changed.")
    elif not all(words.get(name, True) for name in ("title", "text")):
        raise _refuse(400, "A post needs a title and a text.")
    if not changes:
        return before
    columns = {{"pinned": "is_pinned"}.get(name, name): value for name, value in changes.items()}
    await conn.execute(
        f"UPDATE staff_news SET {', '.join(f'{name} = ${i}' for i, name in enumerate(columns, start=2))}"
        f"{', edited_at = NOW()' if words else ''} WHERE id = $1", post_id, *columns.values())
    after = await _one(conn, staff, post_id)
    await _log(conn, staff, "staff.news_changed", after)
    return after


async def remove(conn, staff: Staff, post_id: str) -> None:
    post = await _one(conn, staff, post_id)
    if not post["can_remove"]:
        raise _refuse(403, "Only the person who wrote it, HR and the IT department can remove a post.")
    if post["welcome"]:
        await conn.execute("UPDATE staff_news SET removed_at = NOW(), text = NULL, link = NULL WHERE id = $1", post_id)
    else:
        await conn.execute("DELETE FROM staff_news WHERE id = $1", post_id)
    await _log(conn, staff, "staff.news_removed", post)
