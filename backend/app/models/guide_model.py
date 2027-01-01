"""SQL for guides, their reviewers and the guides shown on a trial."""
from typing import Any, Dict, List, Optional, Sequence

from app.core.roles import HEALTH_WORKER
from app.models.topic_model import TopicModel, guide_label
from app.services.ordering import Viewer, fit_order_sql

# The columns an admin writes
FIELDS = (
    "title", "slug", "body_markdown", "reading_time_mins", "is_universal_trial_guide",
    "patient_coauthored", "status", "place_codes", "language", "audience",
)

WORDS_PER_MINUTE = 200

# How a health worker `u` with the profile `up` is named under a guide. What they do only if their profile is public
_NAMED = """
    u.id, u.display_name AS name,
    COALESCE(CASE WHEN COALESCE(up.profile_visibility, 'public') = 'public'
                  THEN NULLIF(btrim(up.specialization), '') END, 'Health worker') AS role_title
"""

# What a card shows. A card carries at most 10 topics (BlockTags).
_CARD = f"""
    g.id, g.slug, g.title, g.reading_time_mins, g.last_reviewed_at, g.is_universal_trial_guide,
    g.place_codes, g.language, g.audience, {guide_label('g')},
    ARRAY(SELECT bt.topic_id FROM block_topics bt
          WHERE bt.block_type = 'guide' AND bt.block_id = g.id ORDER BY bt.topic_id LIMIT 10) AS topic_ids
"""


def reading_time(body_markdown: str) -> int:
    """Whole minutes, at least 1."""
    return max(1, round(len(body_markdown.split()) / WORDS_PER_MINUTE))


class GuideModel:
    def __init__(self, conn):
        self.conn = conn

    async def listed(
        self, viewer: Viewer, status: str = "published",
        topic_id: Any = None, search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if search:
            search = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = await self.conn.fetch(
            f"""
            SELECT {_CARD} FROM guides g
            WHERE g.status = $1
              AND ($2::uuid IS NULL OR EXISTS (
                    SELECT 1 FROM block_topics bt
                    WHERE bt.block_type = 'guide' AND bt.block_id = g.id AND bt.topic_id = $2))
              AND ($3::text IS NULL OR g.title ILIKE $3 OR g.body_markdown ILIKE $3)
            {fit_order_sql('g', 4)}, g.title, g.id
            """,
            status, topic_id, search or None, *viewer,
        )
        return [dict(row) for row in rows]

    async def all_rows(self) -> List[Dict[str, Any]]:
        """Every guide, also drafts and archived ones, the last changed first. For admins."""
        rows = await self.conn.fetch(
            f"""
            SELECT {_CARD}, g.status, g.updated_at,
                   ARRAY(SELECT t.name FROM block_topics bt JOIN topics t ON t.id = bt.topic_id
                         WHERE bt.block_type = 'guide' AND bt.block_id = g.id ORDER BY t.name) AS topic_names,
                   ARRAY(SELECT u.display_name FROM guide_reviewers gr JOIN users u ON u.id = gr.user_id
                         WHERE gr.guide_id = g.id AND u.is_verified AND u.user_type = $1
                         ORDER BY u.display_name) AS reviewer_names
            FROM guides g ORDER BY g.updated_at DESC, g.id
            """,
            HEALTH_WORKER,
        )
        return [dict(row) for row in rows]

    async def possible_reviewers(self, search: Optional[str], limit: int = 20) -> List[Dict[str, Any]]:
        """Verified health workers whose name has these words."""
        if search:
            search = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = await self.conn.fetch(
            f"""
            SELECT {_NAMED}
            FROM users u LEFT JOIN user_profiles up ON up.user_id = u.id
            WHERE u.is_verified AND u.user_type = $1 AND u.status = 'active'
              AND ($2::text IS NULL OR u.display_name ILIKE $2)
            ORDER BY lower(u.display_name), u.id LIMIT $3
            """,
            HEALTH_WORKER, search or None, limit,
        )
        return [dict(row) for row in rows]

    async def for_trial(self, trial_id: Any, viewer: Viewer) -> List[Dict[str, Any]]:
        """The published guides pinned to the trial, in their order, then the other universal ones."""
        rows = await self.conn.fetch(
            f"""
            SELECT {_CARD} FROM guides g
            LEFT JOIN trial_guides tg ON tg.guide_id = g.id AND tg.trial_id = $1
            WHERE g.status = 'published' AND (tg.guide_id IS NOT NULL OR g.is_universal_trial_guide)
            {fit_order_sql('g', 2).replace('ORDER BY', 'ORDER BY tg.display_order NULLS LAST,')}, g.title, g.id
            """,
            trial_id, *viewer,
        )
        return [dict(row) for row in rows]

    async def detail(
        self, slug: Optional[str] = None, guide_id: Any = None, include_unpublished: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """One guide, found by slug or id, with its reviewers and topics."""
        column, value = ("slug", slug) if slug is not None else ("id", guide_id)
        row = await self.conn.fetchrow(
            f"SELECT {_CARD}, g.body_markdown, g.patient_coauthored, g.status, g.updated_at FROM guides g "
            f"WHERE g.{column} = $1 AND ($2 OR g.status = 'published')",
            value, include_unpublished,
        )
        if not row:
            return None
        return {
            **dict(row),
            "reviewers": await self.reviewers(row["id"]),
            "topics": await TopicModel(self.conn).of_block("guide", row["id"]),
        }

    async def reviewers(self, guide_id: Any) -> List[Dict[str, Any]]:
        """Only those who are still verified health workers are named."""
        rows = await self.conn.fetch(
            f"""
            SELECT {_NAMED}
            FROM guide_reviewers gr
            JOIN users u ON u.id = gr.user_id
            LEFT JOIN user_profiles up ON up.user_id = u.id
            WHERE gr.guide_id = $1 AND u.is_verified AND u.user_type = $2
            ORDER BY u.display_name, u.id
            """,
            guide_id, HEALTH_WORKER,
        )
        return [dict(row) for row in rows]

    async def all_verified_health_workers(self, user_ids: Sequence[Any]) -> bool:
        ids = list(set(user_ids))
        return len(ids) == await self.conn.fetchval(
            "SELECT COUNT(*) FROM users WHERE id = ANY($1::uuid[]) AND is_verified AND user_type = $2",
            ids, HEALTH_WORKER,
        )

    async def set_reviewers(self, guide_id: Any, user_ids: Sequence[Any]) -> None:
        await self.conn.execute("DELETE FROM guide_reviewers WHERE guide_id = $1", guide_id)
        await self.conn.execute(
            "INSERT INTO guide_reviewers (guide_id, user_id) SELECT $1, unnest($2::uuid[])",
            guide_id, list(set(user_ids)),
        )

    async def pin_to_trial(self, trial_id: Any, guide_ids: Sequence[Any]) -> bool:
        """Replace the trial's pinned guides, shown in the order given.
        False, changing nothing, unless every id is a published guide."""
        ids = list(dict.fromkeys(guide_ids))
        async with self.conn.transaction():
            found = await self.conn.fetchval(
                "SELECT COUNT(*) FROM guides WHERE id = ANY($1::uuid[]) AND status = 'published'", ids,
            )
            if found != len(ids):
                return False
            await self.conn.execute("DELETE FROM trial_guides WHERE trial_id = $1", trial_id)
            await self.conn.execute(
                "INSERT INTO trial_guides (trial_id, guide_id, display_order) "
                "SELECT $1, guide_id, position FROM unnest($2::uuid[]) WITH ORDINALITY AS u(guide_id, position)",
                trial_id, ids,
            )
        return True

    async def create(self, fields: Dict[str, Any], author_id: Any) -> Any:
        """The new guide's id."""
        values = {**fields, "reading_time_mins": fields["reading_time_mins"] or reading_time(fields["body_markdown"])}
        placeholders = ", ".join(f"${i}" for i in range(2, len(FIELDS) + 2))
        guide_id = await self.conn.fetchval(
            f"INSERT INTO guides (created_by, {', '.join(FIELDS)}) VALUES ($1, {placeholders}) RETURNING id",
            author_id, *[values[name] for name in FIELDS],
        )
        await self._date_first_publication(guide_id)
        return guide_id

    async def update(self, guide_id: Any, fields: Dict[str, Any]) -> bool:
        """Change the given columns. False if there is no such guide."""
        values = dict(fields)
        if "body_markdown" in values:
            values.setdefault("reading_time_mins", reading_time(values["body_markdown"]))
        names = [name for name in FIELDS if name in values]
        assignments = "".join(f"{name} = ${i}, " for i, name in enumerate(names, start=2))
        if values.get("mark_reviewed"):
            assignments += "last_reviewed_at = NOW(), "
        found = await self.conn.fetchval(
            f"UPDATE guides SET {assignments}updated_at = NOW() WHERE id = $1 RETURNING id",
            guide_id, *[values[name] for name in names],
        )
        if found and "status" in values:
            await self._date_first_publication(guide_id)
        return bool(found)

    async def _date_first_publication(self, guide_id: Any) -> None:
        await self.conn.execute(
            "UPDATE guides SET last_reviewed_at = NOW() "
            "WHERE id = $1 AND status = 'published' AND last_reviewed_at IS NULL",
            guide_id,
        )
