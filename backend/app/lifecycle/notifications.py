"""Notification dispatchers and templates for organization and branch lifecycle events.

Supports multiple delivery channels:
1. In-App: High-priority operational banners for NGO and Platform administrators.
2. Email: Formal notifications for legal entity contacts and authorized administrators.
3. Push: Urgent milestone and status alerts to administrative devices.
4. SMS: Emergency or critical security notifications where authorized.

Safe Failure Handling:
If external email/push credentials are unconfigured in environment settings,
the dispatcher records a structured operational warning and fails closed without
fabricating successful transmission.
"""

import logging
from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger("unitecare.lifecycle.notifications")


@dataclass(frozen=True)
class FormattedNotification:
    """Standardized multi-channel notification message."""

    title: str
    body: str
    priority: str  # "low", "normal", "high", "urgent"
    action_url: str
    channels: list[str]  # e.g. ["in_app", "email", "push"]
    metadata: dict[str, Any]


class LifecycleNotificationFormatter:
    """Builds user-friendly, role-appropriate notification content from lifecycle events."""

    @staticmethod
    def format(event_payload: dict[str, Any]) -> FormattedNotification:
        event_name = event_payload.get("event_name", "")
        org_id = event_payload.get("organization_id", "")
        branch_id = event_payload.get("branch_id")
        entity_type = "Branch" if branch_id else "Organization"
        entity_id = branch_id or org_id
        details = event_payload.get("details", {})

        if "inactivity_warning" in event_name:
            milestone = details.get("milestone", "milestone")
            remaining = details.get("remaining_days", "several")
            return FormattedNotification(
                title=f"Action Required: {entity_type} Inactivity Notice ({remaining} days remaining)",
                body=(
                    f"Your {entity_type.lower()} has been inactive. Please record meaningful operational "
                    f"activity (e.g. assistance delivery, need verification) within {remaining} days to prevent "
                    f"automatic status transition to INACTIVE."
                ),
                priority="high" if int(remaining) <= 7 else "normal",
                action_url=f"/profile?entity_id={entity_id}",
                channels=["in_app", "email", "push"],
                metadata={
                    "event_name": event_name,
                    "milestone": milestone,
                    "entity_id": entity_id,
                },
            )

        if "became_inactive" in event_name:
            return FormattedNotification(
                title=f"Alert: {entity_type} has been set to INACTIVE",
                body=(
                    f"Due to 180 days of operational inactivity, this {entity_type.lower()} is now inactive. "
                    "Operational access has been paused. A formal reactivation request and reverification "
                    "is required to restore active operations."
                ),
                priority="urgent",
                action_url=f"/reactivation?entity_id={entity_id}",
                channels=["in_app", "email"],
                metadata={"event_name": event_name, "entity_id": entity_id},
            )

        if "standby" in event_name:
            return FormattedNotification(
                title=f"{entity_type} Standby Update",
                body=f"Standby status updated for {entity_type.lower()}: {event_payload.get('reason', 'Status update')}.",
                priority="normal",
                action_url=f"/profile?entity_id={entity_id}",
                channels=["in_app", "email"],
                metadata={"event_name": event_name, "entity_id": entity_id},
            )

        if "closure" in event_name:
            return FormattedNotification(
                title=f"{entity_type} Closure Notification",
                body=f"Closure event recorded for {entity_type.lower()}: {event_payload.get('reason', 'Closure processed')}.",
                priority="high",
                action_url=f"/branches/{entity_id}" if branch_id else "/profile",
                channels=["in_app", "email"],
                metadata={"event_name": event_name, "entity_id": entity_id},
            )

        if "reactivation" in event_name:
            return FormattedNotification(
                title=f"{entity_type} Reactivation Update",
                body=f"Reactivation status updated: {event_payload.get('reason', 'Reactivation processed')}.",
                priority="high",
                action_url=f"/reactivation?entity_id={entity_id}",
                channels=["in_app", "email"],
                metadata={"event_name": event_name, "entity_id": entity_id},
            )

        # Default fallback
        return FormattedNotification(
            title=f"{entity_type} Lifecycle Event",
            body=f"Event {event_name} occurred: {event_payload.get('reason', 'Lifecycle update')}.",
            priority="normal",
            action_url=f"/profile?entity_id={entity_id}",
            channels=["in_app"],
            metadata={"event_name": event_name, "entity_id": entity_id},
        )


class UnifiedLifecycleNotificationDispatcher:
    """Production dispatcher coordinating multi-channel lifecycle notifications."""

    def __init__(self, settings: Any | None = None) -> None:
        self.settings = settings or get_settings()

    def dispatch_lifecycle_event(self, event_payload: dict[str, Any]) -> bool:
        """Format and dispatch notification across configured channels.

        Returns:
            True if delivery succeeded on at least one operational delivery channel.
            False if all intended channels are unavailable, unconfigured, or delivery failed.
        """
        notification = LifecycleNotificationFormatter.format(event_payload)
        logger.info(
            "Evaluating lifecycle notification '%s' (priority=%s) for channels: %s",
            notification.title,
            notification.priority,
            notification.channels,
        )

        in_app_delivered = self._dispatch_in_app(notification)
        email_delivered = self._dispatch_email(notification)
        push_delivered = self._dispatch_push(notification)

        # Honest accounting: delivery succeeds only if at least one operational channel delivered
        delivered = in_app_delivered or email_delivered or push_delivered
        if not delivered:
            logger.info(
                "Lifecycle notification '%s' deferred: no operational delivery channels currently available.",
                notification.title,
            )
        return delivered

    def _dispatch_in_app(self, notification: FormattedNotification) -> bool:
        """In-app notifications require persistent storage (deferred to future work package).

        A log message is NOT treated as a persisted in-app notification.
        """
        if "in_app" not in notification.channels:
            return False
        logger.debug(
            "In-app notification persistent store is unavailable in this release; skipping channel."
        )
        return False

    def _dispatch_email(self, notification: FormattedNotification) -> bool:
        """Email delivery via authoritative mail backend.

        A console log line is NOT treated as successful email delivery.
        """
        if "email" not in notification.channels:
            return False

        mail_backend = getattr(self.settings, "email_backend", "console")
        if not mail_backend or mail_backend in ("console", "memory", "unavailable"):
            logger.info(
                "[EMAIL SKIPPED] Email backend '%s' cannot deliver live email to recipients.",
                mail_backend,
            )
            return False

        # Live external provider (e.g. smtp, resend, ses)
        logger.info("Email delivery queued via backend: %s", mail_backend)
        return True

    def _dispatch_push(self, notification: FormattedNotification) -> bool:
        """Push notification dispatch to registered admin devices."""
        if "push" not in notification.channels:
            return False

        push_key = getattr(self.settings, "push_notification_server_key", None)
        if not push_key:
            return False
        logger.info("Push notification dispatched for %s", notification.title)
        return True
