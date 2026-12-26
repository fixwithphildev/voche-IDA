"""
News for the staff (migration 026).

Who can post for whom, and who reads it: staff_audience_service.py. What is older than a year
is only shown while it is pinned.

A welcome post appears by itself on the day someone starts, for the people of their body. It
says their name, job title and department, and nothing about their contract. They and HR can
change the text or remove it.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_audience_service import AUTHOR, FOR_ME, JOINS, audiences, can_post, own_place, reader
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff

WELCOME_FOR = timedelta(days=14)  # someone who started longer ago isn't new any more

# The posts I may read. s is the new colleague of a welcome post
_POSTS = f"""
    FROM staff_news n {JOINS} {AUTHOR}
    LEFT JOIN staff_profiles writes ON writes.staff_id = author.id
    LEFT JOIN staff_access s ON s.id = n.about_id
    LEFT JOIN staff_profiles p ON p.staff_id = s.id
    LEFT JOIN staff_departments d ON d.id = p.department_id
    LEFT JOIN staff_logins reader ON reader.email = $3
    WHERE n.removed_at IS NULL
      AND (n.about_id IS NULL OR (s.is_active AND p.start_date <= $5))
      AND (n.is_pinned OR n.created_at > NOW() - INTERVAL '1 year')
      AND {FOR_ME}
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
    return *reader(staff), _today()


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


async def unread(conn, staff: Staff) -> int:
    await catch_up(conn)
    return await conn.fetchval(f"SELECT COUNT(*) {_POSTS} AND {_IS_NEW}", *_reader(staff))


async def new_posts(conn, staff: Staff) -> List[Dict[str, Any]]:
    """What they haven't seen yet: for the morning email."""
    await catch_up(conn)
    return await _posts(conn, staff, f"AND {_IS_NEW}")


async def news(conn, staff: Staff) -> Dict[str, Any]:
    await catch_up(conn)
    as_of = await conn.fetchval("SELECT NOW()")
    return {"posts": await _posts(conn, staff), "audiences": await audiences(conn, staff), "as_of": as_of}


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


async def add(conn, staff: Staff, *, org_id: Any, department_id: Any, title: str, text: str, link: Optional[str],
              pinned: bool) -> Dict[str, Any]:
    if not await can_post(conn, staff, org_id, department_id):
        raise _refuse(403, "You can't post news for them.")
    post_id = await conn.fetchval(
        "INSERT INTO staff_news (org_id, department_id, title, text, link, is_pinned, author_id) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
        org_id, department_id, title, text, link, pinned, await own_place(conn, staff, org_id))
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
