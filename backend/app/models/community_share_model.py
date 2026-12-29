"""
What the communities share with each other and with all of VOCHE (migration 045): the database part.
Who may do what: services/community_share_service.py. Who can read a shared item: services/item_access.py.
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.models.base_model import DBModel


@dataclass(frozen=True)
class Kind:
    """Something that can be shared. published: others may see the item (i)."""
    table: str
    key: str
    author: str
    text: str
    published: str
    cancelled: str = "FALSE"
    announcement: str = "FALSE"

    @property
    def live(self) -> str:
        """It can still be shared, and is still worth deciding about."""
        return f"{self.published} AND NOT {self.cancelled}"


KINDS: Dict[str, Kind] = {
    "post": Kind("forum_posts", "post_id", "user_id", "content", "i.moderation_status = 'approved' AND NOT i.is_deleted",
                 announcement="(i.post_type IS NOT DISTINCT FROM 'announcement')"),
    "event": Kind("events", "event_id", "created_by", "description", "i.approval_status = 'approved'",
                  cancelled="(i.status IS NOT DISTINCT FROM 'cancelled')"),
    "resource": Kind("resources", "resource_id", "submitted_by", "description", "i.approval_status = 'approved'"),
}

_SHARES = " UNION ALL ".join(
    f"""
    SELECT s.*, '{name}' AS kind, i.{kind.key} AS item_id, i.title, LEFT(i.{kind.text}, 1000) AS text,
           i.{kind.author} AS author_id, {'i.event_date' if name == 'event' else 'NULL::date'} AS event_date,
           {kind.announcement} AS is_announcement, ({kind.live}) AS is_live
    FROM community_shares s JOIN {kind.table} i ON i.{kind.key} = s.{kind.key}"""
    for name, kind in KINDS.items()
)
# With the names of both sides. A closed community neither shares nor receives anything, until it opens again
_WITH_NAMES = f"""
    SELECT x.*, home.name AS from_name, home.slug AS from_slug, target.name AS to_name, target.slug AS to_slug,
           sharer.display_name AS shared_by_name
    FROM ({_SHARES}) x
    JOIN communities home ON home.community_id = x.shared_from AND home.is_active
    LEFT JOIN communities target ON target.community_id = x.shared_with
    LEFT JOIN users sharer ON sharer.id = x.shared_by
    WHERE (x.shared_with IS NULL OR target.is_active)
"""


def shown_in(kind: str, item: str, place: Optional[str]) -> str:
    """SQL for the items (item: their table or its alias) of a community and those shared with it. place: a parameter with
    the community, or None for what is for all of VOCHE."""
    key, here = KINDS[kind].key, f"= {place}" if place else "IS NULL"
    return f"""({item}.community_id {here} OR EXISTS (
        SELECT 1 FROM community_shares s JOIN communities home ON home.community_id = s.shared_from AND home.is_active
        WHERE s.{key} = {item}.{key} AND s.status = 'accepted' AND s.shared_with {here}))"""


class CommunityShareModel(DBModel):

    async def find_item(self, kind: str, item_id: Any, lock: bool = False) -> Optional[Dict[str, Any]]:
        k = KINDS[kind]
        row = await self.conn.fetchrow(
            f"SELECT i.{k.key} AS item_id, i.title, i.{k.author} AS author_id, i.community_id, "
            f"{k.announcement} AS is_announcement, ({k.live}) AS is_live "
            f"FROM {k.table} i WHERE i.{k.key} = $1 {'FOR UPDATE' if lock else ''}",
            item_id,
        )
        return dict(row) if row else None

    async def places_of(self, kind: str, item_id: Any) -> List[Dict[str, Any]]:
        """Where others can read it, or decide about it. Nothing while it isn't published or its community is closed."""
        k = KINDS[kind]
        rows = await self.conn.fetch(
            f"""
            SELECT s.shared_with, s.status, home.name, home.slug
            FROM community_shares s JOIN {k.table} i ON i.{k.key} = s.{k.key}
            JOIN communities home ON home.community_id = s.shared_from AND home.is_active
            WHERE s.{k.key} = $1 AND s.status <> 'declined' AND {k.published}
            """,
            item_id,
        )
        return [dict(row) for row in rows]

    async def of_item(self, kind: str, item_id: Any) -> List[Dict[str, Any]]:
        rows = await self.conn.fetch(
            f"{_WITH_NAMES} AND x.{KINDS[kind].key} = $1 ORDER BY x.shared_with IS NOT NULL, LOWER(target.name)", item_id
        )
        return [dict(row) for row in rows]

    async def list_received(self, community_id: Optional[Any]) -> List[Dict[str, Any]]:
        """What others shared with this community, or with all of VOCHE (None). What waits comes first."""
        rows = await self.conn.fetch(
            f"""
            {_WITH_NAMES} AND x.is_live AND x.status <> 'declined' AND x.shared_with IS NOT DISTINCT FROM $1::uuid
            ORDER BY x.status = 'pending' DESC, CASE WHEN x.status = 'pending' THEN x.created_at END, x.decided_at DESC
            """,
            community_id,
        )
        return [dict(row) for row in rows]

    async def count_waiting(self, community_id: Optional[Any]) -> int:
        return await self.conn.fetchval(
            f"SELECT COUNT(*) FROM ({_WITH_NAMES} AND x.is_live AND x.status = 'pending' AND x.shared_with IS NOT DISTINCT FROM $1::uuid) waiting",
            community_id,
        )

    async def list_news(self, page: int, limit: int) -> Dict[str, Any]:
        """The announcements that communities shared with all of VOCHE, the latest first. For everyone, also visitors."""
        news = f"{_WITH_NAMES} AND x.is_live AND x.status = 'accepted' AND x.shared_with IS NULL AND x.is_announcement"
        total = await self.conn.fetchval(f"SELECT COUNT(*) FROM ({news}) news")
        rows = await self.conn.fetch(
            f"""
            SELECT news.item_id AS post_id, news.shared_from AS community_id, news.title, LEFT(news.text, 400) AS text,
                   news.decided_at AS published_at, news.from_name AS community_name, news.from_slug AS community_slug,
                   c.short_name AS community_short_name, c.colour AS community_colour, c.icon AS community_logo
            FROM ({news}) news JOIN communities c ON c.community_id = news.shared_from
            ORDER BY news.decided_at DESC, news.share_id OFFSET $1 LIMIT $2
            """,
            (page - 1) * limit, limit,
        )
        return {
            "data": [dict(row) for row in rows],
            "meta": {"total": total, "page": page, "limit": limit, "pages": (total + limit - 1) // limit},
        }

    async def get(self, share_id: Any) -> Optional[Dict[str, Any]]:
        """Locked, so that two people don't decide about it at the same time."""
        if not await self.conn.fetchval("SELECT 1 FROM community_shares WHERE share_id = $1 FOR UPDATE", share_id):
            return None
        row = await self.conn.fetchrow(f"{_WITH_NAMES} AND x.share_id = $1", share_id)
        return dict(row) if row else None

    async def add(self, kind: str, item: Dict[str, Any], shared_with: Optional[Any], user_id: Any, accepted: bool) -> Any:
        return await self.conn.fetchval(
            f"""
            INSERT INTO community_shares ({KINDS[kind].key}, shared_from, shared_with, shared_by, status, decided_by, decided_at)
            VALUES ($1, $2, $3, $4, CASE WHEN $5 THEN 'accepted' ELSE 'pending' END,
                    CASE WHEN $5 THEN $4::uuid END, CASE WHEN $5 THEN NOW() END)
            RETURNING share_id
            """,
            item["item_id"], item["community_id"], shared_with, user_id, accepted,
        )

    async def decide(self, share_id: Any, accepted: bool, user_id: Any) -> None:
        await self.conn.execute(
            "UPDATE community_shares SET status = $2, decided_by = $3, decided_at = NOW() WHERE share_id = $1",
            share_id, "accepted" if accepted else "declined", user_id,
        )

    async def remove(self, share_id: Any) -> None:
        await self.conn.execute("DELETE FROM community_shares WHERE share_id = $1", share_id)

    async def end_all(self, community_id: Any) -> int:
        """Everything this community shared or received."""
        done = await self.conn.execute("DELETE FROM community_shares WHERE $1 IN (shared_from, shared_with)", community_id)
        return int(done.split()[-1])
