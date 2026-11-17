"""SQLAlchemy-backed lifecycle repository implementing the LifecycleRepository protocol.

Manages durable persistence for:
- Lifecycle states and inactivity clocks
- Immutable qualifying and non-qualifying activity events
- Standby history and extension requests
- Reactivation workflows and reviews
- Closure readiness snapshots
- Inactivity reminder idempotency logs
- Append-only lifecycle audit events

All operations participate in the caller-owned SQLAlchemy transaction.
The repository flushes state to the active session when necessary for immediate
visibility, but never independently calls commit(), rollback(), or close().
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.lifecycle.contracts import (
    EntityLifecycleRecord,
    LifecycleRepository,
)
from app.lifecycle.domain.activity import ActivityEvent
from app.lifecycle.domain.closure import ClosureAssessment, ClosureCheckResult
from app.lifecycle.domain.reactivation import ReactivationRequest
from app.lifecycle.domain.standby import StandbyRecord
from app.lifecycle.enums import (
    ActivityType,
    ClosureCheckType,
    ClosureReadinessStatus,
    ReactivationStatus,
    StandbyStatus,
)
from app.lifecycle.events import LifecycleEvent
from app.lifecycle.exceptions import DuplicateActivityEventError
from app.lifecycle.models import (
    LifecycleActivityEvent,
    LifecycleAuditEvent,
    LifecycleClosureAssessment,
    LifecycleEntityState,
    LifecycleReactivationRequest,
    LifecycleReminderLog,
    LifecycleStandbyRecord,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize datetime to timezone-aware UTC datetime across all database dialects."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class SqlAlchemyLifecycleRepository(LifecycleRepository):
    """Production-grade PostgreSQL / SQLAlchemy lifecycle repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Target Resolution Helpers
    # ------------------------------------------------------------------

    def _resolve_org_and_branch(
        self, entity_id: UUID, is_branch: bool
    ) -> tuple[UUID, UUID | None]:
        """Resolve organization_id and optional branch_id for an entity."""
        if not is_branch:
            return entity_id, None

        # Look up parent organization_id from lifecycle_entity_states first
        stmt = select(LifecycleEntityState.organization_id).where(
            LifecycleEntityState.branch_id == entity_id
        )
        org_id = self.session.execute(stmt).scalar_one_or_none()
        if org_id is not None:
            return org_id, entity_id

        # Fall back to organization_branches table if present
        from app.organizations.models import OrganizationBranch

        stmt_branch = select(OrganizationBranch.organization_id).where(
            OrganizationBranch.id == entity_id
        )
        org_id = self.session.execute(stmt_branch).scalar_one_or_none()
        if org_id is not None:
            return org_id, entity_id

        # If unknown, entity_id is used as organization_id fallback
        return entity_id, entity_id

    def _get_entity_state_row(self, entity_id: UUID) -> LifecycleEntityState | None:
        stmt = select(LifecycleEntityState).where(
            (LifecycleEntityState.branch_id == entity_id)
            | (
                (LifecycleEntityState.organization_id == entity_id)
                & (LifecycleEntityState.branch_id.is_(None))
            )
        )
        return self.session.execute(stmt).scalar_one_or_none()

    # ------------------------------------------------------------------
    # 1. Lifecycle State Records
    # ------------------------------------------------------------------

    def get_lifecycle_record(self, entity_id: UUID) -> EntityLifecycleRecord | None:
        row = self._get_entity_state_row(entity_id)
        if row is None:
            return None
        return EntityLifecycleRecord(
            entity_id=row.entity_id,
            is_branch=row.is_branch,
            organization_id=row.organization_id,
            current_state=row.current_state,
            last_meaningful_activity_at=_ensure_utc(row.last_meaningful_activity_at),
            updated_at=_ensure_utc(row.updated_at),
            created_at=_ensure_utc(row.created_at),
        )

    def save_lifecycle_record(self, record: EntityLifecycleRecord) -> None:
        row = self._get_entity_state_row(record.entity_id)
        now = _utcnow()
        if row is not None:
            row.current_state = record.current_state
            row.last_meaningful_activity_at = record.last_meaningful_activity_at
            row.updated_at = record.updated_at or now
        else:
            row = LifecycleEntityState(
                id=uuid4(),
                organization_id=record.organization_id,
                branch_id=record.entity_id if record.is_branch else None,
                current_state=record.current_state,
                last_meaningful_activity_at=record.last_meaningful_activity_at,
                updated_at=record.updated_at or now,
                created_at=record.created_at or now,
            )
            self.session.add(row)
        self.session.flush()

    def list_all_lifecycle_records(self) -> list[EntityLifecycleRecord]:
        stmt = select(LifecycleEntityState).order_by(
            LifecycleEntityState.created_at.asc()
        )
        rows = self.session.execute(stmt).scalars().all()
        return [
            EntityLifecycleRecord(
                entity_id=row.entity_id,
                is_branch=row.is_branch,
                organization_id=row.organization_id,
                current_state=row.current_state,
                last_meaningful_activity_at=_ensure_utc(
                    row.last_meaningful_activity_at
                ),
                updated_at=_ensure_utc(row.updated_at),
                created_at=_ensure_utc(row.created_at),
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # 2. Standby Management
    # ------------------------------------------------------------------

    def get_active_standby(self, entity_id: UUID) -> StandbyRecord | None:
        stmt = (
            select(LifecycleStandbyRecord)
            .where(
                (LifecycleStandbyRecord.branch_id == entity_id)
                | (
                    (LifecycleStandbyRecord.organization_id == entity_id)
                    & (LifecycleStandbyRecord.branch_id.is_(None))
                )
            )
            .where(LifecycleStandbyRecord.status.in_(["active", "extended"]))
            .order_by(LifecycleStandbyRecord.started_at.desc())
        )
        row = self.session.execute(stmt).scalars().first()
        if row is None:
            return None
        return self._row_to_standby(row)

    def save_standby(self, standby: StandbyRecord) -> None:
        stmt = select(LifecycleStandbyRecord).where(
            LifecycleStandbyRecord.standby_id == standby.standby_id
        )
        row = self.session.execute(stmt).scalar_one_or_none()
        now = _utcnow()
        if row is not None:
            row.status = standby.status.value
            row.resumed_at = standby.resumed_at
            row.resumed_reason = standby.resumed_reason
            row.extension_requested_days = standby.extension_requested_days
            row.extension_requested_at = standby.extension_requested_at
            row.extension_reason = standby.extension_reason
            row.extension_approved = standby.extension_approved
            row.extension_reviewed_by = standby.extension_reviewed_by
            row.extension_reviewed_at = standby.extension_reviewed_at
            row.extension_review_notes = standby.extension_review_notes
            row.expires_at = standby.expires_at
            row.updated_at = now
        else:
            org_id, branch_id = self._resolve_org_and_branch(
                standby.entity_id, standby.is_branch
            )
            row = LifecycleStandbyRecord(
                standby_id=standby.standby_id,
                organization_id=org_id,
                branch_id=branch_id,
                status=standby.status.value,
                requested_by=standby.requested_by,
                reason=standby.reason,
                started_at=standby.started_at,
                approved_duration_days=standby.approved_duration_days,
                expires_at=standby.expires_at,
                resumed_at=standby.resumed_at,
                resumed_reason=standby.resumed_reason,
                extension_requested_days=standby.extension_requested_days,
                extension_requested_at=standby.extension_requested_at,
                extension_reason=standby.extension_reason,
                extension_approved=standby.extension_approved,
                extension_reviewed_by=standby.extension_reviewed_by,
                extension_reviewed_at=standby.extension_reviewed_at,
                extension_review_notes=standby.extension_review_notes,
                created_at=now,
                updated_at=now,
            )
            self.session.add(row)
        self.session.flush()

    def get_standby_history(self, entity_id: UUID) -> list[StandbyRecord]:
        stmt = (
            select(LifecycleStandbyRecord)
            .where(
                (LifecycleStandbyRecord.branch_id == entity_id)
                | (
                    (LifecycleStandbyRecord.organization_id == entity_id)
                    & (LifecycleStandbyRecord.branch_id.is_(None))
                )
            )
            .order_by(LifecycleStandbyRecord.started_at.asc())
        )
        rows = self.session.execute(stmt).scalars().all()
        return [self._row_to_standby(r) for r in rows]

    def _row_to_standby(self, row: LifecycleStandbyRecord) -> StandbyRecord:
        return StandbyRecord(
            standby_id=row.standby_id,
            entity_id=row.entity_id,
            is_branch=row.is_branch,
            status=StandbyStatus(row.status),
            requested_by=row.requested_by,
            reason=row.reason,
            started_at=_ensure_utc(row.started_at),
            approved_duration_days=row.approved_duration_days,
            expires_at=_ensure_utc(row.expires_at),
            resumed_at=_ensure_utc(row.resumed_at),
            resumed_reason=row.resumed_reason,
            extension_requested_days=row.extension_requested_days,
            extension_requested_at=_ensure_utc(row.extension_requested_at),
            extension_reason=row.extension_reason,
            extension_approved=row.extension_approved,
            extension_reviewed_by=row.extension_reviewed_by,
            extension_reviewed_at=_ensure_utc(row.extension_reviewed_at),
            extension_review_notes=row.extension_review_notes,
        )

    # ------------------------------------------------------------------
    # 3. Activity Events & Deduplication
    # ------------------------------------------------------------------

    def record_activity_event(self, event: ActivityEvent) -> None:
        if self.is_event_processed(event.event_id):
            raise DuplicateActivityEventError(event.event_id)

        try:
            with self.session.begin_nested():
                row = LifecycleActivityEvent(
                    event_id=event.event_id,
                    organization_id=event.organization_id,
                    branch_id=event.branch_id,
                    activity_type=event.activity_type.value,
                    occurred_at=event.occurred_at,
                    actor_id=event.actor_id,
                    source=event.source,
                    is_qualifying=event.is_qualifying,
                    event_metadata=event.metadata,
                )
                self.session.add(row)
                self.session.flush()
        except IntegrityError as exc:
            raise DuplicateActivityEventError(event.event_id) from exc

    def is_event_processed(self, event_id: str) -> bool:
        stmt = select(LifecycleActivityEvent.event_id).where(
            LifecycleActivityEvent.event_id == event_id
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def get_activity_history(
        self, entity_id: UUID, limit: int = 50
    ) -> list[ActivityEvent]:
        stmt = (
            select(LifecycleActivityEvent)
            .where(
                (LifecycleActivityEvent.branch_id == entity_id)
                | (
                    (LifecycleActivityEvent.organization_id == entity_id)
                    & (LifecycleActivityEvent.branch_id.is_(None))
                )
            )
            .order_by(LifecycleActivityEvent.occurred_at.desc())
            .limit(limit)
        )
        rows = self.session.execute(stmt).scalars().all()
        return [
            ActivityEvent(
                event_id=r.event_id,
                organization_id=r.organization_id,
                branch_id=r.branch_id,
                activity_type=ActivityType(r.activity_type),
                occurred_at=_ensure_utc(r.occurred_at),
                actor_id=r.actor_id,
                source=r.source,
                metadata=r.event_metadata or {},
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # 4. Reactivation Requests
    # ------------------------------------------------------------------

    def save_reactivation_request(self, request: ReactivationRequest) -> None:
        stmt = select(LifecycleReactivationRequest).where(
            LifecycleReactivationRequest.request_id == request.request_id
        )
        row = self.session.execute(stmt).scalar_one_or_none()
        now = _utcnow()
        if row is not None:
            row.status = request.status.value
            row.updated_information = request.updated_information
            row.document_reference_ids = request.document_reference_ids
            row.reverification_completed = request.reverification_completed
            row.reverification_notes = request.reverification_notes
            row.reverified_at = request.reverified_at
            row.reviewed_by = request.reviewed_by
            row.reviewed_at = request.reviewed_at
            row.decision_reason = request.decision_reason
            row.updated_at = now
        else:
            org_id, branch_id = self._resolve_org_and_branch(
                request.entity_id, request.is_branch
            )
            row = LifecycleReactivationRequest(
                request_id=request.request_id,
                organization_id=org_id,
                branch_id=branch_id,
                status=request.status.value,
                requested_by=request.requested_by,
                requested_at=request.requested_at,
                updated_information=request.updated_information,
                document_reference_ids=request.document_reference_ids,
                reverification_completed=request.reverification_completed,
                reverification_notes=request.reverification_notes,
                reverified_at=request.reverified_at,
                reviewed_by=request.reviewed_by,
                reviewed_at=request.reviewed_at,
                decision_reason=request.decision_reason,
                created_at=now,
                updated_at=now,
            )
            self.session.add(row)
        self.session.flush()

    def get_reactivation_request(self, request_id: UUID) -> ReactivationRequest | None:
        stmt = select(LifecycleReactivationRequest).where(
            LifecycleReactivationRequest.request_id == request_id
        )
        row = self.session.execute(stmt).scalar_one_or_none()
        if row is None:
            return None
        return self._row_to_reactivation(row)

    def get_latest_reactivation_request(
        self, entity_id: UUID
    ) -> ReactivationRequest | None:
        stmt = (
            select(LifecycleReactivationRequest)
            .where(
                (LifecycleReactivationRequest.branch_id == entity_id)
                | (
                    (LifecycleReactivationRequest.organization_id == entity_id)
                    & (LifecycleReactivationRequest.branch_id.is_(None))
                )
            )
            .order_by(LifecycleReactivationRequest.requested_at.desc())
        )
        row = self.session.execute(stmt).scalars().first()
        if row is None:
            return None
        return self._row_to_reactivation(row)

    def list_pending_reactivations(self) -> list[ReactivationRequest]:
        stmt = (
            select(LifecycleReactivationRequest)
            .where(
                LifecycleReactivationRequest.status == ReactivationStatus.PENDING.value
            )
            .order_by(LifecycleReactivationRequest.requested_at.asc())
        )
        rows = self.session.execute(stmt).scalars().all()
        return [self._row_to_reactivation(r) for r in rows]

    def _row_to_reactivation(
        self, row: LifecycleReactivationRequest
    ) -> ReactivationRequest:
        return ReactivationRequest(
            request_id=row.request_id,
            entity_id=row.entity_id,
            is_branch=row.is_branch,
            status=ReactivationStatus(row.status),
            requested_by=row.requested_by,
            requested_at=_ensure_utc(row.requested_at),
            updated_information=row.updated_information or {},
            document_reference_ids=row.document_reference_ids or [],
            reverification_completed=row.reverification_completed,
            reverification_notes=row.reverification_notes,
            reverified_at=_ensure_utc(row.reverified_at),
            reviewed_by=row.reviewed_by,
            reviewed_at=_ensure_utc(row.reviewed_at),
            decision_reason=row.decision_reason,
        )

    # ------------------------------------------------------------------
    # 5. Closure Assessments
    # ------------------------------------------------------------------

    def save_closure_assessment(self, assessment: ClosureAssessment) -> None:
        org_id, branch_id = self._resolve_org_and_branch(
            assessment.entity_id, assessment.is_branch
        )
        serialized_results: dict[str, Any] = {}
        for check_type, res in assessment.results.items():
            ct_key = (
                check_type.value if hasattr(check_type, "value") else str(check_type)
            )
            serialized_results[ct_key] = {
                "check_type": ct_key,
                "status": (
                    res.status.value
                    if hasattr(res.status, "value")
                    else str(res.status)
                ),
                "outstanding_count": res.outstanding_count,
                "details": res.details,
                "error_message": res.error_message,
            }

        row = LifecycleClosureAssessment(
            assessment_id=uuid4(),
            organization_id=org_id,
            branch_id=branch_id,
            evaluated_at=assessment.evaluated_at,
            results=serialized_results,
            active_branches_count=assessment.active_branches_count,
        )
        self.session.add(row)
        self.session.flush()

    def get_latest_closure_assessment(
        self, entity_id: UUID
    ) -> ClosureAssessment | None:
        stmt = (
            select(LifecycleClosureAssessment)
            .where(
                (LifecycleClosureAssessment.branch_id == entity_id)
                | (
                    (LifecycleClosureAssessment.organization_id == entity_id)
                    & (LifecycleClosureAssessment.branch_id.is_(None))
                )
            )
            .order_by(LifecycleClosureAssessment.evaluated_at.desc())
        )
        row = self.session.execute(stmt).scalars().first()
        if row is None:
            return None

        deserialized_results: dict[ClosureCheckType, ClosureCheckResult] = {}
        for ct_str, res_dict in (row.results or {}).items():
            try:
                check_type = ClosureCheckType(ct_str)
                status = ClosureReadinessStatus(res_dict.get("status", "error"))
                deserialized_results[check_type] = ClosureCheckResult(
                    check_type=check_type,
                    status=status,
                    outstanding_count=res_dict.get("outstanding_count", 0),
                    details=res_dict.get("details", ""),
                    error_message=res_dict.get("error_message"),
                )
            except ValueError, KeyError:
                continue

        return ClosureAssessment(
            entity_id=row.entity_id,
            is_branch=row.is_branch,
            evaluated_at=_ensure_utc(row.evaluated_at),
            results=deserialized_results,
            active_branches_count=row.active_branches_count,
        )

    # ------------------------------------------------------------------
    # 6. Reminder Idempotency Logs
    # ------------------------------------------------------------------

    def record_reminder_sent(
        self, entity_id: UUID, cycle_anchor: datetime, milestone: str
    ) -> bool:
        """Atomically claim and record a reminder milestone.

        Returns True if this caller successfully claimed the reminder,
        or False if the milestone was already recorded for this cycle anchor.
        """
        row_state = self._get_entity_state_row(entity_id)
        if row_state is None:
            # Create entity state record if not already present
            org_id, branch_id = self._resolve_org_and_branch(entity_id, is_branch=False)
            row_state = LifecycleEntityState(
                id=uuid4(),
                organization_id=org_id,
                branch_id=branch_id,
                current_state="active",
                last_meaningful_activity_at=cycle_anchor,
                updated_at=_utcnow(),
                created_at=_utcnow(),
            )
            self.session.add(row_state)
            self.session.flush()

        try:
            with self.session.begin_nested():
                reminder_log = LifecycleReminderLog(
                    id=uuid4(),
                    lifecycle_state_id=row_state.id,
                    cycle_anchor=cycle_anchor,
                    milestone=milestone,
                    sent_at=_utcnow(),
                )
                self.session.add(reminder_log)
                self.session.flush()
            return True
        except IntegrityError:
            # Unique constraint (lifecycle_state_id, cycle_anchor, milestone) violated
            return False

    def get_sent_reminders(self, entity_id: UUID, cycle_anchor: datetime) -> set[str]:
        row_state = self._get_entity_state_row(entity_id)
        if row_state is None:
            return set()

        stmt = select(LifecycleReminderLog.milestone).where(
            LifecycleReminderLog.lifecycle_state_id == row_state.id,
            LifecycleReminderLog.cycle_anchor == cycle_anchor,
        )
        milestones = self.session.execute(stmt).scalars().all()
        return set(milestones)

    # ------------------------------------------------------------------
    # 7. Lifecycle Audit Events
    # ------------------------------------------------------------------

    def record_lifecycle_event(self, event: LifecycleEvent) -> None:
        row = LifecycleAuditEvent(
            id=uuid4(),
            organization_id=event.organization_id,
            branch_id=event.branch_id,
            event_name=event.event_name,
            actor_id=event.actor_id,
            previous_state=event.previous_state,
            new_state=event.new_state,
            timestamp=event.timestamp,
            reason=event.reason,
            approval_reference=event.approval_reference,
            source=event.source,
            payload_version=event.payload_version,
            details=event.details,
        )
        self.session.add(row)

        # Enqueue to durable transactional outbox within the same transaction
        from app.lifecycle.outbox import LifecycleOutboxService

        outbox_svc = LifecycleOutboxService(self.session)
        outbox_svc.enqueue(event)

        self.session.flush()

    def get_lifecycle_events(self, entity_id: UUID) -> list[LifecycleEvent]:
        stmt = (
            select(LifecycleAuditEvent)
            .where(
                (LifecycleAuditEvent.branch_id == entity_id)
                | (
                    (LifecycleAuditEvent.organization_id == entity_id)
                    & (LifecycleAuditEvent.branch_id.is_(None))
                )
            )
            .order_by(LifecycleAuditEvent.timestamp.asc())
        )
        rows = self.session.execute(stmt).scalars().all()
        return [
            LifecycleEvent(
                event_name=r.event_name,
                organization_id=r.organization_id,
                branch_id=r.branch_id,
                actor_id=r.actor_id,
                previous_state=r.previous_state,
                new_state=r.new_state,
                timestamp=_ensure_utc(r.timestamp),
                reason=r.reason,
                approval_reference=r.approval_reference,
                source=r.source,
                payload_version=r.payload_version,
                details=r.details or {},
            )
            for r in rows
        ]
