"""
Reads global_search_index (migration 011). Requests are not in it: they come from
RequestModel.listed, so their visibility rules always apply.
"""
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.core.places import COUNTRY_CODES
from app.models.request_model import RequestModel
from app.services.ordering import Viewer, fit_order_sql

# In the order the groups are shown
GROUPS = (
    ("topic", "Topics"),
    ("trial", "Trials"),
    ("guide", "Guides"),
    ("experience_review", "Reviews"),
    ("request", "Requests"),
    ("event", "Events"),
)

# Words that say little about what someone is looking for, ignored when matching word by word
_FILLER = frozenset(
    "an and are for in is me my near of on the to with about study studies trial trials "
    "de des du el en la las le les los para pour un une".split()
)

_trigram: Optional[bool] = None  # whether pg_trgm is installed, asked once


async def _has_trigram(conn) -> bool:
    global _trigram
    if _trigram is None:
        _trigram = bool(await conn.fetchval("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'"))
    return _trigram


def split_place(q: str) -> Tuple[Optional[str], str]:
    """The code of the first country named in the query (longest names first), and the other words."""
    for name in sorted(COUNTRY_CODES, key=len, reverse=True):
        pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
        if re.search(pattern, q, re.IGNORECASE):
            return COUNTRY_CODES[name], re.sub(pattern, " ", q, flags=re.IGNORECASE)
    return None, q


def without_filler(q: str) -> str:
    """The query without its country name and filler words; the whole query if that leaves nothing."""
    rest = re.sub(
        r"\w+", lambda m: "" if m[0].lower() in _FILLER else m[0], split_place(q)[1],
    )
    return " ".join(rest.split()) if any(c.isalnum() for c in rest) else q


def any_word(q: str) -> str:
    """The words of the query as "one or two or three", for websearch_to_tsquery."""
    words = re.findall(r"\w+", q.lower())
    return " or ".join(dict.fromkeys(w for w in words if len(w) > 1 and w != "or"))


class SearchModel:
    def __init__(self, conn):
        self.conn = conn

    async def blocks(
        self, block_type: str, q: str, viewer: Viewer, limit: int, place: Optional[str] = None,
        language: Optional[str] = None, audience: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """The best matches of one block type and how many match. place, language and audience filter;
        the viewer only orders.

        A country named in the query puts its blocks first; filler words ("trial", "the") are dropped.
        Blocks with every remaining word (or a title close to them) come first. Only if there are
        none, blocks with any of the words: "HIV pill trial Kenya" still finds the HIV trials."""
        named_place = split_place(q)[0]
        text = without_filler(q)
        # A leading minus would mean "everything without this word"
        for words in (re.sub(r"(?<!\S)-+", "", text), any_word(text)):
            if not words:
                continue
            rows = await self._matching(
                block_type, words, text, named_place, viewer, limit, place, language, audience,
            )
            if rows:
                items = [{**dict(row), "id": row["block_id"], "summary": row["plain_summary"]} for row in rows]
                return items, rows[0]["total"]
        return [], 0

    async def _matching(
        self, block_type, words, text, named_place, viewer, limit, place, language, audience,
    ) -> Sequence[Any]:
        if await _has_trigram(self.conn):
            title_match, similarity, title_arg = "i.title % $3", "similarity(i.title, $3)", text
        else:
            title_match, similarity = "i.title ILIKE $3", "0"
            title_arg = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        # The trigger on events cannot see a date pass, so past events are left out here
        upcoming = (
            "AND EXISTS (SELECT 1 FROM events e WHERE e.event_id = i.block_id AND e.event_date >= CURRENT_DATE)"
            if block_type == "event" else ""
        )
        # The index has no created_at: "newest" means the entry written last
        return await self.conn.fetch(
            f"""
            SELECT b.*, COUNT(*) OVER () AS total FROM (
                SELECT i.*, i.updated_at AS created_at,
                       ts_rank(i.search_vector, tsq) + {similarity} AS rank
                FROM global_search_index i, websearch_to_tsquery('simple', search_unaccent($2)) tsq
                WHERE i.block_type = $1 AND (i.search_vector @@ tsq OR {title_match})
                  AND ($4::text IS NULL OR i.place_codes = '{{}}' OR $4 = ANY(i.place_codes))
                  AND ($5::text IS NULL OR i.language = $5)
                  AND ($6::text IS NULL OR i.audience IN ($6, 'everyone'))
                  {upcoming}
            ) b
            {fit_order_sql('b', 8).replace('ORDER BY',
                'ORDER BY CASE WHEN $7::text = ANY(b.place_codes) THEN 0 ELSE 1 END, b.rank DESC,')}, b.block_id
            LIMIT {int(limit)}
            """,
            block_type, words, title_arg, place, language, audience, named_place, *viewer,
        )

    async def requests(
        self, q: str, audiences: Optional[Sequence[str]], limit: int,
        place: Optional[str] = None, language: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        rows, total = await RequestModel(self.conn).listed(
            audiences=audiences, search=q, place=place, language=language, page_size=limit,
        )
        items = [
            {**row, "summary": row["description"], "url": f"/requests/{row['id']}",
             "audience": row["target_audience"]}
            for row in rows
        ]
        return items, total
