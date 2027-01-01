"""One search across topics, trials, guides, reviews, requests and events."""
import unicodedata
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.connections import get_connection
from app.api.middleware.auth_middleware import auth_middleware_optional
from app.models.search_model import GROUPS, SearchModel, read_query
from app.models.topic_model import TopicModel
from app.schemas.blocks import Audience, Language
from app.schemas.search import SearchHit, SearchResults
from app.services.ordering import viewer_of
from app.services.request_service import audiences_for

router = APIRouter(prefix="/search", tags=["Search"])

_MAX_QUERY = 200
_SUGGESTIONS = 6
_LANGUAGES = {language.value for language in Language}


def _clean(q: str) -> str:
    """One form for accented letters, no NUL bytes (the database refuses them), trimmed and cut short."""
    return unicodedata.normalize("NFC", q.replace("\x00", ""))[:_MAX_QUERY].strip()


def _hit(block_type: str, row: dict) -> SearchHit:
    return SearchHit(
        block_type=block_type, id=row["id"], title=row["title"], summary=row["summary"], url=row["url"],
        topic_ids=list(row["topic_ids"])[:10], place_codes=row["place_codes"], audience=row["audience"],
        language=row["language"] if row["language"] in _LANGUAGES else "en", trust_label=row["trust_label"],
    )


@router.get("", response_model=SearchResults)
async def search(
    q: str = Query("", description=f"Only the first {_MAX_QUERY} characters are used"),
    place: Optional[str] = Query(
        None, max_length=20, pattern=r"^[A-Za-z0-9_\- ]*$", description="A place code, such as KE or EAST_AFRICA",
    ),
    language: Optional[Language] = None,
    audience: Optional[Audience] = None,
    limit: int = Query(5, ge=1, le=20, description="Items in each group"),
    current_user: Optional[dict] = Depends(auth_middleware_optional),
    conn=Depends(get_connection),
):
    """Matches grouped by kind, empty groups left out. With nothing to show, suggested topics."""
    q = _clean(q)
    place = (place or "").strip().upper() or None
    groups = []
    # A single character, bare punctuation or only filler words ("studies near me") are not searched for
    named_place, _, words = read_query(q)
    if len(q) >= 2 and (named_place or words):
        model = SearchModel(conn)
        viewer = await viewer_of(conn, current_user, place, language, audience)
        filters = {"place": place, "language": language.value if language else None}
        # Who may see which Requests comes from who is signed in; the query parameter can only narrow it
        audiences = audiences_for(current_user) if current_user else ["everyone"]
        if audience:
            wanted = {audience.value, "everyone"}
            audiences = [a for a in (wanted if audiences is None else audiences) if a in wanted]
        for block_type, label in GROUPS:
            if block_type == "request":
                rows, total = await model.requests(q, audiences, limit, **filters)
            else:
                rows, total = await model.blocks(
                    block_type, q, viewer, limit, audience=audience.value if audience else None, **filters,
                )
            if rows:
                # see_all_url stays empty: no directory page reads a search query from its address yet
                groups.append({
                    "block_type": block_type, "label": label,
                    "items": [_hit(block_type, row) for row in rows], "total": total,
                })

    suggestions = []
    if not groups:
        topics = await TopicModel(conn).listed()
        suggestions = ([t for t in topics if t["is_featured"]] or topics)[:_SUGGESTIONS]
    return {"query": q, "groups": groups, "suggestions": suggestions}
