"""
Mentioning someone with @ in a discussion.

The writer picks a person from a list, and the text gets "@" and their name. In a community with members that list has its
members; in an open forum, or a community that doesn't show who is in it, those who already wrote in the discussion. They
are told once the text is published.

Someone who blocked the writer is not told, and neither is a patient or caregiver mentioned by a company, or a company by
them (messaging_rules). They stay in the list and in the text: if not, the writer would learn about it.
"""
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Set
from uuid import UUID

from app.schemas.notification import NotificationType
from app.services.community_space_service import Access
from app.services.messaging_rules import blocked_between, firewall_applies, person
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

MOST = 10       # people in one text
SUGGESTIONS = 8

# Who can be mentioned in community $1 by person $2, in the discussion $3 (NULL: a new one)
_PEOPLE = """
    FROM users u
    LEFT JOIN community_members m ON m.community_id = $1 AND m.user_id = u.id AND m.status = 'active'
    JOIN communities c ON c.community_id = $1
    CROSS JOIN LATERAL (
        SELECT EXISTS (SELECT 1 FROM forum_posts p WHERE p.post_id = $3::uuid AND p.user_id = u.id)
            OR EXISTS (SELECT 1 FROM comments r WHERE r.post_id = $3::uuid AND r.user_id = u.id
                       AND r.moderation_status = 'approved' AND NOT r.is_deleted) AS wrote_here
    ) discussion
    WHERE u.id <> $2::uuid AND u.status = 'active' AND TRIM(u.display_name) <> ''
      AND (c.slug IS NULL OR m.user_id IS NOT NULL)
      AND (wrote_here OR (c.slug IS NOT NULL AND NOT 'members' = ANY(c.sections_off)))
"""


async def suggest(conn, access: Access, writer_id: Any, search: Optional[str], post_id: Optional[UUID]) -> List[Dict[str, Any]]:
    """Those who already wrote here come first. Without the people the writer blocked."""
    rows = await conn.fetch(
        f"""
        SELECT u.id AS user_id, u.display_name, u.avatar,
               (u.user_type = 'healthcare_professional' AND u.is_verified) AS is_verified_hcp
        {_PEOPLE} AND POSITION(LOWER($4) IN LOWER(u.display_name)) > 0
          AND NOT EXISTS (SELECT 1 FROM user_blocks b WHERE b.blocker_id = $2::uuid AND b.blocked_id = u.id)
        ORDER BY POSITION(LOWER($4) IN LOWER(u.display_name)) > 1, wrote_here DESC, LOWER(u.display_name), u.id
        LIMIT {SUGGESTIONS}
        """,
        access.community["community_id"], writer_id, post_id, (search or "").strip(),
    )
    return [dict(row) for row in rows]


def _with_at(names: Iterable[str]) -> re.Pattern:
    """Finds "@" and one of these names. The longest first: "@Ada Obi" is not a mention of Ada."""
    return re.compile("@(" + "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)) + r")(?!\w)")


async def save(conn, access: Access, writer_id: Any, text: str, chosen: List[UUID], post_id: Any, comment_id: Any = None) -> None:
    """Keeps who is mentioned in this text: the chosen people whose name is in it. After a change also takes out those who
    are no longer in it. Nobody is told here."""
    before = {row["user_id"]: row["name"] for row in await conn.fetch(
        "SELECT user_id, name FROM content_mentions WHERE post_id = $1 AND comment_id IS NOT DISTINCT FROM $2::uuid", post_id, comment_id,
    )}
    new = {row["id"]: row["display_name"] for row in await conn.fetch(
        f"SELECT u.id, u.display_name {_PEOPLE} AND u.id = ANY($4::uuid[])", access.community["community_id"], writer_id, post_id, chosen,
    ) if row["id"] not in before} if chosen else {}
    if not before and not new:
        return
    in_text = set(_with_at({*before.values(), *new.values()}).findall(text))
    gone = [user_id for user_id, name in before.items() if name not in in_text]
    await conn.execute(
        "DELETE FROM content_mentions WHERE post_id = $1 AND comment_id IS NOT DISTINCT FROM $2::uuid AND user_id = ANY($3::uuid[])",
        post_id, comment_id, gone,
    )
    added = [(post_id, comment_id, user_id, name) for user_id, name in new.items() if name in in_text]
    await conn.executemany(
        "INSERT INTO content_mentions (post_id, comment_id, user_id, name) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING",
        added[:MOST - len(before) + len(gone)],
    )


async def tell(conn, post_id: Any) -> Set[str]:
    """Tells the people mentioned in this post and its replies, as far as these are published. Each one hears it once.
    Returns who was told. A failure never undoes what was written."""
    try:
        async with conn.transaction():
            rows = await conn.fetch(
                """
                UPDATE content_mentions n SET told_at = NOW()
                FROM forum_posts p JOIN communities c ON c.community_id = p.community_id
                WHERE n.post_id = $1 AND n.told_at IS NULL
                  AND p.post_id = n.post_id AND p.moderation_status = 'approved' AND NOT p.is_deleted AND c.is_active
                  AND (n.comment_id IS NULL OR EXISTS (
                      SELECT 1 FROM comments r WHERE r.comment_id = n.comment_id AND r.moderation_status = 'approved' AND NOT r.is_deleted))
                  AND (c.slug IS NULL OR EXISTS (
                      SELECT 1 FROM community_members m WHERE m.community_id = c.community_id AND m.user_id = n.user_id AND m.status = 'active'))
                RETURNING n.user_id, n.comment_id, p.title, c.community_id, c.name AS community_name,
                          CASE WHEN n.comment_id IS NULL THEN p.user_id
                               ELSE (SELECT r.user_id FROM comments r WHERE r.comment_id = n.comment_id) END AS writer_id
                """,
                post_id,
            )
        return {told for told in [await _tell_one(conn, post_id, row) for row in rows] if told}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the people mentioned in post {post_id}: {e}")
        return set()


async def _tell_one(conn, post_id: Any, mention: Dict[str, Any]) -> Optional[str]:
    writer, other = await person(conn, mention["writer_id"]), await person(conn, mention["user_id"])
    if not writer or not other or firewall_applies(writer, other) or await blocked_between(conn, writer["id"], other["id"]):
        return None
    reply = f"#reply-{mention['comment_id']}" if mention["comment_id"] else ""
    told = await NotificationService(conn).notify_user(str(other["id"]), NotificationType.COMMUNITY_MENTION, {
        "title": f"{writer['display_name']} mentioned you",
        "message": f"In \"{mention['title']}\", {mention['community_name']}.",
        "link": f"/community/{mention['community_id']}/posts/{post_id}{reply}",
    })
    return str(other["id"]) if told else None


async def forget(conn, user_id: Any) -> None:
    """When an account is deleted, their name also goes from what others wrote."""
    for table, key in (("forum_posts", "post_id"), ("comments", "comment_id")):
        rows = await conn.fetch(
            f"""
            SELECT t.{key} AS id, t.content, n.name, ARRAY(
                SELECT o.name FROM content_mentions o WHERE o.post_id = n.post_id AND o.comment_id IS NOT DISTINCT FROM n.comment_id
            ) AS names
            FROM content_mentions n JOIN {table} t ON t.{key} = n.{key}
            WHERE n.user_id = $1 AND (n.comment_id IS NULL) = $2
            """,
            user_id, table == "forum_posts",
        )
        for row in rows:
            text = _with_at(row["names"]).sub(lambda found: "@Deleted User" if found[1] == row["name"] else found[0], row["content"])
            await conn.execute(f"UPDATE {table} SET content = $2 WHERE {key} = $1", row["id"], text)
    await conn.execute("DELETE FROM content_mentions WHERE user_id = $1", user_id)
