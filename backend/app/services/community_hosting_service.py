"""
New communities: an organisation asks for one and a VOCHE admin decides, or a VOCHE admin starts one (migration 051).

- Any member can ask; a company account has to be verified first. One request at a time: until someone decides, they can
  change it or take it back.
- A yes makes the community, and whoever asked becomes its owner. After a no they read why, and can ask again.
- hosting is what was agreed: free for a member of IDA, a yearly fee for others. It is only written down here, for the
  VOCHE admins. VOCHE takes no payments.
- Closing a community, and opening it again: community_committee_service.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

import asyncpg

from app.core.errors import ApprovalError
from app.schemas.notification import NotificationType
from app.services.approval_service import tell_admins, tell_user
from app.services.audit_service import AuditService
from app.services.community_committee_service import free_address
from app.services.community_space_service import name_is_free, record
from app.services.company_gate import require_company_verified

MY_PAGE = "/communities/apply"
QUEUE = "/admin?tab=communities"

_ASKED = "organisation, name, purpose, run_by, link, language, membership"
# Not from someone who is suspended: their request waits until they are back
_WAITING = "FROM community_applications a JOIN users u ON u.id = a.user_id WHERE a.status = 'pending' AND u.status = 'active'"


# ======================================================================
# For who asks
# ======================================================================
async def mine(conn, user: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The last one first."""
    rows = await conn.fetch(
        """
        SELECT a.*, c.slug AS community_slug FROM community_applications a
        LEFT JOIN communities c ON c.community_id = a.community_id AND c.is_active
        WHERE a.user_id = $1 ORDER BY a.submitted_at DESC
        """,
        user["id"],
    )
    return [dict(row) for row in rows]


async def ask(conn, user: Dict[str, Any], values: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ask for a community, or change what still waits."""
    await require_company_verified(conn, user)
    if await conn.fetchval(  # a hidden one stays a secret
        """
        SELECT EXISTS (SELECT 1 FROM communities WHERE parent_id IS NULL AND LOWER(name) = LOWER($1) AND is_active
                       AND visibility <> 'hidden')
        """,
        values["name"],
    ):
        raise ApprovalError(409, "NAME_TAKEN", "There is already a community with this name. Choose another one, or ask to join it")
    is_new = await conn.fetchval(
        f"""
        INSERT INTO community_applications (user_id, {_ASKED}) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        ON CONFLICT (user_id) WHERE status = 'pending' DO UPDATE
        SET ({_ASKED}, submitted_at) = ROW({', '.join(f'EXCLUDED.{column}' for column in _ASKED.split(', '))}, NOW())
        RETURNING xmax = 0
        """,
        user["id"], *(values[column] for column in _ASKED.split(", ")),
    )
    if is_new:
        await tell_admins(conn, NotificationType.COMMUNITY_UPDATE, {
            "title": "An organisation asks for a community",
            "message": f"{values['organisation']} would like to start \"{values['name']}\" on VOCHE.",
            "link": QUEUE,
        })
    return await mine(conn, user)


async def take_back(conn, user: Dict[str, Any]) -> None:
    if not await conn.fetchval(
        "DELETE FROM community_applications WHERE user_id = $1 AND status = 'pending' RETURNING 1", user["id"]
    ):
        raise ApprovalError(404, "NOT_FOUND", "Nothing waits any more: someone already decided about it, or you took it back")


# ======================================================================
# For the VOCHE admins
# ======================================================================
async def count_applications(conn) -> int:
    return await conn.fetchval(f"SELECT COUNT(*) {_WAITING}")


async def overview(conn) -> Dict[str, Any]:
    """Who asks, the oldest first, and every community that isn't inside another one, or run by several together."""
    waiting = await conn.fetch(
        f"""
        SELECT a.*, COALESCE(NULLIF(TRIM(u.display_name), ''), 'A member') AS display_name, u.email,
               (SELECT COUNT(*) FROM community_applications b WHERE b.user_id = a.user_id AND b.status = 'refused') AS refused_before
        {_WAITING} ORDER BY a.submitted_at
        """
    )
    communities = await conn.fetch(
        """
        SELECT c.slug, c.name, c.visibility, c.hosting, c.is_active AS is_open, COUNT(u.id) AS member_count,
               COALESCE(ARRAY_AGG(COALESCE(NULLIF(TRIM(u.display_name), ''), 'A member') ORDER BY m.joined_at)
                        FILTER (WHERE m.role = 'owner' AND u.id IS NOT NULL), '{}') AS owners
        FROM communities c
        LEFT JOIN community_members m ON m.community_id = c.community_id AND m.status = 'active'
        LEFT JOIN users u ON u.id = m.user_id AND u.status <> 'deleted'
        WHERE c.slug IS NOT NULL AND c.parent_id IS NULL AND NOT c.is_joint
        GROUP BY c.community_id ORDER BY c.is_active DESC, LOWER(c.name)
        """
    )
    return {"waiting": [dict(row) for row in waiting], "communities": [dict(row) for row in communities]}


async def _make(conn, admin: Dict[str, Any], owner_id: Any, values: Dict[str, Any], **details: Any) -> Dict[str, Any]:
    """The community itself, in the transaction of the caller."""
    await name_is_free(conn, None, values["name"])
    try:
        made = dict(await conn.fetchrow(
            """
            INSERT INTO communities (slug, name, description, type, visibility, joining, language, hosting)
            VALUES ($1, $2, $3, 'general', $4, $5, $6, $7) RETURNING community_id, slug, name
            """,
            await free_address(conn, None, values["name"]), values["name"], values["description"], values["visibility"],
            "invite" if values["visibility"] == "hidden" else values["joining"], values["language"], values["hosting"],
        ))
    except asyncpg.UniqueViolationError:  # someone else made one just now
        raise ApprovalError(409, "NAME_TAKEN", "There is already a community with this name")
    await conn.execute(
        "INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, 'owner')", made["community_id"], owner_id
    )
    await record(conn, admin, made, "started", hosting=values["hosting"], visibility=values["visibility"], owner_id=str(owner_id), **details)
    return made


async def start(conn, admin: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    """Without a request. The admin is its first owner, and can choose another one."""
    async with conn.transaction():
        return await _make(conn, admin, admin["id"], values)


async def decide(
    conn, admin: Dict[str, Any], application_id: str, approve: bool, read: datetime, *, hosting: str,
    reason: Optional[str] = None, name: Optional[str] = None,
) -> None:
    """read: when the version that the admin saw was sent."""
    if not approve and not reason:
        raise ApprovalError(422, "REASON_NEEDED", "Say why, so that they can change it")
    async with conn.transaction():
        asked = await conn.fetchrow("SELECT * FROM community_applications WHERE id = $1 FOR UPDATE", application_id)
        if not asked:
            raise ApprovalError(404, "NOT_FOUND", "They took their request back")
        if asked["status"] != "pending":
            raise ApprovalError(409, "ALREADY_DECIDED", "Someone already decided about this request")
        if asked["submitted_at"] != read:
            raise ApprovalError(409, "CHANGED", "They changed their request in the meantime. Please read it again")
        made = None
        if approve:
            if await conn.fetchval("SELECT status FROM users WHERE id = $1", asked["user_id"]) != "active":
                raise ApprovalError(409, "NOT_ACTIVE", "The account of this person is suspended, so they can't run a community now")
            made = await _make(conn, admin, asked["user_id"], {
                "name": name or asked["name"], "description": asked["purpose"], "language": asked["language"],
                "visibility": "listed", "joining": "request", "hosting": hosting,
            }, organisation=asked["organisation"])
        else:
            await AuditService(conn).log_action(
                user_id=str(admin["id"]), action="community.start_refused", target_type="user", target_id=str(asked["user_id"]),
                metadata={"community": asked["name"], "organisation": asked["organisation"], "reason": reason},
            )
        await conn.execute(
            """
            UPDATE community_applications SET status = $2, decided_by = $3, decided_at = NOW(), reason = $4, community_id = $5
            WHERE id = $1
            """,
            application_id, "approved" if approve else "refused", admin["id"], None if approve else reason,
            made["community_id"] if made else None,
        )
    if made:
        message = {"title": f"{made['name']} is ready", "link": f"/community/{made['slug']}?tab=manage",
                   "message": "Your community was approved, and you are its owner. Start with its logo, its rules and how people join."}
    else:
        message = {"title": "Your request for a community", "link": MY_PAGE,
                   "message": f"It was not accepted. Reason: {reason} You can change your request and send it again."}
    await tell_user(conn, asked["user_id"], NotificationType.COMMUNITY_UPDATE, message)


async def set_hosting(conn, admin: Dict[str, Any], slug: str, hosting: str) -> None:
    async with conn.transaction():
        community = await conn.fetchrow(
            "SELECT community_id, name, hosting FROM communities WHERE slug = $1 AND parent_id IS NULL AND NOT is_joint FOR UPDATE", slug
        )
        if not community:
            raise ApprovalError(404, "NOT_FOUND", "We couldn't find this community")
        if community["hosting"] == hosting:
            return
        await conn.execute("UPDATE communities SET hosting = $2, updated_at = NOW() WHERE community_id = $1", community["community_id"], hosting)
        await record(conn, admin, dict(community), "hosting_changed", hosting={"before": community["hosting"], "after": hosting})
