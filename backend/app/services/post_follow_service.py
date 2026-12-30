"""
Following a discussion: a notification when someone replies.

Who wrote the discussion, or a reply in it, follows it until they stop. Everyone else who can read it can follow it too.
There is one unread notification for each discussion: more replies only change its text.
"""
import logging
from typing import Any, Collection, Dict

from app.schemas.notification import NotificationType
from app.services.community_space_service import READABLE_SQL
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

# Whether the person {me} follows the discussion fp
FOLLOWS_SQL = ("COALESCE((SELECT f.following FROM post_follows f WHERE f.post_id = fp.post_id AND f.user_id = {me}::uuid), "
               "fp.user_id = {me}::uuid, FALSE)")


async def follow(conn, post_id: Any, user_id: Any, following: bool) -> None:
    await conn.execute(
        "INSERT INTO post_follows (post_id, user_id, following) VALUES ($1, $2, $3) "
        "ON CONFLICT (post_id, user_id) DO UPDATE SET following = EXCLUDED.following",
        post_id, user_id, following,
    )


async def joined(conn, post_id: Any, user_id: Any) -> None:
    """They wrote a reply, so they follow it. Not when they stopped before."""
    await conn.execute(
        "INSERT INTO post_follows (post_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING", post_id, user_id,
    )


async def tell(conn, post_id: Any, leave_out: Collection[str] = ()) -> None:
    """Tells who follows it about the replies that are published now, once for each reply.
    leave_out: who just heard that they are mentioned. A failure never undoes what was written."""
    try:
        async with conn.transaction():
            replies = await conn.fetch(
                """
                UPDATE comments r SET followers_told_at = NOW()
                FROM forum_posts p JOIN communities c ON c.community_id = p.community_id
                WHERE r.post_id = $1 AND r.followers_told_at IS NULL AND r.moderation_status = 'approved' AND NOT r.is_deleted
                  AND p.post_id = r.post_id AND p.moderation_status = 'approved' AND NOT p.is_deleted AND c.is_active
                RETURNING r.comment_id, r.user_id AS writer_id, p.title, p.community_id
                """,
                post_id,
            )
        for reply in replies:
            await _tell_about(conn, post_id, reply, leave_out)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell who follows post {post_id}: {e}")


async def _tell_about(conn, post_id: Any, reply: Dict[str, Any], leave_out: Collection[str]) -> None:
    """Not someone who blocked its writer, or can't read the community any more."""
    followers = await conn.fetch(
        f"""
        SELECT u.id, p.user_id = u.id AS is_author, n.notification_id AS unread_id, f.new_replies,
               (SELECT w.display_name FROM users w WHERE w.id = $2) AS writer
        FROM forum_posts p
        JOIN communities c ON c.community_id = p.community_id
        JOIN users u ON u.id = p.user_id OR u.id IN (SELECT user_id FROM post_follows WHERE post_id = p.post_id)
        LEFT JOIN post_follows f ON f.post_id = p.post_id AND f.user_id = u.id
        LEFT JOIN notifications n ON n.notification_id = f.notification_id AND NOT n.read
        WHERE p.post_id = $1 AND u.id <> $2 AND u.id <> ALL($3::uuid[]) AND COALESCE(f.following, TRUE) AND u.status = 'active'
          AND (u.platform_role IN ('admin', 'security') OR {READABLE_SQL.format(me='u.id')})
          AND NOT EXISTS (SELECT 1 FROM user_blocks b WHERE b.blocker_id = u.id AND b.blocked_id = $2)
        """,
        post_id, reply["writer_id"], list(leave_out),
    )
    for follower in followers:
        where = f"to your post \"{reply['title']}\"" if follower["is_author"] else f"in \"{reply['title']}\""
        replies = 1 + (follower["new_replies"] if follower["unread_id"] else 0)
        notification_id = follower["unread_id"]
        if replies > 1:
            await conn.execute(
                "UPDATE notifications SET message = $2, created_at = NOW() WHERE notification_id = $1",
                notification_id, f"{replies} new replies {where}.",
            )
        else:
            told = await NotificationService(conn).notify_user(str(follower["id"]), NotificationType.COMMUNITY_REPLY, {
                "message": f"{follower['writer'] or 'Someone'} replied {where}.",
                "link": f"/community/{reply['community_id']}/posts/{post_id}#reply-{reply['comment_id']}",
            })
            if not told:
                continue
            notification_id = told["notification_id"]
        await conn.execute(
            "INSERT INTO post_follows (post_id, user_id, notification_id, new_replies) VALUES ($1, $2, $3, $4) "
            "ON CONFLICT (post_id, user_id) DO UPDATE SET notification_id = $3, new_replies = $4",
            post_id, follower["id"], notification_id, replies,
        )
