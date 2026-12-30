"""
Communities with a space of their own (IDA, PHCC, GHFC...): who reads, who enters, and who runs them.

A community with a slug is such a space. One without is an open forum: everyone reads it, every member of VOCHE
writes in it, and it has no members or admins of its own.

In a space, what you may do follows from your role there (guest, member, moderator, admin, owner). The VOCHE Team
reads every space to keep it safe, and VOCHE admins can also do what an owner can.

A space with a parent is a committee, board or team inside that community, or a working group (is_group) inside a
community or a committee. It has its own members: being in the community is not needed for it, and not enough. The
admins and owners of what it is in, up to the community itself, can do there what an owner can, except in a hidden one:
they don't even see that it exists. Making, closing and finishing them: community_committee_service. How a new community
starts: community_hosting_service.

A joint space (is_joint) is run by two or more communities together. It isn't inside any of them, but the admins and
owners of each one can do there what an owner can: community_joint_service.

The admins of a space can switch off the sections it doesn't use (sections_off). Nothing new comes into one that is off,
and its page doesn't show it. What is already there stays, and can still be opened by its own address.
They switch its chat on and off too (has_chat): nobody is in one that is off (community_chat).
"""
import logging
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.core.roles import is_admin, is_security
from app.models.community_share_model import CommunityShareModel
from app.models.content_file_model import FILES_SQL, listed
from app.models.user_model import UserModel
from app.schemas.notification import NotificationType
from app.services import community_chat
from app.services.audit_service import AuditService
from app.services.company_gate import require_company_verified
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

ROLES = ("guest", "member", "moderator", "admin", "owner")  # each can do what the ones before it can
MODERATORS = ("moderator", "admin", "owner")
MANAGERS = ("admin", "owner")
INVITE_DAYS = 14
SECTIONS = ("discussions", "events", "resources", "members")
SECTION_OF = {"post": "discussions", "event": "events", "resource": "resources"}

# The communities that run c together, or the joint space that working group c is in
_RUN_BY = """SELECT r.community_id FROM community_partners r
    JOIN communities partner ON partner.community_id = r.community_id AND partner.is_active
    WHERE r.space_id IN (c.community_id, c.parent_id) AND r.status = 'active'"""

# A membership {m} still counts: not after the last day of a guest, and not of someone who left while they were muted
_COUNTS = """(({m}.status <> 'removed' OR {m}.was_removed)
    AND ({m}.role <> 'guest' OR {m}.guest_until IS NULL OR {m}.guest_until >= CURRENT_DATE))"""

# Which communities (c) the person in parameter {me} can read. NULL: a visitor.
READABLE_SQL = f"""(c.visibility = 'public' OR EXISTS (
    SELECT 1 FROM community_members readers
    WHERE readers.user_id = {{me}}::uuid AND readers.status = 'active' AND {_COUNTS.format(m='readers')} AND (
        readers.community_id = c.community_id
        OR (readers.role IN ('admin', 'owner') AND c.visibility <> 'hidden' AND (
            readers.community_id IN (c.parent_id, (SELECT above.parent_id FROM communities above WHERE above.community_id = c.parent_id))
            OR readers.community_id IN ({_RUN_BY}))))))"""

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
    can_moderate: bool     # approve posts, events and resources, write announcements, delete what others wrote, warn and mute
    can_manage: bool       # members and settings
    can_name_admins: bool
    is_above: bool = False     # looks after it from above: a VOCHE admin, or an admin of a community it is part of or run by
    was_removed: bool = False  # an admin put them out, here or of the community it is part of
    is_shared: bool = False    # they don't see the community, only one thing that was shared from it (item_access)
    muted_until: Optional[datetime] = None  # its moderators muted them, and it isn't over yet
    guest_until: Optional[date] = None      # the last day of a guest

    @property
    def is_space(self) -> bool:
        return self.community["slug"] is not None

    def uses(self, section: str) -> bool:
        return section not in self.community.get("sections_off", ())

    def must_use(self, section: str) -> None:
        """Nothing new in a section that is off, also not from its admins."""
        if not self.uses(section):
            raise ApprovalError(409, "SECTION_IS_OFF", f"{self.community['name']} doesn't use {section}, so nothing new can be added")

    def why_not(self, what: str) -> str:
        """Why someone without can_write can't do it. what: "write in it", "add anything to it"."""
        if self.community.get("finished_at"):
            return "This working group is finished: you can read it, but nothing new can be added"
        if self.muted_until and self.role != "guest":
            return f"You are muted in this community until {in_words(self.muted_until)}, so you can't {what}"
        if self.role:
            return f"Guests can read this community, but not {what}"
        return f"Join this community to {what}"


def in_words(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


async def access_to(
    conn, user: Optional[Dict[str, Any]], *, community_id: Any = None, slug: Optional[str] = None, lock: bool = False
) -> Optional[Access]:
    """None if there is no such community. Callers check can_read before they show anything of it."""
    row = await conn.fetchrow(
        f"""
        SELECT c.*, parent.slug AS parent_slug, parent.name AS parent_name, top.name AS top_name,
               m.role AS my_role, m.status AS my_status, m.guest_until, CASE WHEN m.muted_until > NOW() THEN m.muted_until END AS muted_until,
               COALESCE(m.was_removed, FALSE) AS was_removed, COALESCE(above.was_removed, FALSE) AS was_removed_above,
               c.visibility <> 'hidden' AND (COALESCE(above.runs_it, FALSE) OR EXISTS (
                   SELECT 1 FROM community_members p
                   WHERE p.user_id = $2::uuid AND p.status = 'active' AND p.role = ANY($3::text[]) AND p.community_id IN ({_RUN_BY})
               )) AS runs_parent
        FROM communities c
        LEFT JOIN community_members m ON m.community_id = c.community_id AND m.user_id = $2::uuid AND {_COUNTS.format(m='m')}
        LEFT JOIN communities parent ON parent.community_id = c.parent_id
        LEFT JOIN communities top ON top.community_id = parent.parent_id
        LEFT JOIN LATERAL (
            SELECT BOOL_OR(p.was_removed) AS was_removed, BOOL_OR(p.status = 'active' AND p.role = ANY($3::text[])) AS runs_it
            FROM community_members p WHERE p.user_id = $2::uuid AND p.community_id IN (c.parent_id, parent.parent_id)
        ) above ON TRUE
        WHERE c.is_active AND {'c.slug = $1' if slug is not None else 'c.community_id = $1::uuid'}
        {'FOR UPDATE OF c' if lock else ''}
        """,
        slug if slug is not None else community_id, user["id"] if user else None, list(MANAGERS),
    )
    if not row:
        return None
    community = dict(row)
    status = community.pop("my_status")
    role = community.pop("my_role")
    was_removed, was_removed_above = community.pop("was_removed"), community.pop("was_removed_above")
    muted_until, guest_until = community.pop("muted_until"), community.pop("guest_until")
    team, admin = is_security(user), is_admin(user)
    above = community.pop("runs_parent") or admin
    if community["slug"] is None:
        return Access(community, None, None, can_read=True, can_write=bool(user), can_moderate=admin,
                      can_manage=False, can_name_admins=False)
    role = role if status == "active" else None
    return Access(
        community, role, status or ("removed" if was_removed_above else None),
        can_read=community["visibility"] == "public" or role is not None or team or above,
        can_write=((role in ROLES[1:] and not muted_until) or above) and not community["finished_at"],
        can_moderate=role in MODERATORS or team or above,
        can_manage=role in MANAGERS or above,
        can_name_admins=role == "owner" or above,
        is_above=above,
        was_removed=was_removed or was_removed_above,
        muted_until=muted_until if role else None,
        guest_until=guest_until if role == "guest" else None,
    )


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
    """Every space this person may know about, their own first. Committees and working groups name what they are in, and
    joint spaces who runs them."""
    rows = await conn.fetch(
        f"""
        SELECT c.community_id, c.slug, c.name, c.short_name, c.description, c.colour, c.icon AS logo, c.visibility, c.joining,
               c.post_count, c.is_joint, c.is_group, c.due_on, c.finished_at, c.language, c.sections_off,
               {_MEMBER_COUNT} AS member_count, m.status AS my_status,
               CASE WHEN m.status = 'active' THEN m.role END AS my_role,
               parent.slug AS parent_slug, parent.name AS parent_name
        FROM communities c
        LEFT JOIN community_members m ON m.community_id = c.community_id AND m.user_id = $1::uuid AND {_COUNTS.format(m='m')}
        LEFT JOIN communities parent ON parent.community_id = c.parent_id
        WHERE c.is_active AND c.slug IS NOT NULL AND (c.visibility <> 'hidden' OR m.status = 'active' OR $2)
        ORDER BY (m.status = 'active') DESC NULLS LAST, LOWER(c.name)
        """,
        user["id"] if user else None, is_security(user),
    )
    partners = await partners_of(conn, [row["community_id"] for row in rows if row["is_joint"]])
    return [{**dict(row), "partners": [one for one in partners.get(row["community_id"], []) if one["status"] == "active"]} for row in rows]


async def partners_of(conn, space_ids: List[Any], user: Optional[Dict[str, Any]] = None) -> Dict[Any, List[Dict[str, Any]]]:
    """The communities that run each of these joint spaces, and those that were asked to. you_run_it: this person decides
    for that community."""
    partners: Dict[Any, List[Dict[str, Any]]] = {}
    if not space_ids:
        return partners
    for row in await conn.fetch(
        """
        SELECT r.space_id, r.status, r.since, p.community_id, p.slug, p.name, p.short_name, ($3 OR m.role IS NOT NULL) AS you_run_it
        FROM community_partners r
        JOIN communities p ON p.community_id = r.community_id AND p.is_active
        LEFT JOIN community_members m ON m.community_id = p.community_id AND m.user_id = $2::uuid AND m.status = 'active'
            AND m.role = ANY($4::text[])
        WHERE r.space_id = ANY($1::uuid[]) ORDER BY LOWER(p.name)
        """,
        space_ids, user["id"] if user else None, is_admin(user), list(MANAGERS),
    ):
        partners.setdefault(row["space_id"], []).append(dict(row))
    return partners


async def show_space(conn, slug: str, user: Optional[Dict[str, Any]], invite: Optional[str] = None) -> Dict[str, Any]:
    from app.services.community_moderation_service import count_reports  # it needs moderated from here

    access = await access_to(conn, user, slug=slug)
    if not access:
        raise _not_found()
    invited = _invited(access.community, invite)
    if access.community["visibility"] == "hidden" and not access.can_read and not invited:
        raise _not_found()
    community = access.community
    waiting_requests = waiting_joint = 0
    partners = (await partners_of(conn, [community["community_id"]], user)).get(community["community_id"], []) if community["is_joint"] else []
    waiting = {"waiting_posts": 0, "waiting_items": 0, "waiting_shares": 0, "waiting_reports": 0}
    if access.can_manage:
        waiting_requests = await conn.fetchval(
            "SELECT COUNT(*) FROM community_members WHERE community_id = $1 AND status = 'requested'",
            community["community_id"],
        )
        waiting_joint = await conn.fetchval(f"SELECT COUNT(*) {JOINT_INVITES}", community["community_id"])
    if access.can_moderate:
        waiting = {**await count_waiting(conn, community["community_id"]),
                   "waiting_reports": await count_reports(conn, community["community_id"], user["id"])}
    return {
        **{key: community[key] for key in (
            "community_id", "slug", "name", "short_name", "description", "rules", "colour", "visibility", "joining",
            "post_count", "parent_slug", "parent_name", "top_name", "is_group", "due_on", "finished_at", "outcome",
            "members_can_share", "language", "sections_off", "has_chat", "is_joint",
        )},
        "partners": [one for one in partners if one["status"] == "active"],
        "invited_partners": [one for one in partners if one["status"] == "invited"] if access.can_manage else [],
        "logo": community["icon"],
        "banner": community["banner"],
        "member_count": await conn.fetchval(
            f"SELECT {_MEMBER_COUNT} FROM communities c WHERE c.community_id = $1", community["community_id"]
        ),
        "my_role": access.role,
        "my_status": access.status,
        "guest_until": access.guest_until,
        "muted_until": access.muted_until,
        "invited": invited,
        "can_read": access.can_read,
        "can_write": access.can_write,
        "can_moderate": access.can_moderate,
        "can_manage": access.can_manage,
        "can_name_admins": access.can_name_admins,
        "waiting_requests": waiting_requests,
        "waiting_joint": waiting_joint,
        **waiting,
        "joint_count": await conn.fetchval(
            """
            SELECT COUNT(*) FROM community_partners r JOIN communities c ON c.community_id = r.space_id AND c.is_active
            WHERE r.community_id = $1 AND r.status = 'active'
            """,
            community["community_id"],
        ),
        **dict(await conn.fetchrow(  # the ones this person may know about
            """
            SELECT COUNT(*) FILTER (WHERE NOT c.is_group) AS committee_count, COUNT(*) FILTER (WHERE c.is_group) AS group_count
            FROM communities c
            LEFT JOIN community_members m ON m.community_id = c.community_id AND m.user_id = $2::uuid AND m.status = 'active'
            WHERE c.parent_id = $1 AND c.is_active AND (c.visibility <> 'hidden' OR m.user_id IS NOT NULL OR $3)
            """,
            community["community_id"], user["id"] if user else None, is_security(user),
        )),
        "chat_id": await conn.fetchval(  # only for the people in it
            "SELECT c.id FROM chat_channels c JOIN chat_members m ON m.channel_id = c.id WHERE c.community_id = $1 AND m.user_id = $2::uuid",
            community["community_id"], user["id"],
        ) if user else None,
    }


# Which joint spaces (c) community $1 was asked to run too
JOINT_INVITES = """FROM community_partners r JOIN communities c ON c.community_id = r.space_id AND c.is_active
    WHERE r.community_id = $1 AND r.status = 'invited'"""


async def count_waiting(conn, community_id: Any) -> Dict[str, int]:
    """What its moderators still have to approve."""
    return {
        "waiting_posts": await conn.fetchval(f"SELECT COUNT(*) {_WAITING_POSTS}", community_id),
        "waiting_items": await conn.fetchval(
            """
            SELECT (SELECT COUNT(*) FROM events WHERE community_id = $1 AND approval_status = 'pending')
                 + (SELECT COUNT(*) FROM resources WHERE community_id = $1 AND approval_status = 'pending')
            """,
            community_id,
        ),
        "waiting_shares": await CommunityShareModel(conn).count_waiting(community_id),  # from other communities
    }


async def list_members(conn, slug: str, user: Dict[str, Any], search: Optional[str], page: int, limit: int) -> Dict[str, Any]:
    """Only for the people in it, those above it, and the VOCHE Team: also in a community everyone can read. Only its
    moderators see who is muted, how often someone was warned here, and the last day of a guest."""
    from app.services.community_moderation_service import WARNINGS_SQL

    access = await access_to(conn, user, slug=slug)
    if not access or not (access.can_read or access.community["visibility"] == "listed"):
        raise _not_found()
    if access.role is None and not access.can_moderate:
        raise ApprovalError(403, "MEMBERS_ONLY", "Join this community to see who is in it")
    if not (access.can_moderate or access.uses("members")):
        raise ApprovalError(403, "MODERATORS_ONLY", "Only the moderators of this community can see who is in it")
    where = """
        FROM community_members m JOIN users u ON u.id = m.user_id
        WHERE m.community_id = $1 AND m.status = 'active' AND u.status <> 'deleted'
          AND ($2::text IS NULL OR POSITION(LOWER($2) IN LOWER(u.display_name)) > 0)
    """
    for_moderators = f""", CASE WHEN m.role = 'guest' THEN m.guest_until END AS guest_until,
        CASE WHEN m.muted_until > NOW() AND m.role <> 'guest' THEN m.muted_until END AS muted_until, {WARNINGS_SQL.format(who='m.user_id')} AS warnings"""
    community_id = access.community["community_id"]
    total = await conn.fetchval(f"SELECT COUNT(*) {where}", community_id, search)
    rows = await conn.fetch(
        f"""
        SELECT u.id AS user_id, u.display_name, u.avatar, m.role, m.joined_at,
               (u.user_type = 'healthcare_professional' AND u.is_verified) AS is_verified_hcp
               {for_moderators if access.can_moderate else ''}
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
        if community["finished_at"] and not (access.can_manage or invited):
            raise ApprovalError(409, "FINISHED", "This working group is finished, so nobody new can join it")
        # Companies are checked before they can be among patients, as for messages and Requests
        await require_company_verified(conn, user)
        if community["joining"] == "invite" and not invited and not access.can_manage:
            raise ApprovalError(403, "INVITE_ONLY", "You need an invitation link from one of its admins to join this community")
        # Someone an admin put out can ask to come back, but never walks in by themselves
        enters = access.can_manage or (not access.was_removed and (invited or community["joining"] == "open"))
        status = "active" if enters else "requested"
        await conn.execute(
            """
            INSERT INTO community_members (community_id, user_id, status, request_note) VALUES ($1, $2, $3, $4)
            ON CONFLICT (community_id, user_id) DO UPDATE
            SET status = EXCLUDED.status, request_note = EXCLUDED.request_note, role = 'member', guest_until = NULL,
                joined_at = NOW(), updated_at = NOW()
            """,
            community["community_id"], user["id"], status, None if enters else note,
        )
        await community_chat.sync(conn, community["community_id"])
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
        await community_chat.sync(conn, access.community["community_id"])


async def _take_out(conn, community_id: Any, user_id: Any, status: str) -> bool:
    """End a membership or a request. An earlier removal stays on record, or they could walk in again. So does a mute that
    isn't over: it still counts when they come back."""
    kept = await conn.fetchval(
        """
        UPDATE community_members SET status = 'removed', updated_at = NOW()
        WHERE community_id = $1 AND user_id = $2 AND status = $3 AND (was_removed OR muted_until > NOW()) RETURNING 1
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
        await community_chat.sync(conn, community["community_id"])
        await record(conn, manager, community, "request_accepted" if accept else "request_declined", member_id=user_id)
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


async def change_role(
    conn, slug: str, manager: Dict[str, Any], user_id: str, role: str, guest_until: Optional[date] = None
) -> None:
    """guest_until: the last day of a guest. None: no end."""
    guest_until = guest_until if role == "guest" else None
    if guest_until and guest_until < datetime.now(timezone.utc).date():
        raise ApprovalError(400, "DATE_IS_PAST", "Choose a last day that is not in the past")
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        before = await _member_to_change(conn, access, user_id)
        until = await conn.fetchval(
            "SELECT guest_until FROM community_members WHERE community_id = $1 AND user_id = $2", access.community["community_id"], user_id
        ) if before == "guest" else None
        if (role, guest_until) == (before, until):
            return
        if role in MANAGERS and not access.can_name_admins:
            raise ApprovalError(403, "OWNERS_ONLY", "Only an owner can choose admins and owners")
        if before == "owner" and not access.is_above:
            await _keep_an_owner(conn, access.community["community_id"], "A community needs an owner. Choose another owner first")
        await conn.execute(
            "UPDATE community_members SET role = $3, guest_until = $4, updated_at = NOW() WHERE community_id = $1 AND user_id = $2",
            access.community["community_id"], user_id, role, guest_until,
        )
        details = {"guest_until": guest_until.isoformat() if guest_until else None} if role == "guest" else {}
        if role == before:
            await record(conn, manager, access.community, "guest_time_changed", member_id=user_id, **details)
        else:
            await record(conn, manager, access.community, "role_changed", member_id=user_id, role={"before": before, "after": role}, **details)
    if user_id != str(manager["id"]):
        article = "an" if role[0] in "ao" else "a"
        until = f" until {in_words(guest_until)}" if guest_until else ", without an end date" if role == before else ""
        await _tell(conn, user_id, access.community, "Your time as a guest changed" if role == before else "Your role changed",
                    f"You are {'' if role == before else 'now '}{article} {role} of {access.community['name']}{until}.")


async def end_guest_time(conn) -> int:
    """Takes out the guests whose last day is over. They can't read anything from the day after (access_to), so it doesn't
    matter when this runs. Someone can stay a guest of a committee in it: that has its own last day."""
    over = await conn.fetch(
        """
        SELECT m.user_id, c.community_id, c.slug, c.name, c.visibility, c.is_active
        FROM community_members m JOIN communities c USING (community_id)
        WHERE m.status = 'active' AND m.role = 'guest' AND m.guest_until < CURRENT_DATE
        """
    )
    for guest in over:
        async with conn.transaction():
            await _take_out(conn, guest["community_id"], guest["user_id"], "active")
            await community_chat.sync(conn, guest["community_id"])
        if guest["is_active"]:
            await _tell(conn, guest["user_id"], guest, f"Your time as a guest of {guest['name']} is over",
                        "If you need to come back, ask one of its admins.", link=guest["visibility"] != "hidden")
    # Who left while they were muted, and could come back now without it
    await conn.execute("DELETE FROM community_members WHERE status = 'removed' AND NOT was_removed AND (muted_until IS NULL OR muted_until <= NOW())")
    return len(over)


async def remove_member(conn, slug: str, manager: Dict[str, Any], user_id: str) -> None:
    async with conn.transaction():
        access = await managed(conn, slug, manager, lock=True)
        if user_id == str(manager["id"]):
            raise ApprovalError(400, "YOURSELF", "Use Leave to leave the community yourself")
        role = await _member_to_change(conn, access, user_id)
        if role == "owner" and not access.is_above:
            await _keep_an_owner(conn, access.community["community_id"], "A community needs an owner. Choose another owner first")
        await conn.execute(
            """
            UPDATE community_members SET status = 'removed', role = 'member', was_removed = TRUE, updated_at = NOW()
            WHERE community_id = $1 AND user_id = $2
            """,
            access.community["community_id"], user_id,
        )
        # They also leave everything in it, except what is hidden: the admins here have no say in that. And they stay in
        # its joint spaces, which others run too
        inside = await conn.fetch(
            """
            UPDATE community_members m SET status = 'removed', role = 'member', was_removed = TRUE, updated_at = NOW()
            FROM communities c
            WHERE c.community_id = m.community_id AND c.visibility <> 'hidden' AND m.user_id = $2 AND m.status <> 'removed'
              AND (c.parent_id = $1 OR c.parent_id IN (SELECT community_id FROM communities WHERE parent_id = $1))
            RETURNING c.community_id, c.name
            """,
            access.community["community_id"], user_id,
        )
        for community_id in (access.community["community_id"], *(row["community_id"] for row in inside)):
            await community_chat.sync(conn, community_id)
        also = {"also_from": [row["name"] for row in inside]} if inside else {}
        await record(conn, manager, access.community, "member_removed", member_id=user_id, **also)
    await _tell(conn, user_id, access.community, f"You are no longer in {access.community['name']}",
                f"One of its admins removed you{', also from ' + ', '.join(also['also_from']) if also else ''}. "
                "What you wrote there stays.", link=False)


async def new_invite(conn, slug: str, manager: Dict[str, Any]) -> Dict[str, Any]:
    """One link for everyone the admins send it to. A new one replaces the old one."""
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        token, expires_at = secrets.token_urlsafe(24), datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)
        await conn.execute(
            "UPDATE communities SET invite_token = $2, invite_expires_at = $3 WHERE community_id = $1",
            community["community_id"], token, expires_at,
        )
        await record(conn, manager, community, "invite_created")
    return {"token": token, "expires_at": expires_at}


async def stop_invite(conn, slug: str, manager: Dict[str, Any]) -> None:
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        await conn.execute(
            "UPDATE communities SET invite_token = NULL, invite_expires_at = NULL WHERE community_id = $1", community["community_id"]
        )
        await record(conn, manager, community, "invite_stopped")


async def change_settings(conn, slug: str, manager: Dict[str, Any], values: Dict[str, Any]) -> None:
    """description, rules, colour, visibility, joining, members_can_share, sections_off, has_chat and language. name: of a
    community itself only a VOCHE admin can change it, but its admins choose the one of a joint space. due_on: only for a
    working group."""
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        values = {field: value for field, value in values.items()
                  if (field not in ("name", "members_can_share", "sections_off", "has_chat", "language") or value is not None)
                  and (field != "due_on" or community["is_group"])}
        if values.get("name", community["name"]) != community["name"]:
            if community["is_joint"]:
                await joint_name_is_free(conn, values["name"], leave_out=community["community_id"])
            elif community["parent_id"] is None and not is_admin(manager):
                raise ApprovalError(400, "NAME_IS_FIXED", "The VOCHE Team chooses the name of a community")
            else:
                await name_is_free(conn, community["parent_id"], values["name"], leave_out=community["community_id"])
        if values["visibility"] == "hidden":
            values = {**values, "joining": "invite"}
        changed = [field for field, value in values.items() if value != community[field]]
        if not changed:
            return
        if "due_on" in changed:
            check_due_on(values["due_on"])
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
        if "visibility" in changed and values["visibility"] == "hidden":
            await _can_hide(conn, community)
        await conn.execute(
            f"UPDATE communities SET {', '.join(f'{field} = ${n}' for n, field in enumerate(changed, 2))}, updated_at = NOW() "
            "WHERE community_id = $1",
            community["community_id"], *(values[field] for field in changed),
        )
        await community_chat.sync(conn, community["community_id"])
        who = {f: {"before": community[f], "after": values[f]}
               for f in ("name", "visibility", "joining", "members_can_share", "sections_off", "has_chat") if f in changed}
        # Nothing leaves something hidden or gets into it, and others no longer read that it exists
        if values["visibility"] == "hidden" and (ended := await CommunityShareModel(conn).end_all(community["community_id"])):
            who["shares_ended"] = ended
        await record(conn, manager, community, "settings_changed", fields=changed, **who)


async def _can_hide(conn, community: Dict[str, Any]) -> None:
    """Whoever sees a committee also sees the community it is in. And a hidden committee is only open to its own people."""
    if await conn.fetchval("SELECT EXISTS (SELECT 1 FROM communities WHERE parent_id = $1)", community["community_id"]):
        raise ApprovalError(409, "HAS_COMMITTEES", "Something with committees or working groups in it can't be hidden")
    if community["is_joint"]:  # one of them could shut the others out
        raise ApprovalError(409, "IS_JOINT", "A joint space can't be hidden, because several communities run it")
    if await conn.fetchval("SELECT EXISTS (SELECT 1 FROM community_partners WHERE community_id = $1)", community["community_id"]):
        raise ApprovalError(409, "RUNS_JOINT_SPACE", "It runs a joint space, open or closed, or was asked to, and the page of that space shows its name. "
                                                     "Leave the space or say no first")
    if community["parent_id"] and not await conn.fetchval(
        "SELECT EXISTS (SELECT 1 FROM community_members WHERE community_id = $1 AND role = 'owner' AND status = 'active')",
        community["community_id"],
    ):
        raise ApprovalError(409, "NO_OWNER", "Choose an owner first. Once it is hidden, only its own members can open it")


async def name_is_free(conn, parent_id: Any, name: str, leave_out: Any = None) -> None:
    """Refuses a name that another committee or working group in it has. A hidden one stays a secret. Without a parent_id:
    a name that another community has. Only VOCHE admins choose those, so they also hear about hidden and closed ones."""
    if parent_id is None:
        if await conn.fetchval(
            """
            SELECT EXISTS (SELECT 1 FROM communities WHERE parent_id IS NULL AND LOWER(name) = LOWER($1)
                           AND community_id IS DISTINCT FROM $2::uuid)
            """,
            name, leave_out,
        ):
            raise ApprovalError(409, "NAME_TAKEN", "There is already a community with this name. It can also be a hidden or a closed one")
        return
    if await conn.fetchval(
        """
        SELECT EXISTS (SELECT 1 FROM communities WHERE parent_id = $1 AND LOWER(name) = LOWER($2) AND is_active
                       AND visibility <> 'hidden' AND community_id IS DISTINCT FROM $3::uuid)
        """,
        parent_id, name, leave_out,
    ):
        raise ApprovalError(409, "NAME_TAKEN", "There is already a committee or working group with this name")


async def joint_name_is_free(conn, name: str, leave_out: Any = None) -> None:
    """Not the name of a community or of another joint space. One that is hidden stays a secret."""
    if await conn.fetchval(
        """
        SELECT EXISTS (SELECT 1 FROM communities WHERE parent_id IS NULL AND LOWER(name) = LOWER($1) AND is_active
                       AND visibility <> 'hidden' AND community_id IS DISTINCT FROM $2::uuid)
        """,
        name, leave_out,
    ):
        raise ApprovalError(409, "NAME_TAKEN", "There is already a community or a joint space with this name")


def check_due_on(due_on: Optional[date]) -> None:
    # A day of room: it can still be yesterday where they live
    if due_on and due_on < date.today() - timedelta(days=1):
        raise ApprovalError(400, "DATE_IS_PAST", "Choose a target date that is not in the past")


PICTURES = {"logo": "icon", "banner": "banner"}  # and their columns


async def set_picture(conn, slug: str, manager: Dict[str, Any], picture: str, url: Optional[str]) -> Optional[str]:
    """Returns the logo or banner it replaces, so the caller can delete the file."""
    column = PICTURES[picture]
    async with conn.transaction():
        community = (await managed(conn, slug, manager, lock=True)).community
        await conn.execute(
            f"UPDATE communities SET {column} = $2, updated_at = NOW() WHERE community_id = $1", community["community_id"], url
        )
        await record(conn, manager, community, f"{picture}_changed" if url else f"{picture}_removed")
    return community[column]


# ======================================================================
# Posts, for its moderators
# ======================================================================
# Posts that only wait for approval. What the automatic checks or a member flagged is for the VOCHE Team
_WAITING_POSTS = """
    FROM (
        SELECT 'post' AS kind, post_id AS id, NULL::uuid AS comment_id, post_id, user_id, content, moderation_status, is_deleted, edited_at, created_at
        FROM forum_posts
        UNION ALL
        SELECT 'comment', comment_id, comment_id, post_id, user_id, content, moderation_status, is_deleted, edited_at, created_at
        FROM comments
    ) w
    JOIN forum_posts p ON p.post_id = w.post_id
    JOIN content_reports r ON r.target_type = w.kind AND r.target_id = w.id AND r.source = 'approval'
        AND r.status IN ('pending', 'under_review')
    JOIN users u ON u.id = w.user_id
    WHERE p.community_id = $1 AND w.moderation_status = 'pending' AND NOT w.is_deleted AND NOT p.is_deleted
      AND NOT EXISTS (
          SELECT 1 FROM content_reports other
          WHERE other.target_type = w.kind AND other.target_id = w.id AND other.source <> 'approval'
            AND other.status IN ('pending', 'under_review'))
"""


async def moderated(conn, slug: str, moderator: Dict[str, Any]) -> Access:
    access = await access_to(conn, moderator, slug=slug)
    if not access or not (access.can_read or access.community["visibility"] == "listed"):
        raise _not_found()
    if not access.can_moderate:
        raise ApprovalError(403, "MODERATORS_ONLY", "Only the moderators of this community can do this")
    return access


async def list_waiting_posts(conn, slug: str, moderator: Dict[str, Any]) -> List[Dict[str, Any]]:
    """New posts, and replies with files."""
    access = await moderated(conn, slug, moderator)
    rows = await conn.fetch(
        f"""
        SELECT p.post_id, w.comment_id, p.community_id, p.title, w.content, p.post_type, w.created_at, w.edited_at IS NOT NULL AS was_edited,
               u.display_name AS author_name, {FILES_SQL.format(which="f.post_id = p.post_id AND f.comment_id IS NOT DISTINCT FROM w.comment_id")}
        {_WAITING_POSTS} ORDER BY w.created_at
        """,
        access.community["community_id"],
    )
    return [{**dict(row), "files": listed(row["files"])} for row in rows]


async def decide_post(conn, slug: str, moderator: Dict[str, Any], item_id: str, publish: bool, reason: Optional[str]) -> None:
    """item_id: of the post, or of the reply."""
    from app.services.moderation_service import ModerationError, ModerationService  # it needs access_to from here

    access = await moderated(conn, slug, moderator)
    report_id = await conn.fetchval(
        f"SELECT r.report_id {_WAITING_POSTS} AND w.id = $2", access.community["community_id"], item_id
    )
    if not report_id:
        raise ApprovalError(409, "ALREADY_DECIDED", "This no longer waits for approval")
    try:
        await ModerationService(conn).decide(
            str(report_id), moderator, "approve_content" if publish else "delete_content", reason=reason
        )
    except ModerationError as e:
        raise ApprovalError(e.status_code, e.code, e.message)


async def pin_post(conn, slug: str, moderator: Dict[str, Any], post_id: str, pinned: bool) -> None:
    access = await moderated(conn, slug, moderator)
    if not await conn.fetchval(
        """
        UPDATE forum_posts SET is_pinned = $3
        WHERE post_id = $1 AND community_id = $2 AND moderation_status = 'approved' AND NOT is_deleted RETURNING 1
        """,
        post_id, access.community["community_id"], pinned,
    ):
        raise ApprovalError(404, "NOT_FOUND", "We couldn't find this post")


def waiting_message(what: str, title: str) -> str:
    return f"A reply with files in \"{title}\" is waiting for approval." if what == "reply" else f"\"{title}\" is waiting for approval."


async def tell_moderators_waiting(conn, community_id: Any, what: str, title: str, author_id: Any) -> bool:
    """what: post, reply, event or resource. False when the community has nobody to approve it, so the VOCHE Team does it."""
    moderators = await in_charge(conn, community_id, MODERATORS, leave_out=author_id)
    if not moderators:
        return False
    community = await conn.fetchrow("SELECT name, slug FROM communities WHERE community_id = $1", community_id)
    await NotificationService(conn).notify_bulk(moderators, NotificationType.COMMUNITY_UPDATE, {
        "title": f"New {what} in {community['name']}",
        "message": waiting_message(what, title),
        "link": f"/community/{community['slug']}?tab=manage",
    })
    return True


async def in_charge(conn, community_id: Any, roles: Any, leave_out: Any = None) -> List[str]:
    """Who hears that something waits: its people with one of these roles. Where nobody has one: the admins of what it is
    in, and then of the community above that or those that run it together, unless it is hidden. Empty: nobody but the
    VOCHE Team."""
    for where, roles in (
        ("m.community_id = c.community_id", roles),
        ("m.community_id = c.parent_id AND c.visibility <> 'hidden'", MANAGERS),
        ("m.community_id = (SELECT parent_id FROM communities WHERE community_id = c.parent_id) AND c.visibility <> 'hidden'", MANAGERS),
        (f"m.community_id IN ({_RUN_BY}) AND c.visibility <> 'hidden'", MANAGERS),
    ):
        rows = await conn.fetch(
            f"""
            SELECT DISTINCT m.user_id FROM communities c
            JOIN community_members m ON {where} AND m.status = 'active' AND m.role = ANY($2::text[])
            JOIN users u ON u.id = m.user_id AND u.status = 'active'
            WHERE c.community_id = $1 AND m.user_id IS DISTINCT FROM $3::uuid
            """,
            community_id, list(roles), leave_out,
        )
        if rows:
            return [str(row["user_id"]) for row in rows]
    return []


# ======================================================================
# Telling people, and the audit log
# ======================================================================
async def record(conn, manager: Dict[str, Any], community: Dict[str, Any], what: str, **details: Any) -> None:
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
        managers = await in_charge(conn, community["community_id"], MANAGERS)
        service = NotificationService(conn)
        if managers:
            await service.notify_bulk(managers, NotificationType.COMMUNITY_UPDATE, data)
        else:  # nobody runs it yet
            await service.notify_admins(NotificationType.COMMUNITY_UPDATE, data)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the admins of {community['name']}: {e}")
