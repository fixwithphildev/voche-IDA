"""
Telling the members of a community about a new announcement.

They hear about it once, when it is published: at once for one a moderator writes, or after its approval. A later change
tells nobody again.
"""
import logging
from typing import Any, Collection

from app.schemas.notification import NotificationType
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def tell_members(conn, post_id: Any, leave_out: Collection[str] = ()) -> int:
    """Nothing happens for another kind of post, or in an open forum. leave_out: who just heard that they are mentioned.
    Not someone who blocked the writer. Returns how many were told. A failure never undoes what was written."""
    try:
        post = await conn.fetchrow(
            """
            UPDATE forum_posts p SET members_told_at = NOW()
            FROM communities c
            WHERE p.post_id = $1 AND p.post_type = 'announcement' AND p.members_told_at IS NULL
              AND p.moderation_status = 'approved' AND NOT p.is_deleted
              AND c.community_id = p.community_id AND c.slug IS NOT NULL AND c.is_active
            RETURNING p.title, p.user_id AS writer_id, c.community_id, c.name
            """,
            post_id,
        )
        if not post:
            return 0
        members = await conn.fetch(
            """
            SELECT m.user_id FROM community_members m JOIN users u ON u.id = m.user_id AND u.status = 'active'
            WHERE m.community_id = $1 AND m.status = 'active' AND m.user_id IS DISTINCT FROM $2::uuid AND m.user_id <> ALL($3::uuid[])
              AND NOT EXISTS (SELECT 1 FROM user_blocks b WHERE b.blocker_id = m.user_id AND b.blocked_id = $2::uuid)
            """,
            post["community_id"], post["writer_id"], list(leave_out),
        )
        return await NotificationService(conn).notify_bulk([str(row["user_id"]) for row in members], NotificationType.COMMUNITY_UPDATE, {
            "title": f"New announcement in {post['name']}",
            "message": post["title"],
            "link": f"/community/{post['community_id']}/posts/{post_id}",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the members about announcement {post_id}: {e}")
        return 0
