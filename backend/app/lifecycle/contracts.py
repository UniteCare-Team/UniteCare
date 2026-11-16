"""Integration contracts and repository protocols for the lifecycle module."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from app.lifecycle.domain.activity import ActivityEvent
from app.lifecycle.domain.closure import ClosureAssessment
from app.lifecycle.domain.reactivation import ReactivationRequest
from app.lifecycle.domain.standby import StandbyRecord
from app.lifecycle.events import LifecycleEvent


@dataclass(frozen=True, slots=True)
class EntityLifecycleRecord:
    """Stateful record tracking an organization or branch's current lifecycle state."""

    entity_id: UUID
    is_branch: bool
    organization_id: UUID
    current_state: str  # OrganizationLifecycleState or BranchLifecycleState value
    last_meaningful_activity_at: datetime
    updated_at: datetime
    created_at: datetime


@runtime_checkable
class LifecycleRepository(Protocol):
    """Repository interface for lifecycle persistence and historical auditing."""

    def get_lifecycle_record(self, entity_id: UUID) -> EntityLifecycleRecord | None:
        """Fetch current lifecycle standing for an entity."""
        ...

    def save_lifecycle_record(self, record: EntityLifecycleRecord) -> None:
        """Upsert current lifecycle standing."""
        ...

    def list_all_lifecycle_records(self) -> list[EntityLifecycleRecord]:
        """List all tracked entities for periodic evaluation."""
        ...

    def get_active_standby(self, entity_id: UUID) -> StandbyRecord | None:
        """Retrieve current active standby record if present."""
        ...

    def save_standby(self, standby: StandbyRecord) -> None:
        """Save or update standby record."""
        ...

    def get_standby_history(self, entity_id: UUID) -> list[StandbyRecord]:
        """Retrieve all standby records for an entity in chronological order."""
        ...

    def record_activity_event(self, event: ActivityEvent) -> None:
        """Persist an activity event log."""
        ...

    def is_event_processed(self, event_id: str) -> bool:
        """Check if an activity event has already been recorded."""
        ...

    def get_activity_history(
        self, entity_id: UUID, limit: int = 50
    ) -> list[ActivityEvent]:
        """Fetch recent activity events for an entity."""
        ...

    def save_reactivation_request(self, request: ReactivationRequest) -> None:
        """Save or update reactivation request."""
        ...

    def get_reactivation_request(self, request_id: UUID) -> ReactivationRequest | None:
        """Retrieve a reactivation request by its ID."""
        ...

    def get_latest_reactivation_request(
        self, entity_id: UUID
    ) -> ReactivationRequest | None:
        """Retrieve the most recent reactivation request for an entity."""
        ...

    def list_pending_reactivations(self) -> list[ReactivationRequest]:
        """List all reactivation requests pending review."""
        ...

    def save_closure_assessment(self, assessment: ClosureAssessment) -> None:
        """Persist closure assessment."""
        ...

    def get_latest_closure_assessment(
        self, entity_id: UUID
    ) -> ClosureAssessment | None:
        """Fetch most recent closure assessment."""
        ...

    def record_lifecycle_event(self, event: LifecycleEvent) -> None:
        """Append to immutable lifecycle audit history."""
        ...

    def get_lifecycle_events(self, entity_id: UUID) -> list[LifecycleEvent]:
        """Fetch lifecycle event audit history for an entity."""
        ...

    def record_reminder_sent(
        self, entity_id: UUID, cycle_anchor: datetime, milestone: str
    ) -> bool:
        """Record that a reminder was sent for a cycle. Returns True if newly claimed."""
        ...

    def get_sent_reminders(self, entity_id: UUID, cycle_anchor: datetime) -> set[str]:
        """Get all reminder milestones sent for the current inactivity cycle."""
        ...


@runtime_checkable
class LifecycleEventPublisher(Protocol):
    """Protocol for broadcasting lifecycle domain events."""

    def publish_lifecycle_event(self, event: LifecycleEvent) -> None:
        """Publish lifecycle event to message bus, audit log, or outbox."""
        ...


@runtime_checkable
class OrganizationCoreAdapter(Protocol):
    """Contract for verifying organizational existence and branch structure (WP6-A)."""

    def organization_exists(self, org_id: UUID) -> bool:
        """Return True if canonical organization exists."""
        ...

    def branch_exists(self, org_id: UUID, branch_id: UUID) -> bool:
        """Return True if branch exists and belongs to organization."""
        ...

    def list_branch_ids(self, org_id: UUID) -> list[UUID]:
        """List all branch IDs belonging to organization."""
        ...


@runtime_checkable
class ReverificationAdapter(Protocol):
    """Contract for triggering WP6-B reverification workflow."""

    def trigger_reverification(
        self,
        request_id: UUID,
        entity_id: UUID,
        document_ids: list[str],
    ) -> dict[str, Any]:
        """Trigger reverification workflow with WP6-B."""
        ...
