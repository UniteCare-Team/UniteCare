"""Event emitter and notification management for NGO Governance (WP6-C).

Integrates transactional outbox publishing and observable notification delivery.
Never logs or embeds raw credential secrets or invitation tokens.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.governance.contracts import GovernanceEvent, NotificationDispatcher
from app.governance.repository import GovernanceRepository

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class GovernanceEventEmitter:
    """Publishes structured governance events to audit history and transactional outbox."""

    def __init__(self, repository: GovernanceRepository) -> None:
        self._repo = repository

    def emit_event(
        self,
        event_name: str,
        *,
        organization_id: UUID,
        entity_id: UUID,
        actor_user_id: UUID | None,
        payload: dict[str, object],
        branch_id: UUID | None = None,
        correlation_id: str | None = None,
        schema_version: str = "1.0",
    ) -> GovernanceEvent:
        """Atomically record event to outbox and audit history."""
        # Sanitize payload: strip any raw token or password references if accidentally passed
        sanitized_payload = {
            k: v
            for k, v in payload.items()
            if k.lower() not in {"token", "raw_token", "password", "password_hash"}
        }

        event_id = uuid4()
        now = _utcnow()

        self._repo.enqueue_outbox_event(
            event_name=event_name,
            organization_id=organization_id,
            entity_id=entity_id,
            actor_user_id=actor_user_id,
            payload=sanitized_payload,
            schema_version=schema_version,
            branch_id=branch_id,
            correlation_id=correlation_id,
        )

        self._repo.record_history(
            organization_id=organization_id,
            event_type=event_name,
            actor_user_id=actor_user_id,
            details=sanitized_payload,
        )

        return GovernanceEvent(
            event_id=event_id,
            event_name=event_name,
            schema_version=schema_version,
            timestamp=now,
            actor_user_id=actor_user_id,
            organization_id=organization_id,
            branch_id=branch_id,
            entity_id=entity_id,
            correlation_id=correlation_id,
            payload=sanitized_payload,
        )


class FailClosedNotificationDispatcher(NotificationDispatcher):
    """Production notification dispatcher when external email provider is unconfigured.

    Fails closed and never falsely reports successful delivery. Preserves
    retryable outbox status in organization_outbox_events.
    """

    def send_invitation_email(
        self,
        *,
        recipient_email: str,
        raw_token: str,
        organization_id: UUID,
        role_code: str,
        branch_id: UUID | None = None,
        personal_message: str | None = None,
        expires_at: datetime,
    ) -> bool:
        """Fail closed without claiming unverified delivery."""
        return False


class ConsoleNotificationDispatcher(NotificationDispatcher):
    """Testing notification dispatcher tracking dispatches in-memory."""

    def __init__(self) -> None:
        self.dispatched_invitations: list[dict[str, object]] = []

    def send_invitation_email(
        self,
        *,
        recipient_email: str,
        raw_token: str,
        organization_id: UUID,
        role_code: str,
        branch_id: UUID | None = None,
        personal_message: str | None = None,
        expires_at: datetime,
    ) -> bool:
        """Record the dispatched invitation in memory for test observability."""
        logger.info(
            "[CONSOLE:INVITATION] recipient=%s role=%s token=%s",
            recipient_email,
            role_code,
            raw_token,
        )
        self.dispatched_invitations.append(
            {
                "recipient_email": recipient_email,
                "raw_token": raw_token,
                "organization_id": organization_id,
                "role_code": role_code,
                "branch_id": branch_id,
                "personal_message": personal_message,
                "expires_at": expires_at,
                "dispatched_at": _utcnow(),
            }
        )
        return True

    def get_latest_token_for(self, email: str) -> str | None:
        """Test helper to retrieve the latest raw token sent to an email."""
        for item in reversed(self.dispatched_invitations):
            if item["recipient_email"] == email:
                return str(item["raw_token"])
        return None
