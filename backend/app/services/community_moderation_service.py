"""
What the moderators of a community do about what is reported there, and about its people.

A report about a post, a reply or a message in the community's chat comes to the moderators of its community as well as to
the VOCHE Team: whoever is first decides. The moderators read what was reported and why, but not who reported it. Some reports are only for the VOCHE Team:
about self-harm, a possible side effect or medical advice, and what the automatic checks found. Nobody decides about
what they wrote themselves.

A warning or a mute only counts in this community, not in the committees and working groups in it. Whoever is muted still
reads everything. Only the VOCHE Team can close an account.
"""
import logging
from typing import Any, Dict, List, Optional

from app.core.errors import ApprovalError
from app.models.content_file_model import FILES_SQL, listed
from app.models.moderation_model import ModerationModel
from app.schemas.notification import NotificationType
from app.services.community_space_service import Access, MANAGERS, MODERATORS, in_charge, in_words, moderated, record
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

# What was reported in community $1, without what person $2 wrote: r the reports, w what they are about, m who wrote it
_REPORTED = """
    FROM (
        SELECT one.target_type, one.target_id,
               COUNT(*) FILTER (WHERE one.source = 'user') AS reports,
               MIN(one.created_at) FILTER (WHERE one.source = 'user') AS reported_at,
               ARRAY_AGG(DISTINCT one.reason) FILTER (WHERE one.source = 'user') AS reasons,
               ARRAY_AGG(one.description ORDER BY one.created_at) FILTER (WHERE one.source = 'user' AND TRIM(one.description) <> '') AS notes,
               (ARRAY_AGG(one.report_id ORDER BY one.created_at))[1] AS report_id
        FROM content_reports one
        WHERE one.target_type IN ('post', 'comment', 'message') AND one.status IN ('pending', 'under_review')
        GROUP BY one.target_type, one.target_id
        HAVING COUNT(*) FILTER (WHERE one.source = 'user') > 0  -- and nothing that is only for the VOCHE Team
           AND NOT BOOL_OR(one.source = 'auto_filter' OR one.priority = 'critical' OR one.escalation IS NOT NULL)
    ) r
    JOIN (
        SELECT 'post' AS kind, p.post_id AS id, p.post_id, NULL::uuid AS comment_id, NULL::uuid AS message_id, NULL::uuid AS channel_id,
               p.community_id, p.title, p.user_id, p.content, p.moderation_status, p.created_at
        FROM forum_posts p WHERE NOT p.is_deleted
        UNION ALL
        SELECT 'comment', c.comment_id, c.post_id, c.comment_id, NULL, NULL,
               p.community_id, p.title, c.user_id, c.content, c.moderation_status, c.created_at
        FROM comments c JOIN forum_posts p ON p.post_id = c.post_id WHERE NOT c.is_deleted AND NOT p.is_deleted
        UNION ALL
        SELECT 'message', d.id, NULL, NULL, d.id, d.channel_id, h.community_id, NULL, d.sender_id, d.body, 'approved', d.created_at
        FROM direct_messages d JOIN chat_channels h ON h.id = d.channel_id WHERE NOT d.is_deleted
    ) w ON w.kind = r.target_type AND w.id = r.target_id
    LEFT JOIN users u ON u.id = w.user_id AND u.status <> 'deleted'
    LEFT JOIN community_members m ON m.community_id = w.community_id AND m.user_id = w.user_id AND m.status = 'active'
    WHERE w.community_id = $1 AND w.user_id IS DISTINCT FROM $2::uuid
"""

# How often the person {who} was warned in community $1
WARNINGS_SQL = "(SELECT COUNT(*) FROM moderation_actions a WHERE a.target_user_id = {who} AND a.community_id = $1 AND a.action_type = 'warn_user')"


# ======================================================================
# Reports
# ======================================================================
async def count_reports(conn, community_id: Any, moderator_id: Any) -> int:
    return await conn.fetchval(f"SELECT COUNT(*) {_REPORTED}", community_id, moderator_id)


async def list_reports(conn, slug: str, moderator: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Each post, reply or message once, with everything that was reported about it. The oldest first."""
    access = await moderated(conn, slug, moderator)
    rows = await conn.fetch(
        f"""
        SELECT w.post_id, w.comment_id, w.message_id, w.community_id, w.title, w.content, w.created_at,
               w.moderation_status <> 'approved' AS is_out_of_sight, r.reports, r.reported_at, r.reasons, COALESCE(r.notes, ARRAY[]::text[]) AS notes,
               (SELECT mine.channel_id FROM chat_members mine WHERE mine.channel_id = w.channel_id AND mine.user_id = $2::uuid) AS chat_id,
               w.user_id AS author_id, u.display_name AS author_name, m.role AS author_role, {WARNINGS_SQL.format(who="w.user_id")} AS warnings,
               {FILES_SQL.format(which="f.post_id = w.post_id AND f.comment_id IS NOT DISTINCT FROM w.comment_id")},
               {FILES_SQL.replace("content_files", "message_files").replace("AS files", "AS message_files").format(which="f.message_id = w.message_id")}
        {_REPORTED} ORDER BY r.reported_at
        """,
        access.community["community_id"], moderator["id"],
    )
    return [{
        **dict(row), "files": listed(row["files"]) or listed(row["message_files"]),
        "can_warn": _refusal(access, moderator, row["author_id"], row["author_role"]) is None,
        "can_mute": _refusal(access, moderator, row["author_id"], row["author_role"], mute=True) is None,
    } for row in rows]


async def decide_report(
    conn, slug: str, moderator: Dict[str, Any], item_id: str, remove: bool, person: Optional[str], days: Optional[int], reason: Optional[str]
) -> None:
    """item_id: of the post, the reply or the message. person: what happens to who wrote it: warn, mute or nothing."""
    from app.services.moderation_service import ModerationError, ModerationService  # it needs tell_moderators from here

    access = await moderated(conn, slug, moderator)
    row = await conn.fetchrow(
        f"SELECT r.report_id, w.user_id, m.role {_REPORTED} AND w.id = $3", access.community["community_id"], moderator["id"], item_id
    )
    if not row:
        raise ApprovalError(409, "ALREADY_DECIDED", "Someone already decided about this")
    if person and (refusal := _refusal(access, moderator, row["user_id"], row["role"], mute=person == "mute")):
        raise refusal
    try:
        await ModerationService(conn).decide(
            str(row["report_id"]), moderator, "delete_content" if remove else "approve_content", reason=reason
        )
    except ModerationError as e:
        raise ApprovalError(e.status_code, e.code, e.message)
    if person == "warn":
        await _warn(conn, access.community, moderator, str(row["user_id"]), reason)
    elif person == "mute":
        await _mute(conn, access.community, moderator, str(row["user_id"]), days, reason)


async def tell_moderators(conn, kind: str, item_id: str, reporter_id: Any) -> None:
    """Something was reported in a community: kind is post, comment or message. Once for each while it waits. Nobody hears
    about a message in a chat that isn't of a community. A failure never undoes the report."""
    try:
        where = {
            "post": "forum_posts p WHERE p.post_id = $1",
            "comment": "comments r JOIN forum_posts p ON p.post_id = r.post_id WHERE r.comment_id = $1",
            "message": "direct_messages d JOIN chat_channels p ON p.id = d.channel_id WHERE d.id = $1",
        }[kind]
        community = await conn.fetchrow(
            f"""
            SELECT c.community_id, c.slug, c.name, item.title FROM (SELECT p.community_id, p.title FROM {where}) item
            JOIN communities c ON c.community_id = item.community_id AND c.is_active AND c.slug IS NOT NULL
            """,
            item_id,
        )
        reported = await conn.fetchrow(
            f"SELECT r.reports, w.user_id {_REPORTED} AND w.id = $3", community["community_id"], None, item_id
        ) if community else None
        if not reported or reported["reports"] > 1:
            return
        moderators = await in_charge(conn, community["community_id"], MODERATORS, leave_out=reported["user_id"])
        await NotificationService(conn).notify_bulk(
            [one for one in moderators if one != str(reporter_id)], NotificationType.COMMUNITY_UPDATE, {
                "title": f"Something was reported in {community['name']}",
                "message": {"post": f"\"{community['title']}\"", "comment": f"A reply in \"{community['title']}\"",
                            "message": "A message in its chat"}[kind],
                "link": f"/community/{community['slug']}?tab=manage",
            },
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the moderators about a reported {kind}: {e}")


# ======================================================================
# Warning and muting someone
# ======================================================================
def _refusal(access: Access, moderator: Dict[str, Any], user_id: Any, role: Optional[str], mute: bool = False) -> Optional[ApprovalError]:
    """Why this moderator can't warn or mute someone with this role here. None: they can."""
    if role is None:
        return ApprovalError(404, "NOT_FOUND", "This person is not in the community")
    if str(user_id) == str(moderator["id"]):
        return ApprovalError(400, "YOURSELF", "You can't do this to yourself")
    if role in MANAGERS and not access.can_name_admins:
        return ApprovalError(403, "OWNERS_ONLY", "Only an owner can warn or mute an admin or an owner")
    if role == "moderator" and not access.can_manage:
        return ApprovalError(403, "ADMINS_ONLY", "Only an admin can warn or mute a moderator")
    if mute and role == "guest":
        return ApprovalError(409, "GUESTS_READ", "Guests only read, so there is nothing to mute")
    return None


async def _to_act_on(conn, slug: str, moderator: Dict[str, Any], user_id: str, mute: bool = False) -> Dict[str, Any]:
    """The community, once it is clear that this moderator may do it."""
    access = await moderated(conn, slug, moderator)
    role = await conn.fetchval(
        "SELECT role FROM community_members WHERE community_id = $1 AND user_id = $2 AND status = 'active'",
        access.community["community_id"], user_id,
    )
    if refusal := _refusal(access, moderator, user_id, role, mute):
        raise refusal
    return access.community


async def warn(conn, slug: str, moderator: Dict[str, Any], user_id: str, reason: str) -> None:
    await _warn(conn, await _to_act_on(conn, slug, moderator, user_id), moderator, user_id, reason)


async def mute(conn, slug: str, moderator: Dict[str, Any], user_id: str, days: int, reason: str) -> None:
    """From now on for this many days: it takes the place of an earlier mute."""
    await _mute(conn, await _to_act_on(conn, slug, moderator, user_id, mute=True), moderator, user_id, days, reason)


async def end_mute(conn, slug: str, moderator: Dict[str, Any], user_id: str) -> None:
    community = await _to_act_on(conn, slug, moderator, user_id)
    async with conn.transaction():
        if not await conn.fetchval(
            """
            UPDATE community_members SET muted_until = NULL, updated_at = NOW()
            WHERE community_id = $1 AND user_id = $2 AND muted_until > NOW() RETURNING 1
            """,
            community["community_id"], user_id,
        ):
            raise ApprovalError(409, "NOT_MUTED", "This person is not muted any more")
        await record(conn, moderator, community, "member_unmuted", member_id=user_id)
    await _tell(conn, user_id, community, f"You can write again in {community['name']}", "Its moderators ended your mute.")


async def _warn(conn, community: Dict[str, Any], moderator: Dict[str, Any], user_id: str, reason: str) -> None:
    async with conn.transaction():
        await _record_action(conn, community, moderator, user_id, "warn_user", reason)
        await record(conn, moderator, community, "member_warned", member_id=user_id, reason=reason)
    await _tell(conn, user_id, community, f"Warning from the moderators of {community['name']}",
                f"Please follow the rules of the community. Reason: {reason}")


async def _mute(conn, community: Dict[str, Any], moderator: Dict[str, Any], user_id: str, days: int, reason: str) -> None:
    async with conn.transaction():
        until = await conn.fetchval(
            """
            UPDATE community_members SET muted_until = NOW() + $3 * INTERVAL '1 day', updated_at = NOW()
            WHERE community_id = $1 AND user_id = $2 AND status = 'active' RETURNING muted_until
            """,
            community["community_id"], user_id, days,
        )
        if not until:  # they just left
            raise ApprovalError(404, "NOT_FOUND", "This person is not in the community")
        await _record_action(conn, community, moderator, user_id, "mute_user", reason, days)
        await record(conn, moderator, community, "member_muted", member_id=user_id, reason=reason, days=days)
    await _tell(conn, user_id, community, f"You are muted in {community['name']}",
                f"Until {in_words(until)} you can read everything there, but not write. Reason: {reason}")


async def _record_action(
    conn, community: Dict[str, Any], moderator: Dict[str, Any], user_id: str, action: str, reason: str, days: Optional[int] = None
) -> None:
    """Next to what the VOCHE Team decides, so that the team knows about it if the same person does it elsewhere too."""
    await ModerationModel(conn).record_action(
        moderator_id=str(moderator["id"]), target_user_id=user_id, report_id=None, target_type="user", target_id=user_id,
        action_type=action, reason=reason, duration_hours=days * 24 if days else None, community_id=community["community_id"],
    )


async def _tell(conn, user_id: str, community: Dict[str, Any], title: str, message: str) -> None:
    """Nobody can switch these off. A failure never undoes what was decided."""
    try:
        await NotificationService(conn).notify_user(user_id, NotificationType.MODERATION_ACTION, {
            "title": title, "message": message, "link": f"/community/{community['slug']}",
        })
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell {user_id} what the moderators decided: {e}")
