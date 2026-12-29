"""What a member finds on their home page: what is new in their communities, and the private link to their calendar."""
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from app.models.base_model import DBModel
from app.models.community_share_model import KINDS
from app.services.item_access import MY_COMMUNITIES_SQL

# For each kind: when it was published, its type, who wrote it, and when it is. An event that has been is no longer news
_NO_DAY = "NULL::date AS event_date, NULL::time AS event_time, NULL AS timezone"
_FEED = {
    "post": ("i.created_at", "i.post_type", "(SELECT u.display_name FROM users u WHERE u.id = i.user_id)", _NO_DAY, "TRUE"),
    "event": ("COALESCE(i.reviewed_at, i.created_at)", "i.type", "NULL", "i.event_date, i.event_time, i.timezone",
              "i.event_date >= CURRENT_DATE"),
    "resource": ("COALESCE(i.reviewed_at, i.created_at)", "i.type", "NULL", _NO_DAY, "TRUE"),
}


def _feed_of(kind: str, mine: str, only_mine: bool) -> str:
    k = KINDS[kind]
    published_at, type_, author, day, still_news = _FEED[kind]
    return f"""
        SELECT '{kind}' AS kind, i.{k.key} AS item_id, i.title, LEFT(i.{k.text}, 300) AS text, {type_} AS type,
               {author} AS author_name, {day}, i.community_id,
               home.slug IS NOT NULL AND i.community_id NOT IN {mine} AS is_shared,
               CASE WHEN i.community_id IN {mine} THEN {published_at} ELSE COALESCE(shared.at, {published_at}) END AS published_at
        FROM {k.table} i
        LEFT JOIN communities home ON home.community_id = i.community_id
        LEFT JOIN LATERAL (
            SELECT MIN(COALESCE(s.decided_at, s.created_at)) AS at FROM community_shares s
            WHERE s.{k.key} = i.{k.key} AND s.status = 'accepted'
              AND (s.shared_with IN {mine} {'' if only_mine else 'OR s.shared_with IS NULL'})
        ) shared ON TRUE
        WHERE {k.live} AND {still_news} AND (home.community_id IS NULL OR home.is_active)
          AND (i.community_id IN {mine} OR shared.at IS NOT NULL {'' if only_mine else 'OR home.slug IS NULL'})"""


class MemberHomeModel(DBModel):

    async def list_feed(self, user_id: Any, only_mine: bool, page: int, limit: int) -> Tuple[List[Dict[str, Any]], bool]:
        """Posts, events and resources, the latest first, and whether there are more: from the communities this person is
        in and what was shared with those. Without only_mine also what is for all of VOCHE."""
        mine = MY_COMMUNITIES_SQL.format(me="$1")
        rows = await self.conn.fetch(
            f"""
            SELECT f.*, c.name AS community_name, c.slug AS community_slug, c.short_name AS community_short_name,
                   c.colour AS community_colour, c.icon AS community_logo
            FROM ({' UNION ALL '.join(_feed_of(kind, mine, only_mine) for kind in KINDS)}) f
            LEFT JOIN communities c ON c.community_id = f.community_id
            ORDER BY f.published_at DESC, f.item_id OFFSET $2 LIMIT $3
            """,
            user_id, (page - 1) * limit, limit + 1,
        )
        return [dict(row) for row in rows[:limit]], len(rows) > limit

    async def get_calendar_link(self, user_id: Any) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow("SELECT link_id, created_at FROM calendar_links WHERE user_id = $1", user_id)
        return dict(row) if row else None

    async def new_calendar_link(self, user_id: Any) -> Dict[str, Any]:
        """The old one stops working."""
        return dict(await self.conn.fetchrow(
            """
            INSERT INTO calendar_links (user_id) VALUES ($1)
            ON CONFLICT (user_id) DO UPDATE SET link_id = uuid_generate_v4(), created_at = NOW()
            RETURNING link_id, created_at
            """,
            user_id,
        ))

    async def remove_calendar_link(self, user_id: Any) -> None:
        await self.conn.execute("DELETE FROM calendar_links WHERE user_id = $1", user_id)

    async def owner_of_calendar_link(self, link_id: UUID) -> Optional[str]:
        """Nobody while their account is suspended or closed."""
        found = await self.conn.fetchval(
            """
            SELECT u.id FROM calendar_links l JOIN users u ON u.id = l.user_id
            WHERE l.link_id = $1 AND u.is_active AND u.status = 'active'
            """,
            link_id,
        )
        return str(found) if found else None
