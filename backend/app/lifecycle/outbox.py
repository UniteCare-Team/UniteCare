"""Durable transactional outbox implementation for lifecycle domain events.

Guarantees:
1. Atomicity: Outbox messages are enqueued in the same database transaction as
   the lifecycle state change and audit event.
2. Idempotency: Unique event IDs prevent duplicate outbox entries.
3. Reliability: Messages track pending, published, and retryable states with exponential backoff.
4. Concurrency: Worker claiming uses PostgreSQL SKIP LOCKED where available.
5. Separation: Message delivery lifecycle is cleanly decoupled from immutable audit history.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.lifecycle.events import LifecycleEvent
from app.lifecycle.models import LifecycleOutboxMessage

logger = logging.getLogger("unitecare.lifecycle.outbox")


def _utcnow() -> datetime:
    return datetime.now(UTC)


@runtime_checkable
class LifecycleNotificationDispatcher(Protocol):
    """Protocol for delivering lifecycle events to target communication channels."""

    def dispatch_lifecycle_event(self, event_payload: dict[str, Any]) -> bool:
        """Deliver event payload to in-app, push, email, or webhook.

        Returns True on successful delivery or acceptable queueing.
        """
        ...


class LifecycleOutboxService:
    """Service managing durable outbox queuing and publishing."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def enqueue(self, event: LifecycleEvent) -> LifecycleOutboxMessage:
        """Enqueue a lifecycle domain event into the transactional outbox.

        Must be called within the caller's active database transaction.
        """
        # Formulate stable event ID from event attributes or generate uuid4
        event_id = (
            getattr(event, "event_id", None)
            or f"{event.event_name}:{event.organization_id}:{event.timestamp.isoformat()}:{uuid4().hex[:8]}"
        )

        payload = {
            "event_name": event.event_name,
            "organization_id": str(event.organization_id),
            "branch_id": str(event.branch_id) if event.branch_id is not None else None,
            "actor_id": str(event.actor_id) if event.actor_id is not None else None,
            "previous_state": event.previous_state,
            "new_state": event.new_state,
            "timestamp": event.timestamp.isoformat(),
            "reason": event.reason,
            "approval_reference": event.approval_reference,
            "source": event.source,
            "payload_version": event.payload_version,
            "details": event.details,
        }

        outbox_msg = LifecycleOutboxMessage(
            id=uuid4(),
            event_id=event_id,
            event_name=event.event_name,
            organization_id=event.organization_id,
            branch_id=event.branch_id,
            payload_version=event.payload_version,
            payload=payload,
            status="pending",
            attempts=0,
            max_attempts=5,
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )

        try:
            with self.session.begin_nested():
                self.session.add(outbox_msg)
                self.session.flush()
        except IntegrityError:
            # Duplicate event_id already enqueued
            logger.warning("Outbox message already enqueued for event_id: %s", event_id)

        return outbox_msg

    def fetch_pending(self, limit: int = 50) -> list[LifecycleOutboxMessage]:
        """Fetch pending or retryable outbox messages for processing."""
        now = _utcnow()
        stmt = (
            select(LifecycleOutboxMessage)
            .where(
                (LifecycleOutboxMessage.status == "pending")
                | (
                    (LifecycleOutboxMessage.status == "failed")
                    & (
                        LifecycleOutboxMessage.attempts
                        < LifecycleOutboxMessage.max_attempts
                    )
                    & (LifecycleOutboxMessage.next_retry_at <= now)
                )
            )
            .order_by(LifecycleOutboxMessage.created_at.asc())
            .limit(limit)
        )

        # Attempt PostgreSQL SKIP LOCKED if supported by dialect
        bind = self.session.get_bind()
        if bind and bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        return list(self.session.execute(stmt).scalars().all())

    def mark_published(self, message: LifecycleOutboxMessage) -> None:
        """Mark an outbox message as successfully delivered."""
        now = _utcnow()
        message.status = "published"
        message.published_at = now
        message.updated_at = now
        self.session.flush()

    def mark_delivery_failed(
        self,
        message: LifecycleOutboxMessage,
        error_message: str,
        permanent: bool = False,
    ) -> None:
        """Record a failed delivery attempt with exponential backoff or immediate permanent failure."""
        now = _utcnow()
        message.attempts = message.max_attempts if permanent else message.attempts + 1
        message.last_error = error_message[:2000]
        message.updated_at = now

        if message.attempts >= message.max_attempts:
            message.status = "failed"
            message.next_retry_at = None
            logger.warning(
                "Outbox message %s marked failed (attempts=%d/%d): %s",
                message.id,
                message.attempts,
                message.max_attempts,
                error_message,
            )
        else:
            # Exponential backoff: 30s * (2 ** attempts) -> 60s, 120s, 240s, 480s
            backoff_seconds = 30 * (2 ** (message.attempts - 1))
            message.next_retry_at = now + timedelta(seconds=backoff_seconds)
            message.status = "failed"  # status stays failed until next retry
            logger.warning(
                "Outbox message %s failed attempt %d, next retry at %s: %s",
                message.id,
                message.attempts,
                message.next_retry_at.isoformat(),
                error_message,
            )

        self.session.flush()

    def process_outbox(
        self,
        dispatcher: LifecycleNotificationDispatcher | None = None,
        limit: int = 50,
    ) -> int:
        """Process a batch of pending outbox messages."""
        messages = self.fetch_pending(limit=limit)
        published_count = 0

        for msg in messages:
            try:
                if dispatcher is not None:
                    delivered = dispatcher.dispatch_lifecycle_event(msg.payload)
                    if not delivered:
                        self.mark_delivery_failed(
                            msg,
                            "Notification channels unavailable or unconfigured (email_backend='console', in-app persistence deferred)",
                            permanent=True,
                        )
                        continue
                else:
                    # When no external dispatcher is passed (e.g. test isolation), record local publication
                    logger.info(
                        "Outbox local publication for %s (entity %s)",
                        msg.event_name,
                        msg.organization_id,
                    )

                self.mark_published(msg)
                published_count += 1
            except Exception as exc:  # noqa: BLE001
                self.mark_delivery_failed(msg, str(exc))

        return published_count
