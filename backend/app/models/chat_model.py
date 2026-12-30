"""
SQL for chats and their messages. The rules (who may start, join and write in a chat) are in
services/chat_service.py and services/messaging_rules.py.
"""
from typing import Any, Dict, List, Optional, Sequence

from app.models.moderation_model import OPEN_REPORT_STATUSES


def direct_key(a_id: Any, b_id: Any) -> str:
    """The two people of a direct chat, in order: one chat per pair (and per Request)."""
    first, second = sorted((str(a_id), str(b_id)))
    return f"{first}:{second}"


# A chat as one member sees it: their role and unread count, the Request it's about or the community it belongs to, and
# the last message
_CHAT_FOR_MEMBER = """
    SELECT c.*, m.role AS my_role, m.joined_at, m.last_read_at, m.is_quiet,
           r.title AS request_title, r.status AS request_status, r.posted_by_user_id AS request_author_id,
           g.slug AS community_slug, g.name AS community_name, g.is_group AS community_is_group,
           g.finished_at AS community_finished_at, gm.role AS community_role,
           CASE WHEN gm.muted_until > NOW() THEN gm.muted_until END AS community_muted_until,
           (SELECT COUNT(*) FROM chat_members x WHERE x.channel_id = c.id) AS member_count,
           (SELECT COUNT(*) FROM direct_messages dm
             WHERE dm.channel_id = c.id AND NOT dm.is_deleted AND dm.sender_id IS DISTINCT FROM $1
               AND dm.created_at > COALESCE(m.last_read_at, m.joined_at)) AS unread,
           lm.id AS last_id, lm.body AS last_body, lm.file_count AS last_file_count, lm.is_deleted AS last_deleted,
           lm.sender_id AS last_sender_id, lm.created_at AS last_created_at
    FROM chat_members m
    JOIN chat_channels c ON c.id = m.channel_id
    LEFT JOIN requests r ON r.id = c.request_id
    LEFT JOIN communities g ON g.community_id = c.community_id
    LEFT JOIN community_members gm ON gm.community_id = c.community_id AND gm.user_id = m.user_id AND gm.status = 'active'
    LEFT JOIN LATERAL (
        SELECT id, body, file_count, is_deleted, sender_id, created_at FROM direct_messages
        WHERE channel_id = c.id ORDER BY created_at DESC, id DESC LIMIT 1
    ) lm ON TRUE
    WHERE m.user_id = $1
"""

_MESSAGE = """
    SELECT dm.*, u.display_name AS sender_name, u.user_type AS sender_type, u.is_verified AS sender_verified,
           (SELECT json_agg(json_build_object('id', f.id, 'file_name', f.file_name, 'content_type', f.content_type, 'file_size', f.file_size)
                            ORDER BY f.created_at, f.id) FROM message_files f WHERE f.message_id = dm.id) AS files
    FROM direct_messages dm
    LEFT JOIN users u ON u.id = dm.sender_id
"""


class ChatModel:
    def __init__(self, conn):
        self.conn = conn

    # ------------------------------------------------------------------
    # Chats and members
    # ------------------------------------------------------------------
    async def find_direct(self, a_id: Any, b_id: Any, request_id: Optional[str]) -> Optional[str]:
        channel_id = await self.conn.fetchval(
            """
            SELECT id FROM chat_channels
            WHERE channel_type = 'direct' AND direct_key = $1 AND request_id IS NOT DISTINCT FROM $2::uuid
            """,
            direct_key(a_id, b_id), request_id,
        )
        return str(channel_id) if channel_id else None

    async def create_direct(self, creator_id: Any, other_id: Any, request_id: Optional[str]) -> str:
        """Create the chat with both people in it, or return the one another request just created."""
        channel_id = await self.conn.fetchval(
            """
            INSERT INTO chat_channels (channel_type, request_id, direct_key, created_by)
            VALUES ('direct', $1, $2, $3)
            ON CONFLICT (direct_key, (COALESCE(request_id, '00000000-0000-0000-0000-000000000000'::uuid)))
                WHERE channel_type = 'direct'
            DO NOTHING
            RETURNING id
            """,
            request_id, direct_key(creator_id, other_id), creator_id,
        )
        if not channel_id:
            return await self.find_direct(creator_id, other_id, request_id)
        await self.add_members(str(channel_id), [creator_id, other_id])
        return str(channel_id)

    async def create_group(self, owner_id: Any, request_id: Optional[str], title: str) -> str:
        """The group chat of a Request, or (without one) one that a member starts."""
        channel_id = await self.conn.fetchval(
            """
            INSERT INTO chat_channels (channel_type, request_id, title, created_by)
            VALUES (CASE WHEN $1::uuid IS NULL THEN 'member_group' ELSE 'group_chat' END, $1, $2, $3) RETURNING id
            """,
            request_id, title, owner_id,
        )
        await self.conn.execute(
            "INSERT INTO chat_members (channel_id, user_id, role) VALUES ($1, $2, 'owner')", channel_id, owner_id,
        )
        return str(channel_id)

    async def add_members(self, channel_id: str, user_ids: Sequence[Any]) -> None:
        await self.conn.executemany(
            "INSERT INTO chat_members (channel_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
            [(channel_id, user_id) for user_id in user_ids],
        )

    async def remove_member(self, channel_id: str, user_id: Any) -> bool:
        result = await self.conn.execute(
            "DELETE FROM chat_members WHERE channel_id = $1 AND user_id = $2", channel_id, user_id,
        )
        return result.endswith(" 1")

    async def pass_on(self, channel_ids: Sequence[Any]) -> None:
        """The group chats that nobody runs any more go to who has been in them longest."""
        await self.conn.execute(
            """
            UPDATE chat_members m SET role = 'owner' FROM (
                SELECT DISTINCT ON (one.channel_id) one.channel_id, one.user_id FROM chat_members one
                WHERE one.channel_id = ANY($1::uuid[])
                  AND NOT EXISTS (SELECT 1 FROM chat_members o WHERE o.channel_id = one.channel_id AND o.role = 'owner')
                ORDER BY one.channel_id, one.joined_at, one.user_id
            ) next WHERE m.channel_id = next.channel_id AND m.user_id = next.user_id
            """,
            list(channel_ids),
        )

    async def leave_groups(self, user_id: Any) -> None:
        """Out of the chats of communities and the group chats of members: their account is deleted."""
        rows = await self.conn.fetch(
            """
            DELETE FROM chat_members m USING chat_channels c
            WHERE c.id = m.channel_id AND c.channel_type IN ('community_chat', 'member_group') AND m.user_id = $1
            RETURNING c.id, c.channel_type
            """,
            user_id,
        )
        await self.pass_on([row["id"] for row in rows if row["channel_type"] == "member_group"])

    async def drop_if_empty(self, channel_id: str) -> List[str]:
        """Nobody can read a group chat that everyone left, so it goes. Not while a report about it is open.
        Returns the keys of its files: delete them from the storage once this is saved."""
        if await self.conn.fetchval(
            """
            SELECT EXISTS (SELECT 1 FROM chat_members WHERE channel_id = $1)
                OR EXISTS (SELECT 1 FROM content_reports r JOIN direct_messages d ON d.id = r.target_id
                           WHERE r.target_type = 'message' AND d.channel_id = $1 AND r.status = ANY($2::text[]))
            """,
            channel_id, list(OPEN_REPORT_STATUSES),
        ):
            return []
        keys = await self.conn.fetch(
            "SELECT f.file_key FROM message_files f JOIN direct_messages d ON d.id = f.message_id WHERE d.channel_id = $1", channel_id,
        )
        await self.conn.execute("DELETE FROM chat_channels WHERE id = $1", channel_id)
        return [row["file_key"] for row in keys]

    async def rename(self, channel_id: str, title: str) -> None:
        await self.conn.execute("UPDATE chat_channels SET title = $2 WHERE id = $1", channel_id, title)

    async def lock(self, channel_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow("SELECT * FROM chat_channels WHERE id = $1 FOR UPDATE", channel_id)
        return dict(row) if row else None

    async def for_member(self, user_id: str, channel_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """The member's chats, most recent first; or one chat, if they are in it."""
        if channel_id:
            rows = await self.conn.fetch(f"{_CHAT_FOR_MEMBER} AND c.id = $2", user_id, channel_id)
        else:
            rows = await self.conn.fetch(
                f"{_CHAT_FOR_MEMBER} ORDER BY COALESCE(c.last_message_at, c.created_at) DESC, c.id", user_id,
            )
        return [dict(row) for row in rows]

    async def members(self, channel_ids: Sequence[Any]) -> Dict[str, List[Dict[str, Any]]]:
        """Members of each chat: the owner first, then by when they joined."""
        found: Dict[str, List[Dict[str, Any]]] = {str(cid): [] for cid in channel_ids}
        if not channel_ids:
            return found
        rows = await self.conn.fetch(
            """
            SELECT cm.channel_id, cm.role, cm.joined_at, u.id, u.display_name, u.user_type, u.is_verified,
                   u.audience, u.status
            FROM chat_members cm JOIN users u ON u.id = cm.user_id
            WHERE cm.channel_id = ANY($1::uuid[])
            ORDER BY (cm.role = 'owner') DESC, cm.joined_at, u.id
            """,
            list(channel_ids),
        )
        for row in rows:
            item = dict(row)
            found[str(item.pop("channel_id"))].append(item)
        return found

    async def is_member(self, channel_id: str, user_id: Any) -> bool:
        return bool(await self.conn.fetchval(
            "SELECT 1 FROM chat_members WHERE channel_id = $1 AND user_id = $2", channel_id, user_id,
        ))

    async def who_hears(self, channel_id: Any) -> Dict[bool, List[str]]:
        """The ids of everyone in the chat. True: those who made it quiet."""
        found: Dict[bool, List[str]] = {False: [], True: []}
        for row in await self.conn.fetch("SELECT user_id, is_quiet FROM chat_members WHERE channel_id = $1", channel_id):
            found[row["is_quiet"]].append(str(row["user_id"]))
        return found

    async def set_quiet(self, channel_id: str, user_id: Any, quiet: bool) -> bool:
        result = await self.conn.execute(
            "UPDATE chat_members SET is_quiet = $3 WHERE channel_id = $1 AND user_id = $2", channel_id, user_id, quiet,
        )
        return result.endswith(" 1")

    async def mark_read(self, channel_id: str, user_id: Any) -> None:
        await self.conn.execute(
            "UPDATE chat_members SET last_read_at = clock_timestamp() WHERE channel_id = $1 AND user_id = $2",
            channel_id, user_id,
        )

    async def unread_total(self, user_id: str) -> Dict[str, int]:
        """Without the chats this person made quiet."""
        row = await self.conn.fetchrow(
            """
            SELECT COALESCE(SUM(unread), 0)::int AS unread, COUNT(*) FILTER (WHERE unread > 0)::int AS chats
            FROM (
                SELECT (SELECT COUNT(*) FROM direct_messages dm
                         WHERE dm.channel_id = m.channel_id AND NOT dm.is_deleted
                           AND dm.sender_id IS DISTINCT FROM $1
                           AND dm.created_at > COALESCE(m.last_read_at, m.joined_at)) AS unread
                FROM chat_members m WHERE m.user_id = $1 AND NOT m.is_quiet
            ) per_chat
            """,
            user_id,
        )
        return {"unread": row["unread"], "chats": row["chats"]}

    async def chats_started_today(self, user_id: Any) -> int:
        return await self.conn.fetchval(
            "SELECT COUNT(*) FROM chat_channels WHERE created_by = $1 AND created_at > NOW() - INTERVAL '1 day'",
            user_id,
        )

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    async def add_message(self, channel_id: str, sender_id: Any, body: str, files: Sequence[tuple] = ()) -> Dict[str, Any]:
        """files: (key, name, content type, size) of each."""
        message_id = await self.conn.fetchval(
            """
            INSERT INTO direct_messages (channel_id, sender_id, body, file_count, created_at)
            VALUES ($1, $2, $3, $4, clock_timestamp()) RETURNING id
            """,
            channel_id, sender_id, body, len(files),
        )
        await self.conn.executemany(
            "INSERT INTO message_files (message_id, file_key, file_name, content_type, file_size) VALUES ($1, $2, $3, $4, $5)",
            [(message_id, *file) for file in files],
        )
        await self.conn.execute(
            "UPDATE chat_channels SET last_message_at = clock_timestamp() WHERE id = $1", channel_id,
        )
        return await self.message(str(message_id))

    async def message(self, message_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(f"{_MESSAGE} WHERE dm.id = $1", message_id)
        return dict(row) if row else None

    async def messages(self, channel_id: str, before: Optional[str], limit: int) -> List[Dict[str, Any]]:
        """Up to `limit` messages before the given one (or the latest), oldest first."""
        rows = await self.conn.fetch(
            f"""
            SELECT * FROM (
                {_MESSAGE}
                WHERE dm.channel_id = $1
                  AND ($2::uuid IS NULL OR (dm.created_at, dm.id) <
                       (SELECT created_at, id FROM direct_messages WHERE id = $2::uuid))
                ORDER BY dm.created_at DESC, dm.id DESC
                LIMIT {int(limit)}
            ) page ORDER BY created_at, id
            """,
            channel_id, before,
        )
        return [dict(row) for row in rows]

    async def delete_message(self, message_id: str) -> None:
        """The sender takes it back: the text is removed, a 'message deleted' line stays."""
        await self.conn.execute(
            "UPDATE direct_messages SET is_deleted = TRUE, body = '', deleted_at = NOW() WHERE id = $1", message_id,
        )

    async def file(self, file_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            """
            SELECT f.*, dm.channel_id, dm.sender_id, dm.is_deleted
            FROM message_files f JOIN direct_messages dm ON dm.id = f.message_id WHERE f.id = $1
            """,
            file_id,
        )
        return dict(row) if row else None

    async def drop_files(self, message_id: Optional[Any] = None, sender_id: Optional[Any] = None) -> List[str]:
        """The files nobody needs any more, of one message or of everything someone sent: the message is deleted, or their
        account is. Not while a report about the message is open: the VOCHE Team has to see what it is about.
        Returns their keys: delete them from the storage once this is saved."""
        rows = await self.conn.fetch(
            """
            DELETE FROM message_files WHERE id IN (
                SELECT f.id FROM message_files f
                JOIN direct_messages dm ON dm.id = f.message_id LEFT JOIN users u ON u.id = dm.sender_id
                WHERE (dm.id = $1::uuid OR dm.sender_id = $2::uuid) AND (dm.is_deleted OR u.status = 'deleted')
                  AND NOT EXISTS (SELECT 1 FROM content_reports r WHERE r.target_type = 'message' AND r.target_id = dm.id
                                  AND r.status = ANY($3::text[]))
            ) RETURNING file_key
            """,
            message_id, sender_id, list(OPEN_REPORT_STATUSES),
        )
        return [row["file_key"] for row in rows]

    async def files_sent_today(self, sender_id: Any) -> int:
        return await self.conn.fetchval(
            "SELECT COALESCE(SUM(file_count), 0) FROM direct_messages WHERE sender_id = $1 AND created_at > NOW() - INTERVAL '1 day'",
            sender_id,
        )

    async def sent_recently(self, sender_id: Any, seconds: int) -> int:
        return await self.conn.fetchval(
            "SELECT COUNT(*) FROM direct_messages WHERE sender_id = $1 AND created_at > NOW() - make_interval(secs => $2)",
            sender_id, seconds,
        )
