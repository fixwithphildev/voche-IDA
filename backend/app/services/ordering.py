"""
Who is looking, and how that orders the blocks shown to them: matching place first, then
language, then audience, then newest.
"""
from typing import NamedTuple, Optional

from app.core.places import place_code_for
from app.schemas.blocks import Audience, Language


class Viewer(NamedTuple):
    place: Optional[str]
    language: Optional[str]
    audience: Optional[str]


def viewer_for(user: Optional[dict], place: Optional[str], language: Optional[str],
               audience: Optional[str]) -> Viewer:
    """What the query asks for wins; then the signed-in user's country and audience.
    This orders results only. It never decides what someone may see."""
    user = user or {}
    return Viewer(
        place=(place or "").strip().upper() or place_code_for(user.get("country")),
        language=language,
        audience=audience or user.get("audience"),
    )


async def viewer_of(conn, user: Optional[dict], place: Optional[str], language: Optional[Language],
                    audience: Optional[Audience]) -> Viewer:
    """viewer_for with a request's query parameters, reading the signed-in user's country and audience from the database."""
    profile = None
    if user:
        profile = dict(await conn.fetchrow("SELECT country, audience FROM users WHERE id = $1", user["id"]))
    return viewer_for(
        profile, place, language.value if language else None, audience.value if audience else None,
    )


def fit_order_sql(alias: str, first_arg: int) -> str:
    """ORDER BY for a table with place_codes, language, audience and created_at.
    The Viewer's three values are the query arguments from $first_arg on."""
    place, language, audience = (f"${first_arg + i}::text" for i in range(3))
    return (
        f"ORDER BY CASE WHEN {place} = ANY({alias}.place_codes) THEN 0 "
        f"WHEN {alias}.place_codes = '{{}}' THEN 1 ELSE 2 END, "
        f"CASE WHEN {alias}.language = {language} THEN 0 ELSE 1 END, "
        f"CASE WHEN {alias}.audience = {audience} OR {alias}.audience = 'everyone' THEN 0 ELSE 1 END, "
        f"{alias}.created_at DESC"
    )
