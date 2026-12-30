import json
from typing import Any, Dict, List, Optional
from uuid import UUID
from app.models.base_model import DBModel
from app.models.community_share_model import shown_in
from app.services.community_space_service import Access
from app.services.item_access import COMMUNITY_COLUMNS, readable_sql

# What any reader may see about a resource (the storage key of its file stays internal)
PUBLIC_COLUMNS = f"""
    resource_id, title, type, category, description,
    url, language, duration, author, tags, published_date,
    downloads, rating, featured, requires_auth, disease_area, version_note, version_at, event_id, event_part,
    approval_status, (file_key IS NOT NULL) AS has_file, file_name, file_type, file_size,
    created_at, updated_at, {COMMUNITY_COLUMNS.format(table='resources')}
"""
# withdrawn: whoever sent it in took it out, not a moderator
SUBMISSION_COLUMNS = f"""{PUBLIC_COLUMNS}, submitted_by, rejection_reason, reviewed_at,
    (approval_status = 'archived' AND COALESCE(reviewed_by = submitted_by, FALSE)) AS withdrawn"""

# What stays after an event (event_part), and what its title starts with
EVENT_PARTS = {"recording": "Recording", "slides": "Slides"}


def _clean_tags(item: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(item.get("tags"), str):
        try:
            item["tags"] = json.loads(item["tags"])
        except Exception:
            item["tags"] = []
    if item.get("tags") is None:
        item["tags"] = []
    return item


def _event_part_title(event: Dict[str, Any], part: str) -> str:
    return f"{EVENT_PARTS[part]}: {event['title']}"[:500]


def can_view_resource(resource: Dict[str, Any], viewer: Optional[Dict[str, Any]], access: Optional[Access]) -> bool:
    """Everyone who can read where it belongs (access, from item_access) sees an approved resource. Another one only
    shows to the person who submitted it and to those who approve it."""
    if not access:
        return False
    return (resource["approval_status"] == "approved" or access.can_moderate
            or bool(viewer) and str(resource["submitted_by"]) == str(viewer["id"]))


class ResourceModel(DBModel):
    """
    Model for Educational Resources & Toolkits.
    """

    async def list_resources(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        resource_type: Optional[str] = None,
        category: Optional[str] = None,
        language: Optional[str] = None,
        featured: Optional[bool] = None,
        disease_area: Optional[str] = None,
        search: Optional[str] = None,
        sort: str = "newest",
        community_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """The resources of one community (check first who may read it), or those for all of VOCHE. With what others shared."""
        params: list = []

        def add_param(value: Any) -> str:
            params.append(value)
            return f"${len(params)}"

        conditions = ["approval_status = 'approved'"]
        conditions.append(shown_in("resource", "resources", add_param(community_id) if community_id else None))

        if resource_type:
            ph = add_param(resource_type)
            conditions.append(f"type = {ph}")
        if category:
            ph = add_param(category)
            conditions.append(f"category = {ph}")
        if language:
            ph = add_param(language)
            conditions.append(f"language = {ph}")
        if featured is not None:
            ph = add_param(featured)
            conditions.append(f"featured = {ph}")
        if disease_area:
            ph = add_param(disease_area)
            conditions.append(f"disease_area = {ph}")
        if search:
            ph = add_param(f"%{search}%")
            conditions.append(f"(title ILIKE {ph} OR description ILIKE {ph} OR CAST(tags AS TEXT) ILIKE {ph} OR disease_area ILIKE {ph})")

        where_clause = "WHERE " + " AND ".join(conditions)

        sort_map = {
            "newest": "created_at DESC",
            "most_popular": "downloads DESC",
            "highest_rated": "rating DESC",
        }
        order_by = sort_map.get(sort, "created_at DESC")

        count_sql = f"SELECT COUNT(*) FROM resources {where_clause}"
        total = await self.conn.fetchval(count_sql, *params) or 0

        offset = (page - 1) * limit
        offset_ph = add_param(offset)
        limit_ph = add_param(limit)

        query = f"""
            SELECT {PUBLIC_COLUMNS}
            FROM resources
            {where_clause}
            ORDER BY {order_by}
            OFFSET {offset_ph} LIMIT {limit_ph}
        """
        records = await self.conn.fetch(query, *params)
        items = [_clean_tags(item) for item in self._records_to_list(records)]

        pages = (total + limit - 1) // limit if limit > 0 else 0

        return {
            "data": items,
            "meta": {
                "total": total,
                "page": page,
                "limit": limit,
                "pages": pages,
            },
        }

    async def get_resource_details(self, resource_id: str) -> Optional[Dict[str, Any]]:
        """The resource with its reviews and others from the same place. Check first who may see it."""
        query = f"""
            SELECT {SUBMISSION_COLUMNS}
            FROM resources
            WHERE resource_id = $1
        """
        record = await self.conn.fetchrow(query, resource_id)
        if not record:
            return None

        data = _clean_tags(self._record_to_dict(record))

        # ratings count
        count_query = "SELECT COUNT(*) FROM resource_ratings WHERE resource_id = $1"
        data["ratings_count"] = await self.conn.fetchval(count_query, resource_id) or 0

        # reviews
        reviews_query = """
            SELECT r.rating_id, r.user_id, r.resource_id, r.rating, r.review, r.created_at,
                   u.display_name AS user_display_name
            FROM resource_ratings r
            LEFT JOIN users u ON r.user_id = u.id
            WHERE r.resource_id = $1
            ORDER BY r.created_at DESC
        """
        reviews = await self.conn.fetch(reviews_query, resource_id)
        data["reviews"] = self._records_to_list(reviews)

        # related resources (same category, limit 3)
        related_query = f"""
            SELECT {PUBLIC_COLUMNS}
            FROM resources
            WHERE category = $1 AND resource_id != $2 AND approval_status = 'approved'
              AND community_id IS NOT DISTINCT FROM $3
            ORDER BY downloads DESC, rating DESC
            LIMIT 3
        """
        related = await self.conn.fetch(related_query, data["category"], resource_id, data["community_id"])
        data["related_resources"] = [_clean_tags(r) for r in self._records_to_list(related)]

        return data

    async def count_download(self, resource_id: str) -> None:
        await self.conn.execute(
            "UPDATE resources SET downloads = downloads + 1 WHERE resource_id = $1", resource_id
        )

    async def get_file_info(self, resource_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            """
            SELECT resource_id, approval_status, submitted_by, requires_auth, community_id, event_id,
                   url, file_key, file_name, file_type
            FROM resources WHERE resource_id = $1
            """,
            resource_id,
        )
        return self._record_to_dict(row) if row else None

    # ------------------------------------------------------------------
    # Submissions and approval
    # ------------------------------------------------------------------
    async def create_submission(
        self,
        submitted_by: str,
        payload: Dict[str, Any],
        approval_status: str,
        organization_id: Optional[str] = None,
        file_info: Optional[Dict[str, Any]] = None,
        community_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        file_info = file_info or {}
        row = await self.conn.fetchrow(
            f"""
            INSERT INTO resources (
                title, type, category, description, url, language, duration, author,
                organization_id, tags, requires_auth,
                approval_status, submitted_by, published_date,
                reviewed_by, reviewed_at,
                file_key, file_name, file_type, file_size, community_id, disease_area, version_note
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8,
                $9, $10::jsonb, $11,
                $12::varchar, $13::uuid, CASE WHEN $12::varchar = 'approved' THEN CURRENT_DATE ELSE NULL END,
                CASE WHEN $12::varchar = 'approved' THEN $13::uuid ELSE NULL END,
                CASE WHEN $12::varchar = 'approved' THEN NOW() ELSE NULL END,
                $14, $15, $16, $17, $18, $19, $20
            )
            RETURNING {SUBMISSION_COLUMNS}
            """,
            payload["title"], payload["type"], payload["category"], payload["description"],
            payload.get("url"), payload.get("language") or "en", payload.get("duration"), payload.get("author"),
            organization_id, json.dumps(payload.get("tags") or []), bool(payload.get("requires_auth")),
            approval_status, submitted_by,
            file_info.get("file_key"), file_info.get("file_name"), file_info.get("file_type"), file_info.get("file_size"),
            community_id, payload.get("disease_area"), payload.get("version_note"),
        )
        return _clean_tags(self._record_to_dict(row))

    async def list_by_submitter(self, user_id: str, page: int = 1, limit: int = 20) -> Dict[str, Any]:
        mine = f"submitted_by = $1 AND {readable_sql('resource', 'resources', '$1')}"
        total = await self.conn.fetchval(f"SELECT COUNT(*) FROM resources WHERE {mine}", user_id) or 0
        rows = await self.conn.fetch(
            f"""
            SELECT {SUBMISSION_COLUMNS} FROM resources
            WHERE {mine}
            ORDER BY created_at DESC
            OFFSET $2 LIMIT $3
            """,
            user_id, (page - 1) * limit, limit,
        )
        return {
            "data": [_clean_tags(r) for r in self._records_to_list(rows)],
            "meta": {"total": total, "page": page, "limit": limit, "pages": (total + limit - 1) // limit},
        }

    async def list_pending(self, page: int = 1, limit: int = 20, community_id: Optional[str] = None) -> Dict[str, Any]:
        """Of one community, or all of them."""
        waiting = "approval_status = 'pending' AND ($1::uuid IS NULL OR community_id = $1)"
        return await self._list_with_names(waiting, "s.created_at ASC", page, limit, community_id)

    async def list_taken_out(self, page: int = 1, limit: int = 20, community_id: Optional[str] = None) -> Dict[str, Any]:
        """By a moderator: of one community, or those for all of VOCHE."""
        taken_out = """approval_status = 'archived' AND NOT COALESCE(reviewed_by = submitted_by, FALSE)
            AND community_id IS NOT DISTINCT FROM $1::uuid"""
        return await self._list_with_names(taken_out, "s.reviewed_at DESC", page, limit, community_id)

    async def _list_with_names(self, which: str, order: str, page: int, limit: int, community_id: Optional[str]) -> Dict[str, Any]:
        total = await self.conn.fetchval(f"SELECT COUNT(*) FROM resources WHERE {which}", community_id) or 0
        rows = await self.conn.fetch(
            f"""
            SELECT s.*, u.display_name AS submitter_name, u.email AS submitter_email, u.user_type AS submitter_type
            FROM (SELECT {SUBMISSION_COLUMNS} FROM resources WHERE {which}) s
            LEFT JOIN users u ON u.id = s.submitted_by
            ORDER BY {order}
            OFFSET $2 LIMIT $3
            """,
            community_id, (page - 1) * limit, limit,
        )
        return {
            "data": [_clean_tags(r) for r in self._records_to_list(rows)],
            "meta": {"total": total, "page": page, "limit": limit, "pages": (total + limit - 1) // limit},
        }

    async def get_for_decision(self, resource_id: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            f"""
            SELECT {SUBMISSION_COLUMNS}, file_key FROM resources WHERE resource_id = $1 FOR UPDATE
            """,
            resource_id,
        )
        return _clean_tags(self._record_to_dict(row)) if row else None

    async def set_approval(
        self, resource_id: str, status: str, reviewer_id: str, reason: Optional[str]
    ) -> Dict[str, Any]:
        row = await self.conn.fetchrow(
            """
            UPDATE resources
            SET approval_status = $2::varchar,
                reviewed_by = $3,
                reviewed_at = NOW(),
                rejection_reason = CASE WHEN $2::varchar IN ('rejected', 'archived') THEN $4 ELSE NULL END,
                published_date = CASE WHEN $2::varchar = 'approved' THEN COALESCE(published_date, CURRENT_DATE) ELSE published_date END,
                updated_at = NOW()
            WHERE resource_id = $1
            RETURNING resource_id AS id, approval_status, reviewed_at, rejection_reason
            """,
            resource_id, status, reviewer_id, reason,
        )
        return self._record_to_dict(row)

    async def change(self, resource_id: str, values: Dict[str, Any], file_info: Optional[Dict[str, Any]], new_version: bool,
                     approval_status: str) -> Dict[str, Any]:
        """file_info: the file it has from now on. When it has to be approved again, nobody has decided about it yet."""
        file_info = file_info or {}
        row = await self.conn.fetchrow(
            f"""
            UPDATE resources
            SET title = $2, type = $3, category = $4, description = $5, url = $6, language = $7, tags = $8::jsonb,
                disease_area = $9, version_note = $10, version_at = CASE WHEN $11::boolean THEN NOW() ELSE version_at END,
                file_key = $12, file_name = $13, file_type = $14, file_size = $15,
                reviewed_by = CASE WHEN approval_status = $16::varchar THEN reviewed_by END,
                reviewed_at = CASE WHEN approval_status = $16::varchar THEN reviewed_at END,
                rejection_reason = CASE WHEN approval_status = $16::varchar THEN rejection_reason END,
                approval_status = $16::varchar, updated_at = NOW()
            WHERE resource_id = $1
            RETURNING {SUBMISSION_COLUMNS}
            """,
            resource_id, values["title"], values["type"], values["category"], values["description"], values["url"],
            values["language"], json.dumps(values["tags"]), values["disease_area"], values["version_note"], new_version,
            file_info.get("file_key"), file_info.get("file_name"), file_info.get("file_type"), file_info.get("file_size"),
            approval_status,
        )
        return _clean_tags(self._record_to_dict(row))

    # ------------------------------------------------------------------
    # The recording and the slides of an event, in the same community or for all of VOCHE like the event itself
    # ------------------------------------------------------------------
    async def save_event_part(self, event: Dict[str, Any], part: str, added_by: str, url: Optional[str] = None,
                              file_info: Optional[Dict[str, Any]] = None) -> str:
        """Adds it, or replaces what was there. Returns its id."""
        file_info = file_info or {}
        return str(await self.conn.fetchval(
            """
            INSERT INTO resources (
                title, type, category, description, url, language, author, published_date, approval_status,
                submitted_by, reviewed_by, reviewed_at, file_key, file_name, file_type, file_size, community_id, event_id, event_part
            )
            VALUES ($1, $2, 'Events', $3, $4, $5, $6, CURRENT_DATE, 'approved', $7, $7, NOW(), $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (event_id, event_part) WHERE event_id IS NOT NULL DO UPDATE
            SET url = EXCLUDED.url, file_key = EXCLUDED.file_key, file_name = EXCLUDED.file_name, file_type = EXCLUDED.file_type,
                file_size = EXCLUDED.file_size, version_at = NOW(), updated_at = NOW()
            RETURNING resource_id
            """,
            _event_part_title(event, part), "video" if part == "recording" else "document", event["description"], url,
            event["language"] or "en", event["organizer"], added_by,
            file_info.get("file_key"), file_info.get("file_name"), file_info.get("file_type"), file_info.get("file_size"),
            event["community_id"], event["event_id"], part,
        ))

    async def get_event_part(self, event_id: Any, part: str) -> Optional[Dict[str, Any]]:
        row = await self.conn.fetchrow(
            """
            SELECT resource_id, url, (file_key IS NOT NULL) AS has_file, file_size, file_key
            FROM resources WHERE event_id = $1 AND event_part = $2
            """,
            event_id, part,
        )
        return self._record_to_dict(row) if row else None

    async def delete_event_part(self, event_id: Any, part: str) -> None:
        await self.conn.execute("DELETE FROM resources WHERE event_id = $1 AND event_part = $2", event_id, part)

    async def follow_event(self, event: Dict[str, Any]) -> None:
        """The event was corrected."""
        for part in EVENT_PARTS:
            await self.conn.execute(
                """
                UPDATE resources SET title = $3, description = $4, language = $5, author = $6, updated_at = NOW()
                WHERE event_id = $1 AND event_part = $2
                """,
                event["event_id"], part, _event_part_title(event, part), event["description"], event["language"] or "en", event["organizer"],
            )

    async def create_or_update_rating(
        self, resource_id: str, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        # Validate resource exists
        resource_check = await self.conn.fetchval(
            "SELECT 1 FROM resources WHERE resource_id = $1 AND approval_status = 'approved'", resource_id
        )
        if not resource_check:
            raise ValueError("Resource not found")

        rating_val = payload["rating"]
        review_val = payload.get("review")

        async with self.conn.transaction():
            query = """
                INSERT INTO resource_ratings (resource_id, user_id, rating, review, created_at)
                VALUES ($1, $2, $3, $4, NOW())
                ON CONFLICT (resource_id, user_id) 
                DO UPDATE SET rating = EXCLUDED.rating, review = EXCLUDED.review
                RETURNING rating_id, user_id, resource_id, rating, review, created_at
            """
            row = await self.conn.fetchrow(
                query, resource_id, user_id, rating_val, review_val
            )

            # Recalculate avg
            recalc_query = """
                UPDATE resources
                SET rating = (
                    SELECT COALESCE(ROUND(AVG(rating)::numeric, 2), 0.0)
                    FROM resource_ratings
                    WHERE resource_id = $1
                )
                WHERE resource_id = $1
                RETURNING rating
            """
            new_avg = await self.conn.fetchval(recalc_query, resource_id)

        data = self._record_to_dict(row)
        data["new_average"] = new_avg
        return data

    async def update_progress(
        self, resource_id: str, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        resource_check = await self.conn.fetchval(
            "SELECT 1 FROM resources WHERE resource_id = $1 AND approval_status = 'approved'", resource_id
        )
        if not resource_check:
            raise ValueError("Resource not found")

        prog_val = payload["progress"]
        last_pos = payload.get("last_position")

        query = """
            INSERT INTO resource_progress (resource_id, user_id, progress, last_position, updated_at)
            VALUES ($1, $2, $3, $4, NOW())
            ON CONFLICT (resource_id, user_id) 
            DO UPDATE SET progress = EXCLUDED.progress, 
                          last_position = EXCLUDED.last_position, 
                          updated_at = NOW()
            RETURNING resource_id, progress, last_position
        """
        
        row = await self.conn.fetchrow(
            query, resource_id, user_id, prog_val, last_pos
        )
        
        return {
            "success": True,
            "resource_id": str(row["resource_id"]),
            "progress": row["progress"],
            "last_position": row["last_position"]
        }
