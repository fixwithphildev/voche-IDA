"""
Content moderation: the automatic filter and moderator decisions.

The filter scores text with the editable rules in app/core/moderation_rules.py.
Possible side effects and medical advice are only flagged, never held: they reach the queue
with a pharmacovigilance or legal escalation tag, and flag_text() lets any block use the filter.
Moderator decisions change the content's status, can warn, suspend or ban its author,
close every open report on that content, and are recorded in moderation_actions,
the audit log and a notification to the author.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core import moderation_rules as rules
from app.core.roles import is_admin, is_security
from app.models.chat_model import ChatModel
from app.models.content_file_model import ContentFileModel
from app.models.moderation_model import ModerationModel, OPEN_REPORT_STATUSES, REPORTABLE
from app.schemas.notification import NotificationType
from app.services import attachment_service as attachments
from app.services import chat_service as chats
from app.services import announcement_service, mention_service, post_follow_service
from app.services.audit_service import AuditService
from app.services.community_moderation_service import tell_moderators
from app.services.community_space_service import tell_moderators_waiting, waiting_message
from app.services.item_access import access_to_item
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


# ======================================================================
# AUTOMATIC FILTER
# ======================================================================

_COMPILED = {
    category: [(re.compile(rule.pattern, re.IGNORECASE), rule) for rule in category_rules]
    for category, category_rules in rules.RULES.items()
}
_LINK = re.compile(r"(https?://|www\.)\S+", re.IGNORECASE)
# The same character many times in a row, ignoring Markdown lines like "----------" and "......"
_REPEATED = re.compile(r"([^\s\-=_*#~.])\1{%d,}" % (rules.REPEATED_CHARACTERS - 1))


@dataclass(frozen=True)
class FilterMatch:
    category: str
    label: str
    weight: float


@dataclass
class FilterResult:
    score: float = 0.0
    matches: List[FilterMatch] = field(default_factory=list)
    # The score without the flag-only categories (side effects, medical advice): only it can hold content
    hold_score: float = 0.0

    @property
    def held(self) -> bool:
        """Kept out of public view until a moderator approves it."""
        return self.hold_score >= rules.HOLD_THRESHOLD

    @property
    def needs_review(self) -> bool:
        """Sent to the moderation queue (held content always is)."""
        return self.score >= rules.FLAG_THRESHOLD

    @property
    def category(self) -> Optional[str]:
        """The report reason: self-harm first, otherwise the category with the most weight."""
        if not self.matches:
            return None
        if any(m.category == "self_harm" for m in self.matches):
            return "self_harm"
        totals: Dict[str, float] = {}
        for m in self.matches:
            totals[m.category] = totals.get(m.category, 0) + m.weight
        return max(totals, key=totals.get)

    @property
    def priority(self) -> str:
        if any(m.category == "self_harm" for m in self.matches):
            return "critical"
        if self.held or any(m.category == "side_effect" for m in self.matches):
            return "high"
        return "normal"

    @property
    def escalation(self) -> Optional[str]:
        """pharmacovigilance for a possible side effect (first), legal for possible medical advice."""
        found = {m.category for m in self.matches}
        for category in ("side_effect", "medical_advice"):
            if category in found:
                return rules.ESCALATION[category]
        return None

    @property
    def reason(self) -> Optional[str]:
        if not self.matches:
            return None
        labels = sorted({m.label for m in self.matches})
        return ("Automatic filter: " + "; ".join(labels))[:255]


def score_content(*texts: Optional[str]) -> FilterResult:
    """Score a post's title and content (or a comment) with the moderation rules."""
    text = "\n".join(t for t in texts if t)
    if not text.strip():
        return FilterResult()

    matches: List[FilterMatch] = []
    for category, compiled in _COMPILED.items():
        for regex, rule in compiled:
            if regex.search(text):
                matches.append(FilterMatch(category, rule.label, rule.weight))

    links = len(_LINK.findall(text))
    if links >= rules.LINKS_TO_HOLD:
        matches.append(FilterMatch("spam", f"{links} links", rules.LINKS_HOLD_WEIGHT))
    elif links >= rules.LINKS_TO_FLAG:
        matches.append(FilterMatch("spam", f"{links} links", rules.LINKS_FLAG_WEIGHT))

    letters = [c for c in text if c.isalpha()]
    if len(letters) >= rules.SHOUTING_MIN_LETTERS:
        if sum(c.isupper() for c in letters) / len(letters) >= rules.SHOUTING_RATIO:
            matches.append(FilterMatch("spam", "written in capitals", rules.SHOUTING_WEIGHT))

    if _REPEATED.search(text):
        matches.append(FilterMatch("spam", "repeated characters", rules.REPEATED_WEIGHT))

    totals: Dict[str, float] = {}
    for m in matches:
        totals[m.category] = totals.get(m.category, 0) + m.weight
    capped = {
        category: min(total, rules.CATEGORY_MAX_WEIGHT.get(category, 1.0))
        for category, total in totals.items()
    }
    score = sum(capped.values())
    hold_score = sum(v for category, v in capped.items() if category not in rules.FLAG_ONLY)
    return FilterResult(
        score=round(min(score, 1.0), 2), matches=matches, hold_score=round(min(hold_score, 1.0), 2)
    )


async def flag_for_review(conn, target_type: str, target_id: str, content: Optional[str], check: FilterResult) -> None:
    """Send content the filter flagged to the VOCHE Team's queue (one open automatic report per item:
    a later edit refreshes it), and alert the team when it can't wait."""
    if not check.needs_review:
        return
    report = await ModerationModel(conn).save_auto_report(
        target_type=target_type,
        target_id=target_id,
        content=content,
        reason=check.category or "other",
        description=check.reason,
        priority=check.priority,
        escalation=check.escalation,
    )
    if not report["was_critical"]:
        await alert_admins_if_urgent(conn, report)
    if not report["was_escalated"]:
        await alert_team_if_escalated(conn, report)


async def send_for_approval(conn, target_type: str, target_id: str, content: str) -> None:
    """A new post, or a reply with files, where each one is approved first. Nothing is wrong with it."""
    await ModerationModel(conn).save_auto_report(
        target_type=target_type, target_id=target_id, content=content, reason="other",
        description="Waiting for approval", priority="normal", source="approval",
    )


async def tell_team_waiting(conn, what: str, community_id: Any, title: str, author_id: Any) -> None:
    """what: post or reply. The moderators of its community are told. For the open forums, and a community without any, the
    whole VOCHE Team. A failure never undoes what was written."""
    try:
        if await tell_moderators_waiting(conn, community_id, what, title, author_id):
            return
        await NotificationService(conn).notify_admins(NotificationType.MODERATION_ACTION, {
            "title": f"New {what} to review",
            "message": waiting_message(what, title),
            "link": "/admin?tab=moderation&view=posts",
        }, include_security=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not tell the team about a new {what}: {e}")


async def flag_text(conn, target_type: str, target_id: str, *texts: Optional[str]) -> FilterResult:
    """Check any block's text (a Request, a story, a review...) and flag it for the VOCHE Team if needed.
    Never hides or changes the content: the caller decides what to do with the result."""
    check = score_content(*texts)
    await flag_for_review(conn, target_type, str(target_id), "\n\n".join(t for t in texts if t), check)
    return check


# ======================================================================
# MODERATOR DECISIONS
# ======================================================================

USER_ACTIONS = {"warn_user", "suspend_user", "ban_user"}
CONTENT_STATUS_FOR_ACTION = {
    "approve_content": "approved",
    "hide_content": "hidden",
    "delete_content": "removed",
}
VISIBLE = "approved"

# The same decisions on other content a moderator can take down, in that table's own words.
# Approving never changes a guide: the team that writes guides also archives them.
OTHER_CONTENT_STATUS = {
    "experience_review": {"approve_content": "published", "hide_content": "hidden", "delete_content": "removed"},
    "guide": {"hide_content": "archived", "delete_content": "archived"},
}

# Reports that can't wait their turn in the queue
REPORT_PRIORITY = {"self_harm": "critical", "side_effect": "high"}

ESCALATIONS = ("pharmacovigilance", "legal")


class ModerationError(Exception):
    """A report or decision that can't be applied. status_code is the HTTP status to return."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class ModerationService:
    def __init__(self, conn):
        self.conn = conn
        self.model = ModerationModel(conn)

    async def report(
        self,
        reporter_id: str,
        target_type: str,
        target_id: str,
        reason: str,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send any content to the moderation queue."""
        content_target = target_type in ("post", "comment")
        if not content_target and target_type not in REPORTABLE:
            raise ModerationError(
                400, "NOT_REPORTABLE", f"This type of content can't be reported yet: {target_type}"
            )

        target = await self.model.get_target(target_type, target_id)
        if content_target:
            found = target and not target["is_deleted"]
        else:
            found = target and target["visible"]
        if found and target.get("community_id"):  # what is in a private community doesn't exist for the others
            reporter = await self.model.get_user(reporter_id)
            found = await access_to_item(self.conn, reporter, target_type, target_id, target["community_id"])
        if not found:
            raise ModerationError(404, "NOT_FOUND", f"{target_type.replace('_', ' ').capitalize()} not found")
        if target_type == "user" and str(target_id) == str(reporter_id):
            raise ModerationError(400, "OWN_ACCOUNT", "You can't report your own account")
        if target_type == "message":
            # Only someone in the chat sees the message; nobody reports their own
            in_chat = await self.conn.fetchval(
                "SELECT 1 FROM chat_members WHERE channel_id = $1 AND user_id = $2", target["channel_id"], reporter_id,
            )
            if not in_chat:
                raise ModerationError(404, "NOT_FOUND", "Message not found")
            if str(target["author_id"]) == str(reporter_id):
                raise ModerationError(400, "OWN_MESSAGE", "You can't report your own message")

        async with self.conn.transaction():
            if await self.model.has_reported(reporter_id, target_type, target_id):
                raise ModerationError(409, "CONFLICT", "You have already reported this content")
            report = await self.model.save_user_report(
                reporter_id=reporter_id,
                target_type=target_type,
                target_id=target_id,
                content=target["content"] or target["title"],
                reason=reason,
                description=description,
                priority=REPORT_PRIORITY.get(reason, "normal"),
                escalation=rules.ESCALATION.get(reason),
            )
            # Reports from 3 different users hide a post or comment until a moderator reviews it
            await self.model.flag_if_reported_enough(target_type, target_id)

        await alert_admins_if_urgent(self.conn, report)
        await alert_team_if_escalated(self.conn, report)
        if content_target or target_type == "message":
            await tell_moderators(self.conn, target_type, target_id, reporter_id)
        return report

    async def reported_file(self, report_id: str, file_id: str, member: Dict[str, Any]) -> Dict[str, Any]:
        """A link to a file of a reported post, reply or message, for the VOCHE Team and only while the report is open.
        It is recorded for a message: nobody outside the chat could read that before."""
        report = await self.conn.fetchrow("SELECT target_type, target_id, status FROM content_reports WHERE report_id = $1", report_id)
        if report and report["target_type"] in ("post", "comment"):
            file = await ContentFileModel(self.conn).find(file_id)
            if not file or report["target_id"] != (file["comment_id"] or file["post_id"]) or report["status"] not in OPEN_REPORT_STATUSES \
                    or (report["target_type"] == "post") != (file["comment_id"] is None):
                raise ModerationError(404, "NOT_FOUND", "File not found")
            return await attachments.link(file)
        file = await ChatModel(self.conn).file(file_id)
        if not report or not file or report["target_type"] != "message" or report["target_id"] != file["message_id"] \
                or report["status"] not in OPEN_REPORT_STATUSES:
            raise ModerationError(404, "NOT_FOUND", "File not found")
        link = await attachments.link(file)
        await AuditService(self.conn).log_team_file_access(
            member, "chat_file", "message", str(file["message_id"]), owner_id=file["sender_id"],
            details={"report_id": str(report_id), "file_id": str(file_id)},
        )
        return link

    # ------------------------------------------------------------------
    # Escalations: possible side effects and medical advice
    # ------------------------------------------------------------------
    async def set_escalation(
        self, report_id: str, staff: Dict[str, Any], escalation: Optional[str], note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Add, change or remove a report's escalation tag (not once it was passed on)."""
        if escalation is not None and escalation not in ESCALATIONS:
            raise ModerationError(400, "INVALID_ESCALATION", "Choose pharmacovigilance or legal")
        async with self.conn.transaction():
            report = await self.model.get_report_for_update(report_id)
            if not report:
                raise ModerationError(404, "NOT_FOUND", "Report not found")
            if report["escalation_sent_at"]:
                raise ModerationError(409, "ALREADY_SENT", "This report was already passed on")
            if report["escalation"] == escalation:
                return await self.model.get_escalation(report_id)
            await self.model.set_escalation(report_id, escalation)
            await AuditService(self.conn).log_action(
                user_id=str(staff["id"]),
                action="moderation.escalation_removed" if escalation is None else "moderation.escalation_set",
                target_type=report["target_type"],
                target_id=str(report["target_id"]),
                metadata={
                    "report_id": str(report["report_id"]),
                    "escalation": {"before": report["escalation"], "after": escalation},
                    "note": note,
                },
            )
        updated = await self.model.get_escalation(report_id)
        if escalation == "pharmacovigilance":
            await alert_team_if_escalated(self.conn, {**report, "escalation": escalation, "was_escalated": False})
        return updated

    async def mark_escalation_sent(self, report_id: str, staff: Dict[str, Any], note: str) -> Dict[str, Any]:
        """Record that the VOCHE Team passed a tagged report on: to whom, or a reference number."""
        note = (note or "").strip()
        if not note:
            raise ModerationError(422, "NOTE_REQUIRED", "Say who it was sent to, or give a reference")
        async with self.conn.transaction():
            report = await self.model.get_report_for_update(report_id)
            if not report:
                raise ModerationError(404, "NOT_FOUND", "Report not found")
            if not report["escalation"]:
                raise ModerationError(400, "NOT_ESCALATED", "Tag the report for pharmacovigilance or legal first")
            if report["escalation_sent_at"]:
                raise ModerationError(409, "ALREADY_SENT", "This report was already passed on")
            await self.model.mark_escalation_sent(report_id, str(staff["id"]), note)
            await AuditService(self.conn).log_action(
                user_id=str(staff["id"]),
                action="moderation.escalation_sent",
                target_type=report["target_type"],
                target_id=str(report["target_id"]),
                metadata={"report_id": str(report["report_id"]), "escalation": report["escalation"], "note": note},
            )
        return await self.model.get_escalation(report_id)

    async def queue(self, **filters) -> Dict[str, Any]:
        return await self.model.list_queue(**filters)

    async def decide(
        self,
        report_id: str,
        moderator: Dict[str, Any],
        action: str,
        reason: Optional[str] = None,
        duration_hours: Optional[int] = None,
        remove_content: bool = False,
    ) -> Dict[str, Any]:
        moderator_id = str(moderator["id"])
        if action == "ban_user" and not is_admin(moderator):
            raise ModerationError(403, "ADMIN_ONLY", "Only admins can ban an account. Suspend it instead")

        async with self.conn.transaction():
            report = await self.model.get_report_for_update(report_id)
            if not report:
                raise ModerationError(404, "NOT_FOUND", "Report not found")
            if report["status"] not in OPEN_REPORT_STATUSES:
                raise ModerationError(409, "ALREADY_DECIDED", "This report has already been decided")

            target = await self.model.get_target(report["target_type"], str(report["target_id"]))
            content_target = target is not None and report["target_type"] in ("post", "comment")
            message = target if report["target_type"] == "message" else None  # can be removed, not hidden
            # The status each decision gives this content; None when it can't be taken down
            statuses = None
            if content_target:
                statuses = CONTENT_STATUS_FOR_ACTION
            elif target is not None:
                statuses = OTHER_CONTENT_STATUS.get(report["target_type"])
            if report["target_type"] == "user":
                author_id = str(report["target_id"])
            else:
                author_id = str(target["author_id"]) if target and target.get("author_id") else None

            removes_message = bool(message) and (action == "delete_content" or remove_content)
            if action in CONTENT_STATUS_FOR_ACTION and action != "approve_content" and not (statuses or removes_message):
                raise ModerationError(400, "NO_CONTENT", "This report has no post or comment to act on")
            if message and action == "delete_content" and not message["visible"]:
                raise ModerationError(400, "NO_CONTENT", "This message is already deleted. Resolve the report instead")
            if action == "resolve_report" and content_target:
                raise ModerationError(400, "NOT_ALLOWED", "Approve, hide or delete a post or comment instead")
            if remove_content and not (statuses or message):
                raise ModerationError(400, "NO_CONTENT", "This report has no post or comment to remove")

            author = await self.model.get_user(author_id) if author_id else None
            if action in USER_ACTIONS:
                if not author or author.get("status") == "deleted":
                    raise ModerationError(400, "NO_AUTHOR", "The author's account no longer exists")
                if author_id == moderator_id:
                    raise ModerationError(400, "OWN_ACCOUNT", "You can't take action against your own account")
                if is_admin(author):
                    raise ModerationError(400, "ADMIN_ACCOUNT", "Admin accounts can't be warned, suspended or banned")
                if is_security(author) and not is_admin(moderator):
                    raise ModerationError(400, "TEAM_ACCOUNT", "Only admins can act on a VOCHE Team account")

            # 1. The content
            old_status = None
            if statuses:
                old_status = target["moderation_status" if content_target else "status"]
            new_status = old_status
            if statuses:
                if action in statuses:
                    new_status = statuses[action]
                elif remove_content:
                    new_status = statuses["delete_content"]
                if new_status != old_status:
                    await self.model.set_content_status(
                        report["target_type"], str(report["target_id"]), new_status,
                        clear_flag=(new_status == VISIBLE),
                    )
                    if report["target_type"] == "comment":
                        await self.model.recount_replies(str(target["post_id"]))
                    elif content_target:
                        await self.model.recount_posts(str(target["post_id"]))
            elif message:
                old_status = new_status = VISIBLE if message["visible"] else "removed"
                if removes_message and message["visible"]:
                    new_status = "removed"
                    await ChatModel(self.conn).delete_message(str(report["target_id"]))

            # 2. The author
            suspended_until = None
            if action == "suspend_user":
                suspended_until = datetime.now(timezone.utc) + timedelta(hours=duration_hours)
                await self.model.suspend_user(author_id, suspended_until, reason)
            elif action == "ban_user":
                await self.model.suspend_user(author_id, None, reason)

            # 3. The reports: this one and every other open report on the same content
            report_status = "dismissed" if action == "approve_content" else "actioned"
            closed = await self.model.close_reports(
                report, report_status, moderator_id, action, reason,
                whole_target=target is not None or report["target_type"] == "user",
            )
            if content_target and new_status == "removed":
                await self.model.close_approvals(str(target["post_id"]))
            # The files of something that was deleted were only kept for this
            files = await ChatModel(self.conn).drop_files(message_id=str(report["target_id"])) if message else \
                await ContentFileModel(self.conn).drop(post_id=str(target["post_id"])) if content_target else []

            # 4. The record
            await self.model.record_action(
                moderator_id=moderator_id,
                target_user_id=author_id,
                report_id=str(report["report_id"]),
                target_type=report["target_type"],
                target_id=str(report["target_id"]),
                action_type=action,
                reason=reason,
                duration_hours=duration_hours if action == "suspend_user" else None,
            )
            if remove_content and action in USER_ACTIONS and new_status != old_status:
                await self.model.record_action(
                    moderator_id=moderator_id,
                    target_user_id=author_id,
                    report_id=str(report["report_id"]),
                    target_type=report["target_type"],
                    target_id=str(report["target_id"]),
                    action_type="delete_content",
                    reason=reason,
                )

            await AuditService(self.conn).log_action(
                user_id=moderator_id,
                action=f"moderation.{action}",
                target_type=report["target_type"],
                target_id=str(report["target_id"]),
                metadata={
                    "report_id": str(report["report_id"]),
                    "author_id": author_id,
                    "reason": reason,
                    "duration_hours": duration_hours if action == "suspend_user" else None,
                    "content_status": {"before": old_status, "after": new_status},
                    "reports_closed": closed,
                },
            )

        await attachments.delete(files)
        if message and new_status != old_status:
            await chats.tell_deleted(self.conn, str(message["channel_id"]), str(report["target_id"]))

        if content_target and new_status == VISIBLE and new_status != old_status:
            mentioned = await mention_service.tell(self.conn, str(target["post_id"]))
            await post_follow_service.tell(self.conn, str(target["post_id"]), leave_out=mentioned)
            await announcement_service.tell_members(self.conn, str(target["post_id"]), leave_out=mentioned)

        # 5. Tell the author (after the decision is saved; a failed notification doesn't undo it)
        if author_id and author and author.get("status") != "deleted":
            told = self._author_message(
                action, report["target_type"], reason, old_status, new_status, suspended_until
            )
            if told:
                link = None
                if content_target and new_status == VISIBLE:
                    link = f"/community/{target['community_id']}/posts/{target['post_id']}"
                try:
                    await NotificationService(self.conn).notify_user(
                        user_id=author_id,
                        notif_type=NotificationType.MODERATION_ACTION,
                        data={**told, "link": link},
                    )
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"Could not notify user {author_id} about moderation: {e}")

        return {
            "report_id": str(report["report_id"]),
            "action": action,
            "report_status": report_status,
            "reports_closed": closed,
            "content_status": new_status,
            "author_status": "suspended" if action in ("suspend_user", "ban_user") else (author or {}).get("status"),
            "suspended_until": suspended_until,
        }

    @staticmethod
    def _author_message(
        action: str,
        target_type: str,
        reason: Optional[str],
        old_status: Optional[str],
        new_status: Optional[str],
        suspended_until: Optional[datetime],
    ) -> Optional[Dict[str, str]]:
        """What the author is told. Nothing when a report about visible content is dismissed."""
        thing = {
            "comment": "reply", "message": "message", "experience_review": "review", "guide": "guide",
        }.get(target_type, "post")
        because = f" Reason: {reason}" if reason else ""

        if action == "approve_content":
            visible = OTHER_CONTENT_STATUS.get(target_type, CONTENT_STATUS_FOR_ACTION).get("approve_content")
            if old_status and old_status != visible and new_status == visible:
                return {
                    "title": f"Your {thing} is now visible",
                    "message": f"A moderator reviewed your {thing} and published it.",
                }
            return None
        if old_status == "pending" and action in ("hide_content", "delete_content"):  # nobody else ever saw it
            return {
                "title": f"Your {thing} was not published",
                "message": f"A moderator checked your {thing} and did not publish it.{because}",
            }
        if action == "hide_content":
            return {
                "title": f"Your {thing} was hidden",
                "message": f"A moderator hid your {thing} from "
                           f"{'the site' if target_type in OTHER_CONTENT_STATUS else 'the community'}.{because}",
            }
        if action == "delete_content":
            return {
                "title": f"Your {thing} was removed",
                "message": f"A moderator removed your {thing} for breaking the Code of Conduct.{because}",
            }

        taken_down = OTHER_CONTENT_STATUS.get(target_type, CONTENT_STATUS_FOR_ACTION)["delete_content"]
        removed = f" Your {thing} was also removed." if new_status != old_status and new_status == taken_down else ""
        if action == "warn_user":
            return {
                "title": "Warning from the moderators",
                "message": f"Please follow the Code of Conduct.{because}{removed}",
            }
        if action == "suspend_user":
            until = suspended_until.strftime("%d %b %Y, %H:%M UTC") if suspended_until else ""
            return {
                "title": "Your account was suspended",
                "message": f"Your account is suspended until {until}.{because}{removed}",
            }
        if action == "ban_user":
            return {
                "title": "Your account was banned",
                "message": f"Your account was permanently suspended.{because}{removed}",
            }
        return None


async def alert_admins_if_urgent(conn, report: Optional[Dict[str, Any]]) -> None:
    """A report that may concern self-harm can't wait until someone opens the queue:
    every admin is notified, once per reported content while its reports are open."""
    if not report or report.get("priority") != "critical":
        return
    try:
        open_critical = await conn.fetchval(
            """
            SELECT COUNT(*) FROM content_reports
            WHERE target_type = $1 AND target_id = $2 AND priority = 'critical'
              AND status = ANY($3::text[])
            """,
            report["target_type"], report["target_id"], list(OPEN_REPORT_STATUSES),
        )
        if open_critical and open_critical > 1:
            return  # admins were already told about this content
        await NotificationService(conn).notify_admins(NotificationType.MODERATION_ACTION, {
            "title": "Urgent report: possible self-harm",
            "message": "Reported content may mention self-harm. Please review it in the moderation queue.",
            "link": "/admin?tab=moderation",
        }, include_security=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not alert admins about an urgent report: {e}")


async def alert_team_if_escalated(conn, report: Optional[Dict[str, Any]]) -> None:
    """A possible side effect may have to be passed on within a deadline: Security and admins are
    told once per content while it has a pharmacovigilance report that wasn't passed on yet."""
    if not report or report.get("escalation") != "pharmacovigilance" or report.get("was_escalated"):
        return
    try:
        waiting = await conn.fetchval(
            """
            SELECT COUNT(*) FROM content_reports
            WHERE target_type = $1 AND target_id = $2
              AND escalation = 'pharmacovigilance' AND escalation_sent_at IS NULL
            """,
            report["target_type"], report["target_id"],
        )
        if waiting and waiting > 1:
            return  # the team was already told about this content
        await NotificationService(conn).notify_admins(NotificationType.MODERATION_ACTION, {
            "title": "Possible side effect to pass on",
            "message": "Content may describe a side effect. Please review it and pass it on for pharmacovigilance.",
            "link": "/admin?tab=reports&view=escalations",
        }, include_security=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Could not alert the team about a pharmacovigilance report: {e}")
