"""
SQL for topics, the blocks linked to them and who follows them.

BLOCKS is the one place that says which rows of each block the public may see. A new block
type is one more entry: its query returns the columns named there, for the topics in $1.
Events and resources of a community stay there, unless they were shared with all of VOCHE (shown_in).
"""
import json
from typing import Any, Dict, List, NamedTuple, Optional, Sequence

from app.core.roles import HEALTH_WORKER
from app.models.community_share_model import shown_in
from app.models.request_model import RequestModel
from app.schemas.blocks import Language
from app.schemas.topics import BlockHit, BlockSection
from app.services.ordering import Viewer, fit_order_sql

_LANGUAGES = {language.value for language in Language}

# The fields an admin writes
FIELDS = (
    "name", "slug", "topic_type", "plain_summary", "key_facts", "is_featured", "is_published",
    "place_codes", "language", "audience",
)

MOST_TOPICS = 10  # of one block, as in BlockTags


class Block(NamedTuple):
    section: str  # its key in the hub
    url: str      # where one of them is shown
    table: str = ""
    id_column: str = ""
    query: str = ""  # empty for Requests, which are only read through RequestModel
    # For the admins who choose what belongs to a topic. `b` is the table
    public: str = ""  # which rows anyone may see
    note: str = ""    # what tells two rows with almost the same title apart


def guide_label(alias: str) -> str:
    """A guide's trust label counts only while a reviewer can be named: a verified health worker."""
    return (f"CASE WHEN EXISTS (SELECT 1 FROM guide_reviewers gr JOIN users u ON u.id = gr.user_id "
            f"WHERE gr.guide_id = {alias}.id AND u.is_verified AND u.user_type = '{HEALTH_WORKER}') "
            f"THEN {alias}.trust_label END AS trust_label")


def _linked(block_type: str, id_column: str) -> str:
    """True for a block linked to any of the topics in $1."""
    return (f"EXISTS (SELECT 1 FROM block_topics bt WHERE bt.block_type = '{block_type}' "
            f"AND bt.block_id = {id_column} AND bt.topic_id = ANY($1::uuid[]))")


def _public(alias: str) -> Dict[str, str]:
    """Which rows of each table anyone may see."""
    return {
        "trial": f"{alias}.status <> 'Draft'",
        "guide": f"{alias}.status = 'published'",
        "event": (f"{alias}.approval_status = 'approved' AND {alias}.status IS DISTINCT FROM 'cancelled' "
                  f"AND {alias}.event_date >= CURRENT_DATE AND {shown_in('event', alias, None)}"),
        "resource": f"{alias}.approval_status = 'approved' AND {shown_in('resource', alias, None)}",
    }


BLOCKS: Dict[str, Block] = {
    "trial": Block(
        "trials", "/trials", "clinical_trials", "trial_id",
        f"""
        SELECT t.trial_id AS id, t.title, t.summary, t.place_codes, t.language, t.audience,
               t.trust_label, t.created_at,
               jsonb_build_object('status', t.status, 'phase', t.phase) AS meta
        FROM clinical_trials t
        WHERE {_linked('trial', 't.trial_id')}
          AND {_public('t')['trial']}
        """,
        _public("b")["trial"], "concat_ws(' · ', b.status, NULLIF(b.phase, ''), NULLIF(b.sponsor, ''))",
    ),
    "guide": Block(
        "guides", "/guides", "guides", "id",
        # The summary is the first line of plain text, skipping headings and lists
        f"""
        SELECT g.id, g.title, left(substring(g.body_markdown from '(?n)^[^#>|*`[:space:]-].*$'), 200) AS summary,
               g.place_codes, g.language, g.audience, {guide_label('g')}, g.created_at, g.slug,
               jsonb_build_object('reading_time_mins', g.reading_time_mins) AS meta
        FROM guides g
        WHERE {_linked('guide', 'g.id')}
          AND {_public('g')['guide']}
        """,
        _public("b")["guide"], "NULL",
    ),
    # A review belongs to the topics of its trial, so it is never linked by itself (no table)
    "experience_review": Block(
        "reviews", "/trials", query=f"""
        SELECT r.id, 'Review of ' || c.title AS title, left(r.review_text, 200) AS summary,
               r.place_codes, r.language, r.audience, r.trust_label, r.created_at,
               r.trial_id || '#reviews' AS slug,
               jsonb_build_object('overall_rating', r.overall_rating) AS meta
        FROM experience_reviews r JOIN clinical_trials c ON c.trial_id = r.trial_id
        WHERE {_linked('trial', 'r.trial_id')}
          AND r.moderation_status = 'published' AND c.status <> 'Draft'
        """,
    ),
    "request": Block("requests", "/requests"),
    "event": Block(
        "events", "/events", "events", "event_id",
        f"""
        SELECT e.event_id AS id, e.title, e.description AS summary, e.place_codes, e.language, e.audience,
               NULL AS trust_label, e.created_at,
               jsonb_build_object('date', e.event_date) AS meta
        FROM events e
        WHERE {_linked('event', 'e.event_id')}
          AND {_public('e')['event']}
        """,
        _public("b")["event"], "to_char(b.event_date, 'FMDD Mon YYYY')",
    ),
    # Resources have no place or audience: they are for anywhere and everyone
    "resource": Block(
        "resources", "/resources", "resources", "resource_id",
        f"""
        SELECT r.resource_id AS id, r.title, r.description AS summary, '{{}}'::text[] AS place_codes,
               r.language, 'everyone' AS audience, NULL AS trust_label, r.created_at,
               jsonb_build_object('type', r.type) AS meta
        FROM resources r
        WHERE {_linked('resource', 'r.resource_id')}
          AND {_public('r')['resource']}
        """,
        _public("b")["resource"], "b.type",
    ),
}


def _topic(row: Any) -> Dict[str, Any]:
    topic = dict(row)
    if isinstance(topic["key_facts"], str):
        topic["key_facts"] = json.loads(topic["key_facts"])
    return topic


class TopicModel:
    def __init__(self, conn):
        self.conn = conn

    async def listed(self, featured: Optional[bool] = None) -> List[Dict[str, Any]]:
        rows = await self.conn.fetch(
            "SELECT * FROM topics WHERE is_published AND ($1::boolean IS NULL OR is_featured = $1) "
            "ORDER BY is_featured DESC, name",
            featured,
        )
        return [_topic(row) for row in rows]

    async def all_rows(self) -> List[Dict[str, Any]]:
        """Every topic, also drafts and hidden ones, with its followers and how much belongs to it. For admins."""
        rows = await self.conn.fetch(
            "SELECT t.*, (SELECT COUNT(*) FROM user_topic_interests i WHERE i.topic_id = t.id) AS followers "
            "FROM topics t ORDER BY lower(t.name), t.id",
        )
        topics = {row["id"]: {**_topic(row), "links": {}} for row in rows}
        for block_type, block in BLOCKS.items():
            if not block.table:
                continue
            for row in await self.conn.fetch(
                f"SELECT bt.topic_id, COUNT(*) AS linked FROM block_topics bt "
                f"JOIN {block.table} b ON b.{block.id_column} = bt.block_id "
                f"WHERE bt.block_type = $1 GROUP BY bt.topic_id", block_type,
            ):
                if row["topic_id"] in topics:
                    topics[row["topic_id"]]["links"][block_type] = row["linked"]
        return list(topics.values())

    async def by_slug(self, slug: str, include_hidden: bool = False) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow("SELECT * FROM topics WHERE slug = $1 AND (is_published OR $2)", slug, include_hidden)
        return _topic(row) if row else None

    async def by_id(self, topic_id: Any) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow("SELECT * FROM topics WHERE id = $1 AND is_published", topic_id)
        return _topic(row) if row else None

    async def of_block(self, block_type: str, block_id: Any) -> List[Dict[str, Any]]:
        """The public topics one block belongs to, by name."""
        rows = await self.conn.fetch(
            "SELECT t.* FROM topics t JOIN block_topics bt ON bt.topic_id = t.id "
            "WHERE bt.block_type = $1 AND bt.block_id = $2 AND t.is_published ORDER BY t.name",
            block_type, block_id,
        )
        return [_topic(row) for row in rows]

    async def set_block_topics(self, block_type: str, block_id: Any, topic_ids: Sequence[Any]) -> bool:
        """Replace the topics of one block. False, changing nothing, if any topic doesn't exist."""
        ids = list(dict.fromkeys(topic_ids))
        async with self.conn.transaction():
            if await self.conn.fetchval("SELECT COUNT(*) FROM topics WHERE id = ANY($1::uuid[])", ids) != len(ids):
                return False
            await self.conn.execute(
                "DELETE FROM block_topics WHERE block_type = $1 AND block_id = $2", block_type, block_id,
            )
            await self.conn.execute(
                "INSERT INTO block_topics (block_type, block_id, topic_id) "
                "SELECT $1, $2, unnest($3::uuid[])", block_type, block_id, ids,
            )
        return True

    async def exists(self, topic_id: str, public: bool = False) -> bool:
        return bool(await self.conn.fetchval("SELECT 1 FROM topics WHERE id = $1 AND (is_published OR NOT $2)", topic_id, public))

    async def create(self, fields: Dict[str, Any]) -> Dict[str, Any]:
        values = {**fields, "key_facts": json.dumps(fields["key_facts"])}
        placeholders = ", ".join(f"${i}" for i in range(1, len(FIELDS) + 1))
        row = await self.conn.fetchrow(
            f"INSERT INTO topics ({', '.join(FIELDS)}) VALUES ({placeholders}) RETURNING *",
            *[values[name] for name in FIELDS],
        )
        return _topic(row)

    async def add_trials_by_name(self, topic_id: Any) -> None:
        """Trials whose condition has the name of the topic, as in migration 059. New trials: trial_sync_service.py."""
        await self.conn.execute(
            """
            INSERT INTO block_topics (block_type, block_id, topic_id)
            SELECT 'trial', c.trial_id, t.id
            FROM topics t JOIN clinical_trials c ON lower(t.name) = lower(c.disease_area)
                OR lower(t.name) IN (
                    SELECT lower(area) FROM jsonb_array_elements_text(
                        CASE WHEN jsonb_typeof(c.metadata -> 'areas') = 'array' THEN c.metadata -> 'areas' ELSE '[]'::jsonb END
                    ) AS area)
            WHERE t.id = $1
            ON CONFLICT DO NOTHING
            """,
            topic_id,
        )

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

    async def link_choices(
        self, topic_id: Any, block_type: str, linked: bool, search: Optional[str], limit: int, offset: int,
    ) -> Dict[str, Any]:
        """What belongs to the topic, or (linked=False) what is public and could be added to it. For admins."""
        block = BLOCKS[block_type]
        if search:
            search = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = await self.conn.fetch(
            f"""
            SELECT b.{block.id_column} AS id, b.title, {block.note} AS note, ({block.public}) AS is_public,
                   COUNT(*) OVER () AS total
            FROM {block.table} b
            WHERE EXISTS (SELECT 1 FROM block_topics bt WHERE bt.block_type = $2 AND bt.block_id = b.{block.id_column}
                          AND bt.topic_id = $1) = $3
              AND ($3 OR ({block.public}))
              AND ($4::text IS NULL OR b.title ILIKE $4)
            ORDER BY lower(b.title), b.{block.id_column} LIMIT $5 OFFSET $6
            """,
            topic_id, block_type, linked, search or None, limit, offset,
        )
        return {"items": [dict(row) for row in rows], "total": rows[0]["total"] if rows else 0}

    async def public_title(self, block_type: str, block_id: Any) -> Optional[str]:
        """Its title, or None if the public can't see it."""
        block = BLOCKS[block_type]
        return await self.conn.fetchval(
            f"SELECT b.title FROM {block.table} b WHERE b.{block.id_column} = $1 AND ({block.public})", block_id,
        )

    async def add_link(self, topic_id: Any, block_type: str, block_id: Any) -> bool:
        """False, changing nothing, if it is in as many topics as it can be."""
        others = await self.conn.fetchval(
            "SELECT COUNT(*) FROM block_topics WHERE block_type = $1 AND block_id = $2 AND topic_id <> $3",
            block_type, block_id, topic_id,
        )
        if others >= MOST_TOPICS:
            return False
        await self.conn.execute(
            "INSERT INTO block_topics (block_type, block_id, topic_id) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
            block_type, block_id, topic_id,
        )
        return True

    async def remove_link(self, topic_id: Any, block_type: str, block_id: Any) -> Optional[str]:
        """The title of what was taken out, or None if it wasn't in the topic."""
        block = BLOCKS[block_type]
        return await self.conn.fetchval(
            f"""
            WITH gone AS (DELETE FROM block_topics WHERE topic_id = $1 AND block_type = $2 AND block_id = $3 RETURNING block_id)
            SELECT b.title FROM gone JOIN {block.table} b ON b.{block.id_column} = gone.block_id
            """,
            topic_id, block_type, block_id,
        )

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
        return await self.linked_blocks([topic_id], block_type, viewer, limit)

    async def linked_blocks(
        self, topic_ids: Sequence[Any], block_type: str, viewer: Viewer, limit: int = 3,
    ) -> BlockSection:
        """The visible blocks of one type that share any of the topics. Not for Requests."""
        block = BLOCKS[block_type]
        rows = await self.conn.fetch(
            f"SELECT b.*, COUNT(*) OVER () AS total FROM ({block.query}) b "
            f"{fit_order_sql('b', 2)}, b.id LIMIT {int(limit)}",
            list(topic_ids), *viewer,
        )
        items = [
            BlockHit(
                block_type=block_type, id=row["id"], title=row["title"], summary=row["summary"],
                url=f"{block.url}/{row.get('slug') or row['id']}", meta=json.loads(row["meta"]),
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
