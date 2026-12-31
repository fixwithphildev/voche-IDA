"""SQL for experience reviews and the consent records behind them."""
from typing import Any, Dict, Optional

from app.models.base_model import DBModel
from app.schemas.reviews import ReviewCreate

CONSENT_TYPE = "experience_review"
CONSENT_VERSION = "v1"

_DIMENSIONS = ("communication", "burden", "travel", "support", "overall")
_RATINGS = tuple(f"{name}_rating" for name in _DIMENSIONS)

# What anyone may see of a review ($1 is the reader's id or NULL; add the WHERE from $2 on).
# The author is only ever a name.
_PUBLIC = f"""
    SELECT COALESCE(r.author_id = $1::uuid, FALSE) AS is_mine, r.id, {", ".join(f"r.{name}" for name in _RATINGS)},
           r.review_text, r.participation_date, r.enrolled_via_voche, r.trust_label,
           r.side_effect_flagged, r.created_at,
           CASE WHEN r.is_anonymous_public THEN 'Anonymous participant'
                ELSE COALESCE(u.display_name, 'Deleted User') END AS author_name
    FROM experience_reviews r LEFT JOIN users u ON u.id = r.author_id
"""

# The reviews anyone may see (their trial must be visible too)
_IS_PUBLISHED = "r.moderation_status = 'published'"


class ReviewModel(DBModel):
    async def create(self, trial_id: Any, user: Dict[str, Any], review: ReviewCreate) -> str:
        """Save the consent record and the review together. A second review of the same trial
        raises asyncpg.UniqueViolationError and saves neither."""
        async with self.conn.transaction():
            consent_id = await self.conn.fetchval(
                "INSERT INTO user_consents (user_id, consent_type, version, granted) "
                "VALUES ($1, $2, $3, TRUE) RETURNING id",
                user["id"], CONSENT_TYPE, CONSENT_VERSION,
            )
            enrolled = await self.conn.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM trial_referrals
                    WHERE trial_id = $1 AND patient_user_id = $2 AND status = 'enrolled'
                )
                """,
                trial_id, user["id"],
            )
            values = {
                "trial_id": trial_id, "author_id": user["id"], "consent_id": consent_id,
                **{name: getattr(review, name) for name in _RATINGS},
                "review_text": review.review_text, "participation_date": review.participation_date,
                "is_anonymous_public": review.is_anonymous_public, "language": review.language.value,
                "enrolled_via_voche": enrolled,
            }
            placeholders = ", ".join(f"${i}" for i in range(1, len(values) + 1))
            return str(await self.conn.fetchval(
                f"INSERT INTO experience_reviews ({', '.join(values)}) VALUES ({placeholders}) RETURNING id",
                *values.values(),
            ))

    async def mark_side_effect(self, review_id: str) -> None:
        await self.conn.execute("UPDATE experience_reviews SET side_effect_flagged = TRUE WHERE id = $1", review_id)

    async def get(self, review_id: str, viewer_id: Any = None) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(f"{_PUBLIC} WHERE r.id = $2", viewer_id, review_id)
        return dict(row) if row else None

    async def published_one(self, review_id: Any) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            f"SELECT r.trial_id, r.review_text FROM experience_reviews r WHERE r.id = $1 AND {_IS_PUBLISHED}",
            review_id,
        )
        return dict(row) if row else None

    async def published(self, trial_id: Any, limit: int, offset: int, viewer_id: Any = None) -> Dict[str, Any]:
        """A page of a trial's published reviews, newest first, with the count and averages of all of them."""
        where = f"WHERE r.trial_id = $1 AND {_IS_PUBLISHED}"
        averages = ", ".join(f"ROUND(AVG(r.{name}_rating), 1)::float8 AS {name}" for name in _DIMENSIONS)
        totals = dict(await self.conn.fetchrow(
            f"SELECT COUNT(*) AS count, {averages} FROM experience_reviews r {where}", trial_id,
        ))
        rows = await self.conn.fetch(
            f"{_PUBLIC} WHERE r.trial_id = $2 AND {_IS_PUBLISHED} "
            "ORDER BY r.created_at DESC, r.id LIMIT $3 OFFSET $4", viewer_id, trial_id, limit, offset,
        )
        return {"reviews": [dict(row) for row in rows], "count": totals.pop("count"), "averages": totals}
