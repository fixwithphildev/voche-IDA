"""
Notification Service — Reusable business logic for notifications.

This is the CENTRAL notification dispatch service used across the entire platform:
  - HCP verification flow
  - Content moderation
  - Admin actions
  - Trial alerts
  - Event reminders
  - Organization membership

Routes call this service; this service calls NotificationModel.
"""
import json
import logging
from typing import Optional, Dict, Any, List, Set
from datetime import datetime

from app.models.notification_model import NotificationModel
from app.schemas.notification import NotificationType, NotificationPreferences
from app.services.connection_manager import manager as live_notifications

logger = logging.getLogger(__name__)

ALWAYS_TOLD = (NotificationType.MODERATION_ACTION, NotificationType.VERIFICATION_UPDATE)  # nobody can switch these off


class NotificationService:
    """
    High-level notification operations.
    Transform events into specific, guarded notifications.
    """

    def __init__(self, conn):
        self.conn = conn
        self.model = NotificationModel(conn)
        # Internal imports to avoid circular deps
        from app.models.system_model import SystemModel
        from app.models.user_model import UserModel
        self.system_model = SystemModel(conn)
        self.user_model = UserModel(conn)

    # ── PUBLIC API ──────────────────────────────────────────────────────

    async def notify_user(
        self,
        user_id: str,
        notif_type: NotificationType,
        data: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        CENTRAL DISPATCH: Send a notification to a specific user.
        - Checks guard layer (preferences)
        - Maps data → title/message
        - Persists to DB
        """
        # 1. Guard Check: Is this type enabled for this user?
        if not await self._should_notify(user_id, notif_type):
            logger.debug(f"Notification suppressed for user {user_id} (Type: {notif_type})")
            return None

        # 2. Content Mapping: Get localized title/message/link
        content = self._map_event_to_notification(notif_type, data)
        if not content:
            logger.warning(f"No mapping found for notification type: {notif_type}")
            return None

        # 3. Persistence
        return await self.create_notification(
            user_id=user_id,
            notif_type=notif_type.value, # Persist as string value
            title=content["title"],
            message=content["message"],
            link=content.get("link"),
        )

    async def create_notification(
        self,
        user_id: str,
        notif_type: str,
        title: str,
        message: str,
        link: Optional[str] = None,
        expires_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Low-level create (bypass guard if needed, e.g. for critical system alerts)."""
        try:
            notification = await self.model.create(
                user_id=user_id,
                notif_type=notif_type,
                title=title,
                message=message,
                link=link,
                expires_at=expires_at,
            )
        except Exception as e:
            logger.error(f"Failed to create notification for user {user_id}: {e}")
            return {}
        await self._push_live([notification])
        return notification

    async def _insert_many(self, notifications: List[Dict[str, Any]]) -> int:
        """Save several notifications and push each one to its user's open tabs."""
        rows = await self.model.bulk_create_returning(notifications)
        await self._push_live(rows)
        return len(rows)

    @staticmethod
    async def _push_live(notifications: List[Dict[str, Any]]) -> None:
        """Send new notifications to the users' open tabs. Never fails the caller:
        the notification is saved, and the frontend's refresh picks it up anyway."""
        try:
            await live_notifications.publish_many(
                (str(n["user_id"]), {"type": "notification", "notification": n})
                for n in notifications if n
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not push live notifications: {e}")

    async def notify_admins(
        self,
        notif_type: NotificationType,
        data: Dict[str, Any],
        include_security: bool = False,
    ) -> int:
        """Shorthand for notifying all active admins (usually bypasses patient guards).
        include_security: also Security staff, for what they review."""
        try:
            admin_ids = await (self.model.get_security_user_ids() if include_security else self.model.get_admin_user_ids())
            if not admin_ids:
                return 0

            content = self._map_event_to_notification(notif_type, data)
            if not content:
                return 0

            notifications = [
                {
                    "user_id": admin_id,
                    "type": notif_type.value,
                    "title": content["title"],
                    "message": content["message"],
                    "link": content.get("link"),
                    "expires_at": None,
                }
                for admin_id in admin_ids
            ]

            return await self._insert_many(notifications)
        except Exception as e:
            logger.error(f"Failed to notify admins: {e}")
            return 0

    async def notify_bulk(
        self,
        user_ids: List[str],
        notif_type: NotificationType,
        data: Dict[str, Any],
    ) -> int:
        """
        Send the same notification to multiple users (with preference checks).
        """
        if not user_ids:
            return 0

        try:
            content = self._map_event_to_notification(notif_type, data)
            if not content:
                return 0

            wants = await self._who_wants(user_ids, notif_type)
            notifications = [
                {
                    "user_id": uid,
                    "type": notif_type.value,
                    "title": content["title"],
                    "message": content["message"],
                    "link": content.get("link"),
                    "expires_at": None,
                }
                for uid in user_ids if uid in wants
            ]

            if not notifications:
                return 0
                
            return await self._insert_many(notifications)
        except Exception as e:
            logger.error(f"Failed to bulk notify: {e}")
            return 0

    # ── GUARD LAYER ───────────────────────────────────────────────────

    async def _should_notify(self, user_id: str, notif_type: NotificationType) -> bool:
        """
        Check if the user wants this specific notification type.
        Fetches 'notification_preferences' and validates against schema.
        """
        # Moderation decisions and licence results are always delivered: users can't turn off
        # being told their post was removed or their licence was rejected
        if notif_type in ALWAYS_TOLD:
            return True
        try:
            user = await self.user_model.get_by_id(user_id)
            if not user or not user.get("notification_preferences"):
                return True # Default to true if no prefs found

            return self._switched_on(user["notification_preferences"], notif_type)
        except Exception as e:
            logger.error(f"Guard check failed for user {user_id}: {e}")
            return True # Fallback to true (safety first)

    async def _who_wants(self, user_ids: List[str], notif_type: NotificationType) -> Set[str]:
        """The same check for many people, with one question to the database."""
        if notif_type in ALWAYS_TOLD:
            return set(user_ids)
        rows = await self.conn.fetch("SELECT id, notification_preferences FROM users WHERE id = ANY($1::uuid[])", list(user_ids))
        off = set()
        for row in rows:
            try:
                prefs = row["notification_preferences"]
                prefs = json.loads(prefs) if isinstance(prefs, str) else prefs
                if prefs and not self._switched_on(prefs, notif_type):
                    off.add(str(row["id"]))
            except Exception as e:  # noqa: BLE001
                logger.error(f"Guard check failed for user {row['id']}: {e}")
        return {uid for uid in user_ids if str(uid) not in off}

    @staticmethod
    def _switched_on(prefs_raw: Dict[str, Any], notif_type: NotificationType) -> bool:
        """Types not listed are considered ENABLED by default."""
        return NotificationPreferences(**prefs_raw).notificationTypes.get(notif_type, True)

    # ── EVENT MAPPING ──────────────────────────────────────────────────

    @staticmethod
    def _map_event_to_notification(
        notif_type: NotificationType, data: Dict[str, Any]
    ) -> Optional[Dict[str, str]]:
        """
        CENTRAL COPY: Map enum key to title/message.
        Everything user-facing is defined HERE.
        """
        trial_count = data.get("count", 1)
        m = {
            # Clinical
            NotificationType.TRIAL_MATCH: {
                "title": "New trials for you 🔬",
                "message": f"{trial_count} new trials match your profile. You can see them on the trials page.",
                "link": "/trials",
            } if trial_count > 1 else {
                "title": "New Trial Match Found 🔬",
                "message": f"Good news! A new trial matches your profile: {data.get('trial_title')}",
                "link": f"/trials/{data.get('trial_id')}",
            },
            NotificationType.TRIAL_ALERT: {
                "title": "Clinical Trial Alert",
                "message": f"{trial_count} new trials match your trial alerts. You can see them on the trials page.",
                "link": "/trials",
            } if trial_count > 1 else {
                "title": "Clinical Trial Alert",
                "message": f"Update for trial {data.get('trial_title')}: {data.get('reason')}",
                "link": f"/trials/{data.get('trial_id')}",
            },

            # Community
            NotificationType.COMMUNITY_REPLY: {
                "title": "New reply",
                "message": data.get("message", "There is a new reply in a discussion you follow."),
                "link": data.get("link"),
            },
            NotificationType.COMMUNITY_LIKE: {
                "title": "New reaction",
                "message": data.get("message", "Someone reacted to what you wrote."),
                "link": data.get("link"),
            },
            # Joining and running a community (community_space_service writes the wording)
            NotificationType.COMMUNITY_UPDATE: {
                "title": data.get("title", "Community update"),
                "message": data.get("message", "There is an update on one of your communities."),
                "link": data.get("link"),
            },
            # Someone wrote @ and your name (mention_service writes the wording)
            NotificationType.COMMUNITY_MENTION: {
                "title": data.get("title", "You are mentioned"),
                "message": data.get("message", "Someone mentioned you in a discussion."),
                "link": data.get("link"),
            },

            # Events (event_reminder_service writes the wording of the reminders)
            NotificationType.EVENT_REMINDER: {
                "title": data.get("title", "Reminder of an event"),
                "message": data.get("message", "An event you registered for is about to start."),
                "link": data.get("link"),
            },
            NotificationType.EVENT_UPDATE: {
                "title": data.get("title") or "Event Update",
                "message": data.get("message") or f"An update was posted for {data.get('event_title')}.",
                "link": data.get("link", f"/events/{data.get('event_id')}"),
            },

            # Organizations
            NotificationType.ORG_REQUEST_UPDATE: {
                "title": "Organization Request Update",
                "message": f"Your request to join {data.get('org_name')} has been {data.get('status', 'updated')}.",
                "link": None,  # the website has no page for an organisation
            },

            # Resources
            NotificationType.RESOURCE_UPDATE: {
                "title": data.get("title") or "New Resource Available",
                "message": data.get("message") or f"A new resource was added: {data.get('resource_title')}",
                "link": data.get("link", f"/resources/{data.get('resource_id')}"),
            },

            # Surveys
            NotificationType.SURVEY_AVAILABLE: {
                "title": "New Research Survey 📝",
                "message": f"A new survey is available for completion: {data.get('survey_title')}",
                "link": f"/surveys/{data.get('survey_id')}",
            },

            # System
            NotificationType.SYSTEM_ANNOUNCEMENT: {
                "title": data.get("title", "System Announcement"),
                "message": data.get("message", "A new system update is available."),
                "link": data.get("link"),
            },

            # Moderation (the moderation service writes the wording for each decision)
            NotificationType.MODERATION_ACTION: {
                "title": data.get("title", "Moderation update"),
                "message": data.get("message", "A moderator reviewed your content."),
                "link": data.get("link"),
            },

            # Licence reviews (the verification service writes the wording)
            NotificationType.VERIFICATION_UPDATE: {
                "title": data.get("title", "Licence verification update"),
                "message": data.get("message", "There is an update on your licence verification."),
                "link": data.get("link"),
            },

            # Requests (the Request service writes the wording)
            NotificationType.REQUEST_UPDATE: {
                "title": data.get("title", "Request update"),
                "message": data.get("message", "There is an update on a Request."),
                "link": data.get("link"),
            },

            # Connections (the connection service writes the wording)
            NotificationType.CONNECTION_UPDATE: {
                "title": data.get("title", "Connection update"),
                "message": data.get("message", "There is an update on one of your connections."),
                "link": data.get("link"),
            },
        }

        # Fallback to old keys for backward compatibility or Phase 2 types if needed
        # but here we strictly follow the enum m.get(notif_type)
        return m.get(notif_type)


    # ── CRUD (called by routes) ─────────────────────────────────────────

    async def get_user_notifications(
        self,
        user_id: str,
        *,
        read_status: Optional[bool] = None,
        notif_type: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        page: int = 1,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """Get paginated notifications for a user."""
        result = await self.model.get_user_notifications(
            user_id,
            read_status=read_status,
            notif_type=notif_type,
            date_from=date_from,
            date_to=date_to,
            page=page,
            limit=limit,
        )

        # Log action (non-blocking analytics)
        try:
            await self.system_model.log_activity(
                user_id=user_id,
                action="list_notifications",
                entity_type="notification",
                metadata={"filters": {"read_status": read_status, "type": notif_type}},
            )
        except Exception:
            pass

        return result

    async def mark_read(self, notification_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """Mark a single notification as read."""
        return await self.model.mark_read(notification_id, user_id)

    async def mark_all_read(self, user_id: str) -> int:
        """Mark all notifications as read for a user."""
        return await self.model.mark_all_read(user_id)

    async def delete_notification(self, notification_id: str, user_id: str) -> bool:
        """Delete a notification (with ownership check)."""
        return await self.model.delete(notification_id, user_id)
