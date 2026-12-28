"""
Communities with a space of their own (IDA, PHCC, GHFC...): who reads, who enters, and who runs them.

A community with a slug is such a space. One without is an open forum: everyone reads it, every member of VOCHE
writes in it, and it has no members or admins of its own.

In a space, what you may do follows from your role there (guest, member, moderator, admin, owner). The VOCHE Team
reads every space to keep it safe, and VOCHE admins can also do what an owner can.
"""
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin, is_security
from app.models.user_model import UserModel
from app.schemas.notification import NotificationType
from app.services.audit_service import AuditService
from app.services.company_gate import require_company_verified
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

ROLES = ("guest", "member", "moderator", "admin", "owner")  # each can do what the ones before it can
MODERATORS = ("moderator", "admin", "owner")
MANAGERS = ("admin", "owner")
INVITE_DAYS = 14

# Which communities (c) the person in parameter {me} can read. NULL: a visitor.
READABLE_SQL = """(c.visibility = 'public' OR EXISTS (
    SELECT 1 FROM community_members readers
    WHERE readers.community_id = c.community_id AND readers.user_id = {me}::uuid AND readers.status = 'active'))"""

_MEMBER_COUNT = """(SELECT COUNT(*) FROM community_members n JOIN users nu ON nu.id = n.user_id
    WHERE n.community_id = c.community_id AND n.status = 'active' AND nu.status <> 'deleted')"""


@dataclass
class Access:
    """What one person may do in one community."""
    community: Dict[str, Any]
    role: Optional[str]    # only while they are an active member
    status: Optional[str]  # active, requested, removed, or None
    can_read: bool
    can_write: bool
    can_moderate: bool     # approve posts, events and resources, write announcements, delete what others wrote
    can_manage: bool       # members and settings
    can_name_admins: bool

    @property
    def is_space(self) -> bool:
        return self.community["slug"] is not None


async def access_to(
    conn, user: Optional[Dict[str, Any]], *, community_id: Any = None, slug: Optional[str] = None, lock: bool = False
) -> Optional[Access]:
    """None if there is no such community. Callers check can_read before they show anything of it."""
    row = await conn.fetchrow(
        f"""
        SELECT c.*, m.role AS my_role, m.status AS my_status
        FROM communities c
        LEFT JOIN community_members m ON m.community_id = c.community_id AND m.user_id = $2::uuid
        WHERE c.is_active AND {'c.slug = $1' if slug is not None else 'c.community_id = $1::uuid'}
        {'FOR UPDATE OF c' if lock else ''}
        """,
        slug if slug is not None else community_id, user["id"] if user else None,
    )
    if not row:
        return None
    community = dict(row)
    status = community.pop("my_status")
    role = community.pop("my_role")
    team, admin = is_security(user), is_admin(user)
    if community["slug"] is None:
        return Access(community, None, None, can_read=True, can_write=bool(user), can_moderate=admin,
                      can_manage=False, can_name_admins=False)
    role = role if status == "active" else None
    return Access(
        community, role, status,
        can_read=community["visibility"] == "public" or role is not None or team,
        can_write=role in ROLES[1:] or admin,
        can_moderate=role in MODERATORS or team,
        can_manage=role in MANAGERS or admin,
        can_name_admins=role == "owner" or admin,
    )


async def readers(conn, community_id: Any, user_ids: List[Any]) -> List[str]:
    """Which of these people can read it. Someone who left a private community no longer hears what happens there."""
    rows = await conn.fetch(
        f"""
        SELECT u.id FROM users u JOIN communities c ON c.community_id = $1 AND c.is_active
        WHERE u.id = ANY($2::uuid[]) AND (u.platform_role IN ('security', 'admin') OR {READABLE_SQL.format(me='u.id')})
        """,
        community_id, user_ids,
    )
    return [str(row["id"]) for row in rows]


def _not_found() -> ApprovalError:
    return ApprovalError(404, "NOT_FOUND", "We couldn't find this community")


async def managed(conn, slug: str, manager: Dict[str, Any], lock: bool = False) -> Access:
    """What a manager may do here. Refuses everyone else."""
    access = await access_to(conn, manager, slug=slug, lock=lock)
    if not access or not (access.can_read or access.community["visibility"] == "listed"):
        raise _not_found()
    if not access.can_manage:
        raise ApprovalError(403, "ADMINS_ONLY", "Only the admins of this community can do this")
    return access


def _invited(community: Dict[str, Any], token: Optional[str]) -> bool:
    current, expires = community["invite_token"], community["invite_expires_at"]
    return bool(
        token and current and expires and expires > datetime.now(timezone.utc)
        and secrets.compare_digest(token.encode(), current.encode())
    )


# ======================================================================
# Reading
# ======================================================================
async def list_spaces(conn, user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every space this person may know about, their own first."""
    rows = await conn.fetch(
        f"""
        SELECT c.slug, c.name, c.short_name, c.description, c.colour, c.icon AS logo, c.visibility, c.joining,
               c.post_count, {_MEMBER_COUNT} AS member_count, m.status AS my_status,
               CASE WHEN m.status = 'active' THEN m.role END AS my_role
        FROM communities c
        LEFT JOIN community_members m ON m.community_id = c.community_id AND m.user_id = $1::uuid
        WHERE c.is_active AND c.slug IS NOT NULL AND (c.visibility <> 'hidden' OR m.status = 'active' OR $2)
        ORDER BY (m.status = 'active') DESC NULLS LAST, LOWER(c.name)
        """,
        user["id"] if user else None, is_security(user),
    )
    return [dict(row) for row in rows]


async def show_space(conn, slug: str, user: Optional[Dict[str, Any]], invite: Optional[str] = None) -> Dict[str, Any]:
    access = await access_to(conn, user, slug=slug)
    if not access:
        raise _not_found()
    invited = _invited(access.community, invite)
    if access.community["visibility"] == "hidden" and not access.can_read and not invited:
        raise _not_found()
    community = access.community
    waiting_requests = waiting_posts = waiting_items = 0
    if access.can_manage:
        waiting_requests = await conn.fetchval(
            "SELECT COUNT(*) FROM community_members WHERE community_id = $1 AND status = 'requested'",
            community["community_id"],
        )
    if access.can_moderate:
        waiting_posts = await conn.fetchval(f"SELECT COUNT(*) {_WAITING_POSTS}", community["community_id"])
        waiting_items = await conn.fetchval(
            """
            SELECT (SELECT COUNT(*) FROM events WHERE community_id = $1 AND approval_status = 'pending')
                 + (SELECT COUNT(*) FROM resources WHERE community_id = $1 AND approval_status = 'pending')
            """,
            community["community_id"],
        )
    return {
        **{key: community[key] for key in (
            "community_id", "slug", "name", "short_name", "description", "rules", "colour", "visibility", "joining",
            "post_count",
        )},
        "logo": community["icon"],
        "member_count": await conn.fetchval(
            f"SELECT {_MEMBER_COUNT} FROM communities c WHERE c.community_id = $1", community["community_id"]
        ),
        "my_role": access.role,
        "my_status": access.status,
        "invited": invited,
        "can_read": access.can_read,
        "can_write": access.can_write,
        "can_moderate": access.can_moderate,
        "can_manage": access.can_manage,
        "can_name_admins": access.can_name_admins,
        "waiting_requests": waiting_requests,
        "waiting_posts": waiting_posts,
        "waiting_items": waiting_items,
    }


async def list_members(conn, slug: str, user: Dict[str, Any], search: Optional[str], page: int, limit: int) -> Dict[str, Any]:
    """Only for the people in it, and the VOCHE Team: also in a community everyone can read."""
    access = await access_to(conn, user, slug=slug)
    if not access or not (access.can_read or access.community["visibility"] == "listed"):
        raise _not_found()
    if access.role is None and not is_security(user):
        raise ApprovalError(403, "MEMBERS_ONLY", "Join this community to see who is in it")
    where = """
        FROM community_members m JOIN users u ON u.id = m.user_id
        WHERE m.community_id = $1 AND m.status = 'active' AND u.status <> 'deleted'
          AND ($2::text IS NULL OR POSITION(LOWER($2) IN LOWER(u.display_name)) > 0)
    """
    community_id = access.community["community_id"]
    total = await conn.fetchval(f"SELECT COUNT(*) {where}", community_id, search)
    rows = await conn.fetch(
        f"""
        SELECT u.id AS user_id, u.display_name, u.avatar, m.role, m.joined_at,
               (u.user_type = 'healthcare_professional' AND u.is_verified) AS is_verified_hcp
        {where}
        ORDER BY ARRAY_POSITION($3::text[], m.role::text) DESC, LOWER(u.display_name), u.id
        OFFSET $4 LIMIT $5
        """,
        community_id, search, list(ROLES), (page - 1) * limit, limit,
    )
    return {"data": [dict(row) for row in rows],
            "meta": {"total": total, "page": page, "limit": limit, "pages": (total + limit - 1) // limit}}


# ======================================================================
# Joining and leaving
# ======================================================================
async def join(conn, slug: str, user: Dict[str, Any], invite: Optional[str], note: Optional[str]) -> str:
    """Returns 'active' when they are in, 'requested' when an admin decides."""
    async with conn.transaction():
        access = await access_to(conn, user, slug=slug, lock=True)
        if not access:
            raise _not_found()
        community = access.community
        invited = _invited(community, invite)
        if community["visibility"] == "hidden" and not access.can_read and not invited:
            raise _not_found()
        if access.status == "active":
            raise ApprovalError(409, "ALREADY_MEMBER", "You are already in this community")
        # Companies are checked before they can be among patients, as for messages and Requests
        await require_company_verified(conn, user)
        if community["joining"] == "invite" and not invited and not access.can_manage:
            raise ApprovalError(403, "INVITE_ONLY", "You need an invitation link from one of its admins to join this community")
        # Someone an admin put out can ask to come back, but never walks in by themselves
        was_removed = await conn.fetchval(
            "SELECT was_removed FROM community_members WHERE community_id = $1 AND user_id = $2", community["community_id"], user["id"]
        )
        enters = access.can_manage or (not was_removed and (invited or community["joining"] == "open"))
        status = "active" if enters else "requested"
        await conn.execute(
            """
            INSERT INTO community_members (community_id, user_id, status, request_note) VALUES ($1, $2, $3, $4)
            ON CONFLICT (community_id, user_id) DO UPDATE
            SET status = EXCLUDED.status, request_note = EXCLUDED.request_note, role = 'member', joined_at = NOW(), updated_at = NOW()
            """,
            community["community_id"], user["id"], status, None if enters else note,
        )
    if status == "requested" and access.status != "requested":
        name = await UserModel(conn).get_display_name(str(user["id"]))
        await _tell_managers(conn, community, "New request to join", f"{name} asks to join {community['name']}.")
    return status


async def leave(conn, slug: str, user: Dict[str, Any]) -> None:
    """Leave, or take back a request. What they wrote stays."""
    async with conn.transaction():
        access = await access_to(conn, user, slug=slug, lock=True)
        if not access or access.status not in ("active", "requested"):
            raise _not_found()
        if access.role == "owner":
            await _keep_an_owner(conn, access.community["community_id"], "You are the only owner. Choose another owner before you leave")
        await _take_out(conn, access.community["community_id"], user["id"], access.status)


async def _take_out(conn, community_id: Any, user_id: Any, status: str) -> bool:
    """End a membership or a request. An earlier removal stays on record, or they could walk in again."""
    kept = await conn.fetchval(
        """
        UPDATE community_members SET status = 'removed', updated_at = NOW()
        WHERE community_id = $1 AND user_id = $2 AND status = $3 AND was_removed RETURNING 1
        """,
        community_id, user_id, status,
    )
    return bool(kept or await conn.fetchval(
        "DELETE FROM community_members WHERE community_id = $1 AND user_id = $2 AND status = $3 RETURNING 1",
        community_id, user_id, status,
    ))


async def _keep_an_owner(conn, community_id: Any, refusal: str) -> None:
    owners = await conn.fetchval(
        "SELECT COUNT(*) FROM community_members WHERE community_id = $1 AND role = 'owner' AND status = 'active'", community_id
    )
    if owners <= 1:
        raise ApprovalError(409, "LAST_OWNER", refusal)


# ======================================================================
# Running a community
# ======================================================================
async def list_requests(conn, slug: str, manager: Dict[str, Any]) -> Dict[str, Any]:
    """Who asks to join, and the invitation link while there is one."""
    community = (await managed(conn, slug, manager)).community
    rows = await conn.fetch(
        """
        SELECT u.id AS user_id, u.display_name, u.avatar, m.request_note AS note, m.updated_at AS asked_at,
               (u.user_type = 'healthcare_professional' AND u.is_verified) AS is_verified_hcp
        FROM community_members m JOIN users u ON u.id = m.user_id
        WHERE m.community_id = $1 AND m.status = 'requested' AND u.status <> 'deleted' ORDER BY m.updated_at
        """,
        community["community_id"],
    )
    return {
        "requests": [dict(row) for row in rows],
        "invite": {"token": community["invite_token"], "expires_at": community["invite_expires_at"]}
        if _invited(community, community["invite_token"]) else None,
    }


async def decide_request(conn, slug: str, manager: Dict[str, Any], user_id: str, accept: bool) -> None:
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        done = await conn.fetchval(
            """
            UPDATE community_members
            SET status = 'active', role = 'member', was_removed = FALSE, joined_at = NOW(), updated_at = NOW()
            WHERE community_id = $1 AND user_id = $2 AND status = 'requested' RETURNING 1
            """,
            community["community_id"], user_id,
        ) if accept else await _take_out(conn, community["community_id"], user_id, "requested")
        if not done:
            raise ApprovalError(404, "NOT_FOUND", "This request was already answered or taken back")
        await _record(conn, manager, community, "request_accepted" if accept else "request_declined", member_id=user_id)
    if accept:
        await _tell(conn, user_id, community, f"Welcome to {community['name']}", "Your request to join was accepted.")
    else:
        await _tell(conn, user_id, community, "Your request to join", f"The admins of {community['name']} did not accept your request to join.")


async def _member_to_change(conn, access: Access, user_id: str) -> str:
    """The role of someone this manager may change."""
    role = await conn.fetchval(
        "SELECT role FROM community_members WHERE community_id = $1 AND user_id = $2 AND status = 'active'",
        access.community["community_id"], user_id,
    )
    if role is None:
        raise ApprovalError(404, "NOT_FOUND", "This person is not in the community")
    if role in MANAGERS and not access.can_name_admins:
        raise ApprovalError(403, "OWNERS_ONLY", "Only an owner can change an admin or an owner")
    return role


async def change_role(conn, slug: str, manager: Dict[str, Any], user_id: str, role: str) -> None:
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        before = await _member_to_change(conn, access, user_id)
        if role == before:
            return
        if role in MANAGERS and not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", "Only an owner can choose admins and owners")
        if before == "owner" and not is_admin(manager):
            await _keep_an_owner(conn, access.community["community_id"], "A community needs an owner. Choose another owner first")
        await conn.execute(
            "UPDATE community_members SET role = $3, updated_at = NOW() WHERE community_id = $1 AND user_id = $2",
            access.community["community_id"], user_id, role,
        )
        await _record(conn, manager, access.community, "role_changed", member_id=user_id, role={"before": before, "after": role})
    if user_id != str(manager["id"]):
        article = "an" if role[0] in "ao" else "a"
        await _tell(conn, user_id, access.community, "Your role changed", f"You are now {article} {role} of {access.community['name']}.")


async def remove_member(conn, slug: str, manager: Dict[str, Any], user_id: str) -> None:
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        if user_id == str(manager["id"]):
            raise ApprovalError(400, "YOURSELF", "Use Leave to leave the community yourself")
        role = await _member_to_change(conn, access, user_id)
        if role == "owner" and not is_admin(manager):
            await _keep_an_owner(conn, access.community["community_id"], "A community needs an owner. Choose another owner first")
        await conn.execute(
            """
            UPDATE community_members SET status = 'removed', role = 'member', was_removed = TRUE, updated_at = NOW()
            WHERE community_id = $1 AND user_id = $2
            """,
            access.community["community_id"], user_id,
        )
        await _record(conn, manager, access.community, "member_removed", member_id=user_id)
    await _tell(conn, user_id, access.community, f"You are no longer in {access.community['name']}",
                "An admin of this community removed you. What you wrote there stays.", link=False)


async def new_invite(conn, slug: str, manager: Dict[str, Any]) -> Dict[str, Any]:
    """One link for everyone the admins send it to. A new one replaces the old one."""
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        token, expires_at = secrets.token_urlsafe(24), datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)
        await conn.execute(
            "UPDATE communities SET invite_token = $2, invite_expires_at = $3 WHERE community_id = $1",
            community["community_id"], token, expires_at,
        )
        await _record(conn, manager, community, "invite_created")
    return {"token": token, "expires_at": expires_at}


async def stop_invite(conn, slug: str, manager: Dict[str, Any]) -> None:
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        await conn.execute(
            "UPDATE communities SET invite_token = NULL, invite_expires_at = NULL WHERE community_id = $1", community["community_id"]
        )
        await _record(conn, manager, community, "invite_stopped")


async def change_settings(conn, slug: str, manager: Dict[str, Any], values: Dict[str, Any]) -> None:
    """description, rules, colour, visibility and joining."""
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        if values["visibility"] == "hidden":
            values = {**values, "joining": "invite"}
        changed = [field for field, value in values.items() if value != community[field]]
        if not changed:
            return
        # What people shared with the members only never becomes public
        if "visibility" in changed and values["visibility"] == "public" and await conn.fetchval(
            """
            SELECT EXISTS (SELECT 1 FROM forum_posts WHERE community_id = $1 AND NOT is_deleted)
                OR EXISTS (SELECT 1 FROM events WHERE community_id = $1)
                OR EXISTS (SELECT 1 FROM resources WHERE community_id = $1)
            """,
            community["community_id"],
        ):
            raise ApprovalError(409, "HAS_POSTS", "People shared things here for the members only, so this community can't become public")
        await conn.execute(
            f"UPDATE communities SET {', '.join(f'{field} = ${n}' for n, field in enumerate(changed, 2))}, updated_at = NOW() "
            "WHERE community_id = $1",
            community["community_id"], *(values[field] for field in changed),
        )
        who = {f: {"before": community[f], "after": values[f]} for f in ("visibility", "joining") if f in changed}
        await _record(conn, manager, community, "settings_changed", fields=changed, **who)


async def set_logo(conn, slug: str, manager: Dict[str, Any], url: Optional[str]) -> Optional[str]:
    """Returns the logo it replaces, so the caller can delete the file."""
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        await conn.execute(
            "UPDATE communities SET icon = $2, updated_at = NOW() WHERE community_id = $1", community["community_id"], url
        )
        await _record(conn, manager, community, "logo_changed" if url else "logo_removed")
    return community["icon"]


# ======================================================================
# Posts, for its moderators
# ======================================================================
# Posts that only wait for approval. What the automatic checks or a member flagged is for the VOCHE Team
_WAITING_POSTS = """
    FROM forum_posts p
    JOIN content_reports r ON r.target_type = 'post' AND r.target_id = p.post_id AND r.source = 'approval'
        AND r.status IN ('pending', 'under_review')
    JOIN users u ON u.id = p.user_id
    WHERE p.community_id = $1 AND p.moderation_status = 'pending' AND NOT p.is_deleted
      AND NOT EXISTS (
          SELECT 1 FROM content_reports other
          WHERE other.target_type = 'post' AND other.target_id = p.post_id AND other.source <> 'approval'
            AND other.status IN ('pending', 'under_review'))
"""


async def _moderated(conn, slug: str, moderator: Dict[str, Any]) -> Access:
    access = await access_to(conn, moderator, slug=slug)
    if not access or not (access.can_read or access.community["visibility"] == "listed"):
        raise _not_found()
    if not access.can_moderate:
        raise ApprovalError(403, "MODERATORS_ONLY", "Only the moderators of this community can do this")
    return access


async def list_waiting_posts(conn, slug: str, moderator: Dict[str, Any]) -> List[Dict[str, Any]]:
    access = await _moderated(conn, slug, moderator)
    rows = await conn.fetch(
        f"""
        SELECT p.post_id, p.community_id, p.title, p.content, p.post_type, p.created_at, p.edited_at IS NOT NULL AS was_edited,
               u.display_name AS author_name
        {_WAITING_POSTS} ORDER BY p.created_at
        """,
        access.community["community_id"],
    )
    return [dict(row) for row in rows]


async def decide_post(conn, slug: str, moderator: Dict[str, Any], post_id: str, publish: bool, reason: Optional[str]) -> None:
    from app.services.moderation_service import ModerationError, ModerationService  # it needs access_to from here

    access = await _moderated(conn, slug, moderator)
    report_id = await conn.fetchval(
        f"SELECT r.report_id {_WAITING_POSTS} AND p.post_id = $2", access.community["community_id"], post_id
    )
    if not report_id:
        raise ApprovalError(409, "ALREADY_DECIDED", "This post no longer waits for approval")
    try:
        await ModerationService(conn).decide(
            str(report_id), moderator, "approve_content" if publish else "delete_content", reason=reason
        )
    except ModerationError as e:
        raise ApprovalError(e.status_code, e.code, e.message)


async def pin_post(conn, slug: str, moderator: Dict[str, Any], post_id: str, pinned: bool) -> None:
    access = await _moderated(conn, slug, moderator)
    if not await conn.fetchval(
        """
        UPDATE forum_posts SET is_pinned = $3
        WHERE post_id = $1 AND community_id = $2 AND moderation_status = 'approved' AND NOT is_deleted RETURNING 1
        """,
        post_id, access.community["community_id"], pinned,
    ):
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find this post")


async def tell_moderators_waiting(conn, community_id: Any, what: str, title: str, author_id: Any) -> bool:
    """what: post, event or resource. False when the community has nobody to approve it, so the VOCHE Team does it."""
    rows = await conn.fetch(
        """
        SELECT m.user_id, c.name, c.slug FROM community_members m JOIN communities c USING (community_id)
        JOIN users u ON u.id = m.user_id AND u.status = 'active'
        WHERE m.community_id = $1 AND m.status = 'active' AND m.role = ANY($2::text[]) AND m.user_id <> $3
        """,
        community_id, list(MODERATORS), author_id,
    )
    if not rows:
        return False
    await NotificationService(conn).notify_bulk([str(row["user_id"]) for row in rows], NotificationType.COMMUNITY_UPDATE, {
        "title": f"New {what} in {rows[0]['name']}",
        "message": f"\"{title}\" is waiting for approval.",
        "link": f"/community/{rows[0]['slug']}?tab=manage",
    })
    return True


# ======================================================================
# Telling people, and the audit log
# ======================================================================
async def _record(conn, manager: Dict[str, Any], community: Dict[str, Any], what: str, **details: Any) -> None:
    await AuditService(conn).log_action(
        user_id=str(manager["id"]), action=f"community.{what}", target_type="community",
        target_id=str(community["community_id"]), metadata={"community": community["name"], **details},
    )


async def _tell(conn, user_id: str, community: Dict[str, Any], title: str, message: str, link: bool = True) -> None:
    """A failure never undoes what was decided."""
    try:
        await NotificationService(conn).notify_user(str(user_id), NotificationType.COMMUNITY_UPDATE, {
            "title": title, "message": message, "link": f"/community/{community['slug']}" if link else None,
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell {user_id} about their community: {e}")


async def _tell_managers(conn, community: Dict[str, Any], title: str, message: str) -> None:
    data = {"title": title, "message": message, "link": f"/community/{community['slug']}?tab=manage"}
    try:
        managers = await conn.fetch(
            """
            SELECT m.user_id FROM community_members m JOIN users u ON u.id = m.user_id AND u.status = 'active'
            WHERE m.community_id = $1 AND m.status = 'active' AND m.role = ANY($2::text[])
            """,
            community["community_id"], list(MANAGERS),
        )
        service = NotificationService(conn)
        if managers:
            await service.notify_bulk([str(m["user_id"]) for m in managers], NotificationType.COMMUNITY_UPDATE, data)
        else:  # nobody runs it yet
            await service.notify_admins(NotificationType.COMMUNITY_UPDATE, data)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the admins of {community['name']}: {e}")
