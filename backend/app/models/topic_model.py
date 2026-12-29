"""
SQL for topics, the blocks linked to them and who follows them.

BLOCKS is the one place that says which rows of each block the public may see. A new block
type is one more entry: its query returns the columns named there, for the topic in $1.
"""
import json
from typing import Any, Dict, List, NamedTuple, Optional, Sequence

from app.models.request_model import RequestModel
from app.schemas.blocks import Language
from app.schemas.topics import BlockHit, BlockSection
from app.services.ordering import Viewer, fit_order_sql

_LANGUAGES = {language.value for language in Language}

# The fields an admin writes
FIELDS = (
    "name", "slug", "topic_type", "plain_summary", "key_facts", "is_featured",
    "place_codes", "language", "audience",
)

# Topics are written by admins
_TOPIC_TRUST_LABEL = "expert_reviewed"


class Block(NamedTuple):
    section: str  # its key in the hub
    url: str      # where one of them is shown
    table: str = ""
    id_column: str = ""
    query: str = ""  # empty for Requests, which are only read through RequestModel


def _linked(block_type: str, id_column: str) -> str:
    return (f"JOIN block_topics bt ON bt.block_type = '{block_type}' AND bt.block_id = {id_column} "
            "AND bt.topic_id = $1")


BLOCKS: Dict[str, Block] = {
    "trial": Block(
        "trials", "/trials", "clinical_trials", "trial_id",
        f"""
        SELECT t.trial_id AS id, t.title, t.summary, t.place_codes, t.language, t.audience,
               t.trust_label, t.created_at,
               jsonb_build_object('status', t.status, 'phase', t.phase) AS meta
        FROM clinical_trials t {_linked('trial', 't.trial_id')}
        WHERE t.status <> 'Draft'
        """,
    ),
    "request": Block("requests", "/requests"),
    "event": Block(
        "events", "/events", "events", "event_id",
        f"""
        SELECT e.event_id AS id, e.title, e.description AS summary, e.place_codes, e.language, e.audience,
               'verified_organisation' AS trust_label, e.created_at,
               jsonb_build_object('date', e.event_date) AS meta
        FROM events e {_linked('event', 'e.event_id')}
        WHERE e.approval_status = 'approved' AND e.status IS DISTINCT FROM 'cancelled' AND e.event_date >= CURRENT_DATE
        """,
    ),
    # Resources have no place or audience: they are for anywhere and everyone
    "resource": Block(
        "resources", "/resources", "resources", "resource_id",
        f"""
        SELECT r.resource_id AS id, r.title, r.description AS summary, '{{}}'::text[] AS place_codes,
               r.language, 'everyone' AS audience, 'expert_reviewed' AS trust_label, r.created_at,
               jsonb_build_object('type', r.type) AS meta
        FROM resources r {_linked('resource', 'r.resource_id')}
        WHERE r.approval_status = 'approved'
        """,
    ),
}


def _topic(row: Any) -> Dict[str, Any]:
    topic = dict(row)
    if isinstance(topic["key_facts"], str):
        topic["key_facts"] = json.loads(topic["key_facts"])
    topic["trust_label"] = _TOPIC_TRUST_LABEL
    return topic


class TopicModel:
    def __init__(self, conn):
        self.conn = conn

    async def listed(self, featured: Optional[bool] = None) -> List[Dict[str, Any]]:
        rows = await self.conn.fetch(
            "SELECT * FROM topics WHERE $1::boolean IS NULL OR is_featured = $1 "
            "ORDER BY is_featured DESC, name",
            featured,
        )
        return [_topic(row) for row in rows]

    async def by_slug(self, slug: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow("SELECT * FROM topics WHERE slug = $1", slug)
        return _topic(row) if row else None

    async def exists(self, topic_id: str) -> bool:
        return bool(await self.conn.fetchval("SELECT 1 FROM topics WHERE id = $1", topic_id))

    async def create(self, fields: Dict[str, Any]) -> Dict[str, Any]:
        values = {**fields, "key_facts": json.dumps(fields["key_facts"])}
        placeholders = ", ".join(f"${i}" for i in range(1, len(FIELDS) + 1))
        row = await self.conn.fetchrow(
            f"INSERT INTO topics ({', '.join(FIELDS)}) VALUES ({placeholders}) RETURNING *",
            *[values[name] for name in FIELDS],
        )
        return _topic(row)

    async def update(self, topic_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        values = dict(fields)
        if "key_facts" in values:
            values["key_facts"] = json.dumps(values["key_facts"])
        names = [name for name in FIELDS if name in values]
        assignments = "".join(f"{name} = ${i}, " for i, name in enumerate(names, start=2))
        row = await self.conn.fetchrow(
            f"UPDATE topics SET {assignments}updated_at = NOW() WHERE id = $1 RETURNING *",
            topic_id, *[values[name] for name in names],
        )
        return _topic(row) if row else None

    async def is_following(self, user_id: Any, topic_id: Any) -> bool:
        return bool(await self.conn.fetchval(
            "SELECT 1 FROM user_topic_interests WHERE user_id = $1 AND topic_id = $2", user_id, topic_id,
        ))

    async def follow(self, user_id: Any, topic_id: str) -> None:
        await self.conn.execute(
            "INSERT INTO user_topic_interests (user_id, topic_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
            user_id, topic_id,
        )

    async def unfollow(self, user_id: Any, topic_id: str) -> None:
        await self.conn.execute(
            "DELETE FROM user_topic_interests WHERE user_id = $1 AND topic_id = $2", user_id, topic_id,
        )

    async def set_links(self, topic_id: str, block_type: str, block_ids: Sequence[Any]) -> bool:
        """Replace the topic's links of one type. False, changing nothing, if any id doesn't exist."""
        block = BLOCKS[block_type]
        ids = list(dict.fromkeys(block_ids))
        async with self.conn.transaction():
            found = await self.conn.fetchval(
                f"SELECT COUNT(*) FROM {block.table} WHERE {block.id_column} = ANY($1::uuid[])", ids,
            )
            if found != len(ids):
                return False
            await self.conn.execute(
                "DELETE FROM block_topics WHERE topic_id = $1 AND block_type = $2", topic_id, block_type,
            )
            await self.conn.execute(
                "INSERT INTO block_topics (block_type, block_id, topic_id) "
                "SELECT $2, unnest($3::uuid[]), $1", topic_id, block_type, ids,
            )
        return True

    async def hub_section(
        self, topic_id: Any, block_type: str, viewer: Viewer, limit: int = 3,
        request_audiences: Optional[Sequence[str]] = ("everyone",),
    ) -> BlockSection:
        """The first blocks of one type for a topic, and how many there are in all.
        request_audiences is who may see which Requests (None: all of them). It comes from who is
        signed in, never from the viewer's audience, which anyone can set."""
        block = BLOCKS[block_type]
        if not block.query:
            return await self._requests(topic_id, block, viewer, limit, request_audiences)
        rows = await self.conn.fetch(
            f"SELECT b.*, COUNT(*) OVER () AS total FROM ({block.query}) b "
            f"{fit_order_sql('b', 2)}, b.id LIMIT {int(limit)}",
            topic_id, *viewer,
        )
        items = [
            BlockHit(
                block_type=block_type, id=row["id"], title=row["title"], summary=row["summary"],
                url=f"{block.url}/{row['id']}", meta=json.loads(row["meta"]),
                place_codes=row["place_codes"], audience=row["audience"], trust_label=row["trust_label"],
                language=row["language"] if row["language"] in _LANGUAGES else "en",
            )
            for row in rows
        ]
        return BlockSection(items=items, total=rows[0]["total"] if rows else 0)

    async def _requests(self, topic_id, block, viewer, limit, audiences) -> BlockSection:
        rows, total = await RequestModel(self.conn).listed(
            audiences=audiences, topic_id=str(topic_id), page_size=limit,
        )
        items = [
            BlockHit(
                block_type="request", id=row["id"], title=row["title"], summary=row["description"],
                url=f"{block.url}/{row['id']}",
                meta={"request_type": row["request_type"],
                      "deadline": row["deadline_at"].isoformat() if row["deadline_at"] else None},
                topic_ids=row["topic_ids"][:10], place_codes=row["place_codes"], language=row["language"],
                audience=row["target_audience"], trust_label=row["trust_label"],
            )
            for row in rows
        ]
        return BlockSection(items=items, total=total)
