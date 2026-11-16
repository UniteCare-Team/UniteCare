"""SQLAlchemy models for durable organization and branch lifecycle data.

All target references use the canonical WP6-A organization and branch tables.
Actor references use the canonical WP5 users table.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.lifecycle.enums import (
    ActivityType,
    BranchLifecycleState,
    ClosureCheckType,
    ClosureReadinessStatus,
    OrganizationLifecycleState,
    ReactivationStatus,
    ReminderMilestone,
    StandbyStatus,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _values(enum_type: type) -> str:
    return ", ".join(f"'{item.value}'" for item in enum_type)


_ALL_STATES = ", ".join(
    f"'{value}'"
    for value in sorted(
        {
            *(item.value for item in OrganizationLifecycleState),
            *(item.value for item in BranchLifecycleState),
        }
    )
)
_ACTIVITY_TYPES = _values(ActivityType)
_STANDBY_STATUSES = _values(StandbyStatus)
_REACTIVATION_STATUSES = _values(ReactivationStatus)
_REMINDER_MILESTONES = _values(ReminderMilestone)
_CLOSURE_CHECK_TYPES = _values(ClosureCheckType)
_CLOSURE_STATUSES = _values(ClosureReadinessStatus)


class LifecycleTargetMixin:
    """Canonical organization and optional branch reference."""

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_branches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    @property
    def entity_id(self) -> UUID:
        return self.branch_id if self.branch_id is not None else self.organization_id

    @property
    def is_branch(self) -> bool:
        return self.branch_id is not None


class LifecycleEntityState(LifecycleTargetMixin, Base):
    """Current lifecycle state and independent inactivity clock."""

    __tablename__ = "lifecycle_entity_states"

    __table_args__ = (
        CheckConstraint(
            f"current_state IN ({_ALL_STATES})",
            name="current_state_valid",
        ),
        Index(
            "uq_lifecycle_entity_states_organization",
            "organization_id",
            unique=True,
            postgresql_where=text("branch_id IS NULL"),
            sqlite_where=text("branch_id IS NULL"),
        ),
        Index(
            "uq_lifecycle_entity_states_branch",
            "branch_id",
            unique=True,
            postgresql_where=text("branch_id IS NOT NULL"),
            sqlite_where=text("branch_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    current_state: Mapped[str] = mapped_column(String(32), nullable=False)
    last_meaningful_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifecycleActivityEvent(LifecycleTargetMixin, Base):
    """Immutable qualifying or non-qualifying activity event."""

    __tablename__ = "lifecycle_activity_events"

    __table_args__ = (
        CheckConstraint(
            f"activity_type IN ({_ACTIVITY_TYPES})",
            name="activity_type_valid",
        ),
        Index(
            "ix_lifecycle_activity_org_occurred",
            "organization_id",
            "occurred_at",
        ),
        Index(
            "ix_lifecycle_activity_branch_occurred",
            "branch_id",
            "occurred_at",
        ),
    )

    # The external event ID is the idempotency key.
    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    activity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    source: Mapped[str] = mapped_column(
        String(100), nullable=False, default="system", server_default=text("'system'")
    )
    is_qualifying: Mapped[bool] = mapped_column(Boolean, nullable=False)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifecycleStandbyRecord(LifecycleTargetMixin, Base):
    """Standby period, resumption and extension review history."""

    __tablename__ = "lifecycle_standby_records"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_STANDBY_STATUSES})",
            name="status_valid",
        ),
        CheckConstraint(
            "approved_duration_days > 0",
            name="approved_duration_positive",
        ),
        Index(
            "uq_lifecycle_standby_active_organization",
            "organization_id",
            unique=True,
            postgresql_where=text(
                "branch_id IS NULL AND status IN ('active', 'extended')"
            ),
            sqlite_where=text("branch_id IS NULL AND status IN ('active', 'extended')"),
        ),
        Index(
            "uq_lifecycle_standby_active_branch",
            "branch_id",
            unique=True,
            postgresql_where=text(
                "branch_id IS NOT NULL AND status IN ('active', 'extended')"
            ),
            sqlite_where=text(
                "branch_id IS NOT NULL AND status IN ('active', 'extended')"
            ),
        ),
    )

    standby_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    requested_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    approved_duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    resumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resumed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    extension_requested_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extension_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    extension_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    extension_approved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    extension_reviewed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    extension_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    extension_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class LifecycleReactivationRequest(LifecycleTargetMixin, Base):
    """Reactivation submission, reverification and administrative decision."""

    __tablename__ = "lifecycle_reactivation_requests"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_REACTIVATION_STATUSES})",
            name="status_valid",
        ),
        Index(
            "ix_lifecycle_reactivation_status_requested",
            "status",
            "requested_at",
        ),
        Index(
            "ix_lifecycle_reactivation_org_requested",
            "organization_id",
            "requested_at",
        ),
        Index(
            "ix_lifecycle_reactivation_branch_requested",
            "branch_id",
            "requested_at",
        ),
    )

    request_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    requested_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    updated_information: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    document_reference_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    reverification_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    reverification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reverified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class LifecycleClosureAssessment(LifecycleTargetMixin, Base):
    """Immutable snapshot of closure obligation checks."""

    __tablename__ = "lifecycle_closure_assessments"

    __table_args__ = (
        CheckConstraint(
            "active_branches_count >= 0",
            name="active_branches_non_negative",
        ),
        Index(
            "ix_lifecycle_closure_org_evaluated",
            "organization_id",
            "evaluated_at",
        ),
        Index(
            "ix_lifecycle_closure_branch_evaluated",
            "branch_id",
            "evaluated_at",
        ),
    )

    assessment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    results: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    active_branches_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifecycleReminderLog(Base):
    """Idempotency log for inactivity reminders sent per lifecycle clock."""

    __tablename__ = "lifecycle_reminder_logs"

    __table_args__ = (
        CheckConstraint(
            f"milestone IN ({_REMINDER_MILESTONES})",
            name="milestone_valid",
        ),
        UniqueConstraint(
            "lifecycle_state_id",
            "cycle_anchor",
            "milestone",
            name="uq_lifecycle_reminder_cycle_milestone",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    lifecycle_state_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lifecycle_entity_states.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cycle_anchor: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    milestone: Mapped[str] = mapped_column(String(16), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    delivery_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)


class LifecycleAuditEvent(LifecycleTargetMixin, Base):
    """Append-only lifecycle audit history."""

    __tablename__ = "lifecycle_audit_events"

    __table_args__ = (
        Index(
            "ix_lifecycle_audit_org_timestamp",
            "organization_id",
            "timestamp",
        ),
        Index(
            "ix_lifecycle_audit_branch_timestamp",
            "branch_id",
            "timestamp",
        ),
        Index("ix_lifecycle_audit_event_name", "event_name"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    event_name: Mapped[str] = mapped_column(String(160), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    previous_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_state: Mapped[str] = mapped_column(String(32), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="lifecycle_engine",
        server_default=text("'lifecycle_engine'"),
    )
    payload_version: Mapped[str] = mapped_column(
        String(16), nullable=False, default="1.0", server_default=text("'1.0'")
    )
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LifecycleOutboxMessage(LifecycleTargetMixin, Base):
    """Durable transactional outbox message for lifecycle domain events."""

    __tablename__ = "lifecycle_outbox_messages"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'published', 'failed')",
            name="outbox_status_valid",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="outbox_attempts_non_negative",
        ),
        Index(
            "ix_lifecycle_outbox_status_retry",
            "status",
            "next_retry_at",
            "created_at",
        ),
        Index(
            "ix_lifecycle_outbox_org_status",
            "organization_id",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    event_id: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    event_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    payload_version: Mapped[str] = mapped_column(
        String(16), nullable=False, default="1.0", server_default=text("'1.0'")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default=text("'pending'")
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default=text("5")
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
