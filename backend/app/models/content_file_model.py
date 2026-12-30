"""The files of posts and replies. Who may open one: api/v1/community.py."""
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.models.moderation_model import OPEN_REPORT_STATUSES

NewFile = Tuple[str, str, str, int]  # its key in the storage, name, content type and size

# What everyone who can read the text sees of its files. {which}: a condition on f
FILES_SQL = """(
    SELECT json_agg(json_build_object('id', f.id, 'file_name', f.file_name, 'content_type', f.content_type, 'file_size', f.file_size)
                    ORDER BY f.created_at, f.id) FROM content_files f WHERE {which}) AS files"""

# Who wrote the text a file is in: with content_files f, forum_posts p and (LEFT JOIN) comments r
_WRITER = "CASE WHEN f.comment_id IS NULL THEN p.user_id ELSE r.user_id END"


def listed(value: Any) -> List[Dict[str, Any]]:
    """What FILES_SQL found."""
    return json.loads(value) if value else []


class ContentFileModel:
    def __init__(self, conn):
        self.conn = conn

    async def add(self, files: Sequence[NewFile], post_id: Any, comment_id: Any = None) -> List[Dict[str, Any]]:
        return [dict(await self.conn.fetchrow(
            """
            INSERT INTO content_files (post_id, comment_id, file_key, file_name, content_type, file_size) VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING id, file_name, content_type, file_size
            """,
            post_id, comment_id, *file,
        )) for file in files]

    async def added_today(self, writer_id: Any) -> int:
        return await self.conn.fetchval(
            f"""
            SELECT COUNT(*) FROM content_files f JOIN forum_posts p USING (post_id) LEFT JOIN comments r ON r.comment_id = f.comment_id
            WHERE {_WRITER} = $1 AND f.created_at > NOW() - INTERVAL '1 day'
            """,
            writer_id,
        )

    async def find(self, file_id: Any) -> Optional[Dict[str, Any]]:
        """A file with the text it is in: who wrote that, and whether it is published."""
        row = await self.conn.fetchrow(
            f"""
            SELECT f.*, {_WRITER} AS user_id,
                   CASE WHEN f.comment_id IS NULL THEN p.moderation_status ELSE r.moderation_status END AS moderation_status,
                   p.is_deleted OR COALESCE(r.is_deleted, FALSE) AS is_deleted
            FROM content_files f JOIN forum_posts p USING (post_id) LEFT JOIN comments r ON r.comment_id = f.comment_id WHERE f.id = $1
            """,
            file_id,
        )
        return dict(row) if row else None

    async def drop(self, post_id: Any = None, writer_id: Any = None) -> List[str]:
        """The files nobody needs any more, of one discussion or of everything someone wrote: the text is deleted, or their
        account is. Not while a report about the text is open: the VOCHE Team has to see what it is about.
        Returns their keys: delete them from the storage once this is saved."""
        rows = await self.conn.fetch(
            f"""
            DELETE FROM content_files WHERE id IN (
                SELECT f.id FROM content_files f
                JOIN forum_posts p USING (post_id) LEFT JOIN comments r ON r.comment_id = f.comment_id
                LEFT JOIN users u ON u.id = {_WRITER}
                WHERE (p.post_id = $1::uuid OR u.id = $2::uuid)
                  AND (p.is_deleted OR p.moderation_status = 'removed' OR r.is_deleted OR r.moderation_status = 'removed' OR u.status = 'deleted')
                  AND NOT EXISTS (
                      SELECT 1 FROM content_reports o WHERE o.target_type = CASE WHEN f.comment_id IS NULL THEN 'post' ELSE 'comment' END
                        AND o.target_id = COALESCE(f.comment_id, f.post_id) AND o.status = ANY($3::text[]))
            ) RETURNING file_key
            """,
            post_id, writer_id, list(OPEN_REPORT_STATUSES),
        )
        return [row["file_key"] for row in rows]
