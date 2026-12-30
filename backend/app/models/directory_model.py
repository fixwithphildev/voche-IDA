"""The people directory (migration 046): the database part. Who sees whom, and what is checked: services/directory_service.py."""
import json
from typing import Any, Dict, List, Optional

from app.models.base_model import DBModel

TEXTS = ("role_title", "country", "about", "languages", "topics", "link")

# Their organisations, unless they turned off "Show my organisations". A company account always shows its company.
_ORGANISATIONS = """
    LEFT JOIN LATERAL (
        SELECT json_agg(json_build_object('id', o.org_id, 'name', o.org_name) ORDER BY LOWER(o.org_name), o.org_id) AS list,
               array_agg(o.org_id) AS ids, string_agg(o.org_name, ' ') AS names
        FROM organizations o
        WHERE (EXISTS (SELECT 1 FROM organization_members m WHERE m.org_id = o.org_id AND m.user_id = u.id AND m.status = 'approved')
               AND NOT EXISTS (SELECT 1 FROM user_profiles up WHERE up.user_id = u.id AND NOT up.show_organization))
           OR (u.user_type = 'industry' AND EXISTS (
               SELECT 1 FROM verifications v
               WHERE v.user_id = u.id AND v.organisation_id = o.org_id AND v.target_type = 'corporate_rep' AND v.status = 'approved'))
    ) org ON TRUE
"""
_PERSON = f"""
    u.id AS user_id, u.display_name, u.avatar, u.user_type, u.is_verified,
    {', '.join('d.' + text for text in TEXTS)}, org.list AS organisations
"""
# As services/company_gate.py: an approved account, for a company that is verified
_COMPANY_READY = """
    (SELECT v.status = 'approved' AND c.verification_status = 'verified'
     FROM verifications v JOIN organizations c ON c.org_id = v.organisation_id
     WHERE v.user_id = u.id AND v.target_type = 'corporate_rep' ORDER BY v.created_at DESC LIMIT 1) IS TRUE
"""
# $1: who is looking, $2: they are a company, $3: they are a patient or caregiver
_VISIBLE = f"""
    FROM directory_profiles d JOIN users u ON u.id = d.user_id {_ORGANISATIONS}
    WHERE d.status = 'listed' AND u.status = 'active' AND u.deletion_scheduled_at IS NULL
      AND (u.user_type IS DISTINCT FROM 'industry' OR {_COMPANY_READY})
      AND (u.id = $1 OR (
          NOT EXISTS (SELECT 1 FROM user_blocks b WHERE (b.blocker_id = u.id AND b.blocked_id = $1)
                                                     OR (b.blocker_id = $1 AND b.blocked_id = u.id))
          AND NOT ($2::boolean AND u.audience IS NOT DISTINCT FROM 'patient')
          AND NOT ($3::boolean AND u.user_type IS NOT DISTINCT FROM 'industry')))
"""


class DirectoryModel(DBModel):
    @staticmethod
    def _row(row: Any) -> Dict[str, Any]:
        data = dict(row)
        data["organisations"] = json.loads(data["organisations"]) if data.get("organisations") else []
        return data

    # ------------------------------------------------------------------
    # What others see
    # ------------------------------------------------------------------
    async def search(
        self, viewer: tuple, *, words: List[str], user_type: Optional[str], country: Optional[str],
        organisation_id: Optional[str], community_id: Optional[str], page: int, limit: int,
    ) -> Dict[str, Any]:
        where = f"""{_VISIBLE}
          AND NOT EXISTS (
              SELECT 1 FROM unnest($4::text[]) word WHERE POSITION(word IN LOWER(CONCAT_WS(
                  ' ', u.display_name, d.role_title, d.about, ARRAY_TO_STRING(d.topics, ' '), org.names))) = 0)
          AND ($5::text IS NULL OR u.user_type = $5)
          AND ($6::text IS NULL OR d.country = $6)
          AND ($7::uuid IS NULL OR $7 = ANY(org.ids))
          AND ($8::uuid IS NULL OR EXISTS (
              SELECT 1 FROM community_members cm WHERE cm.community_id = $8 AND cm.user_id = u.id AND cm.status = 'active'))
        """
        params = [*viewer, words, user_type, country, organisation_id, community_id]
        total = await self.conn.fetchval(f"SELECT COUNT(*) {where}", *params)
        rows = await self.conn.fetch(
            f"SELECT {_PERSON} {where} ORDER BY LOWER(u.display_name), u.id OFFSET $9 LIMIT $10",
            *params, (page - 1) * limit, limit,
        )
        return {"data": [self._row(row) for row in rows], "total": total}

    async def visible(self, viewer: tuple, user_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(f"SELECT {_PERSON} {_VISIBLE} AND u.id = $4::uuid", *viewer, user_id)
        return self._row(row) if row else None

    async def choices(self, viewer: tuple) -> Dict[str, Any]:
        """The kinds of member, countries and organisations of the people this viewer can see."""
        row = await self.conn.fetchrow(
            f"""
            WITH seen AS (SELECT u.user_type, d.country, org.ids {_VISIBLE})
            SELECT (SELECT array_agg(DISTINCT user_type) FROM seen WHERE user_type IS NOT NULL) AS user_types,
                   (SELECT array_agg(DISTINCT country) FROM seen WHERE country IS NOT NULL) AS countries,
                   (SELECT json_agg(json_build_object('id', o.org_id, 'name', o.org_name) ORDER BY LOWER(o.org_name), o.org_id)
                    FROM organizations o WHERE o.org_id IN (SELECT unnest(ids) FROM seen)) AS organisations
            """,
            *viewer,
        )
        data = self._row(row)
        return {**data, "user_types": data["user_types"] or [], "countries": data["countries"] or []}

    async def my_communities(self, user_id: Any) -> List[Dict[str, Any]]:
        """The ones they can search in. A community can show only its moderators who is in it."""
        rows = await self.conn.fetch(
            """
            SELECT c.slug, c.name, parent.name AS parent_name
            FROM community_members m JOIN communities c USING (community_id)
            LEFT JOIN communities parent ON parent.community_id = c.parent_id
            WHERE m.user_id = $1 AND m.status = 'active' AND c.is_active AND c.slug IS NOT NULL
              AND (NOT 'members' = ANY(c.sections_off) OR m.role IN ('moderator', 'admin', 'owner'))
            ORDER BY LOWER(COALESCE(parent.name, c.name)), parent.name IS NOT NULL, LOWER(c.name)
            """,
            user_id,
        )
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Someone's own profile
    # ------------------------------------------------------------------
    async def get(self, user_id: Any, lock: bool = False) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            f"SELECT * FROM directory_profiles WHERE user_id = $1 {'FOR UPDATE' if lock else ''}", user_id
        )
        return dict(row) if row else None

    async def organisations(self, user_id: Any) -> List[Dict[str, Any]]:
        row = await self.conn.fetchrow(f"SELECT org.list AS organisations FROM users u {_ORGANISATIONS} WHERE u.id = $1", user_id)
        return self._row(row)["organisations"] if row else []

    async def save(self, user_id: Any, texts: Dict[str, Any], status: str) -> None:
        """A profile that stays listed keeps who approved it. Any other starts again."""
        await self.conn.execute(
            f"""
            INSERT INTO directory_profiles (user_id, status, {', '.join(TEXTS)}) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (user_id) DO UPDATE SET
                status = EXCLUDED.status, {', '.join(f'{text} = EXCLUDED.{text}' for text in TEXTS)}, submitted_at = NOW(), reason = NULL,
                decided_by = CASE WHEN EXCLUDED.status = 'listed' THEN directory_profiles.decided_by END,
                decided_at = CASE WHEN EXCLUDED.status = 'listed' THEN directory_profiles.decided_at END
            """,
            user_id, status, *(texts[text] for text in TEXTS),
        )

    async def delete(self, user_id: Any) -> bool:
        return await self.conn.fetchval("DELETE FROM directory_profiles WHERE user_id = $1 RETURNING TRUE", user_id) or False

    # ------------------------------------------------------------------
    # The VOCHE Team
    # ------------------------------------------------------------------
    async def waiting(self, limit: int) -> List[Dict[str, Any]]:
        rows = await self.conn.fetch(
            f"""
            SELECT {_PERSON}, u.email, d.submitted_at
            FROM directory_profiles d JOIN users u ON u.id = d.user_id {_ORGANISATIONS}
            WHERE d.status = 'pending' AND u.status = 'active' AND u.deletion_scheduled_at IS NULL
            ORDER BY d.submitted_at, u.id LIMIT $1
            """,
            limit,
        )
        return [self._row(row) for row in rows]

    async def count_waiting(self) -> int:
        return await self.conn.fetchval(
            "SELECT COUNT(*) FROM directory_profiles d JOIN users u ON u.id = d.user_id "
            "WHERE d.status = 'pending' AND u.status = 'active' AND u.deletion_scheduled_at IS NULL"
        )

    async def decide(self, user_id: Any, status: str, decided_by: Any, reason: Optional[str]) -> None:
        await self.conn.execute(
            "UPDATE directory_profiles SET status = $2, decided_by = $3, decided_at = NOW(), reason = $4 WHERE user_id = $1",
            user_id, status, decided_by, reason,
        )
