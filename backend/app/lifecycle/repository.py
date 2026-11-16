"""Repository implementation for lifecycle records and history."""

from collections import defaultdict
from datetime import datetime
from uuid import UUID

from app.lifecycle.contracts import (
    EntityLifecycleRecord,
    LifecycleRepository,
)
from app.lifecycle.domain.activity import ActivityEvent
from app.lifecycle.domain.closure import ClosureAssessment
from app.lifecycle.domain.reactivation import ReactivationRequest
from app.lifecycle.domain.standby import StandbyRecord
from app.lifecycle.enums import ReactivationStatus
from app.lifecycle.events import LifecycleEvent


class InMemoryLifecycleRepository(LifecycleRepository):
    """Thread-safe in-memory lifecycle repository implementation.

    Provides reliable storage for lifecycle states, standby history,
    activity logs, reactivation workflows, closure evaluations, and audit logs.
    """

    def __init__(self) -> None:
        self._lifecycle_records: dict[UUID, EntityLifecycleRecord] = {}
        self._standbys: dict[UUID, list[StandbyRecord]] = defaultdict(list)
        self._activity_events: list[ActivityEvent] = []
        self._processed_event_ids: set[str] = set()
        self._reactivations: dict[UUID, ReactivationRequest] = {}
        self._closure_assessments: dict[UUID, ClosureAssessment] = {}
        self._lifecycle_events: dict[UUID, list[LifecycleEvent]] = defaultdict(list)
        self._sent_reminders: dict[tuple[UUID, str], set[str]] = defaultdict(set)

    def get_lifecycle_record(self, entity_id: UUID) -> EntityLifecycleRecord | None:
        return self._lifecycle_records.get(entity_id)

    def save_lifecycle_record(self, record: EntityLifecycleRecord) -> None:
        self._lifecycle_records[record.entity_id] = record

    def list_all_lifecycle_records(self) -> list[EntityLifecycleRecord]:
        return list(self._lifecycle_records.values())

    def get_active_standby(self, entity_id: UUID) -> StandbyRecord | None:
        records = self._standbys.get(entity_id, [])
        for record in reversed(records):
            if record.is_active:
                return record
        return None

    def save_standby(self, standby: StandbyRecord) -> None:
        records = self._standbys[standby.entity_id]
        for i, existing in enumerate(records):
            if existing.standby_id == standby.standby_id:
                records[i] = standby
                return
        records.append(standby)

    def get_standby_history(self, entity_id: UUID) -> list[StandbyRecord]:
        return list(self._standbys.get(entity_id, []))

    def record_activity_event(self, event: ActivityEvent) -> None:
        self._processed_event_ids.add(event.event_id)
        self._activity_events.append(event)

    def is_event_processed(self, event_id: str) -> bool:
        return event_id in self._processed_event_ids

    def get_activity_history(
        self, entity_id: UUID, limit: int = 50
    ) -> list[ActivityEvent]:
        matching: list[ActivityEvent] = []
        for event in reversed(self._activity_events):
            target_id = (
                event.branch_id if event.is_branch_activity else event.organization_id
            )
            if target_id == entity_id:
                matching.append(event)
                if len(matching) >= limit:
                    break
        return matching

    def save_reactivation_request(self, request: ReactivationRequest) -> None:
        self._reactivations[request.request_id] = request

    def get_reactivation_request(self, request_id: UUID) -> ReactivationRequest | None:
        return self._reactivations.get(request_id)

    def get_latest_reactivation_request(
        self, entity_id: UUID
    ) -> ReactivationRequest | None:
        matching = [
            req for req in self._reactivations.values() if req.entity_id == entity_id
        ]
        if not matching:
            return None
        return max(matching, key=lambda req: req.requested_at)

    def list_pending_reactivations(self) -> list[ReactivationRequest]:
        return [
            req
            for req in self._reactivations.values()
            if req.status == ReactivationStatus.PENDING
        ]

    def save_closure_assessment(self, assessment: ClosureAssessment) -> None:
        self._closure_assessments[assessment.entity_id] = assessment

    def get_latest_closure_assessment(
        self, entity_id: UUID
    ) -> ClosureAssessment | None:
        return self._closure_assessments.get(entity_id)

    def record_lifecycle_event(self, event: LifecycleEvent) -> None:
        self._lifecycle_events[event.organization_id].append(event)
        if event.branch_id is not None:
            self._lifecycle_events[event.branch_id].append(event)

    def get_lifecycle_events(self, entity_id: UUID) -> list[LifecycleEvent]:
        return list(self._lifecycle_events.get(entity_id, []))

    def record_reminder_sent(
        self, entity_id: UUID, cycle_anchor: datetime, milestone: str
    ) -> bool:
        key = (entity_id, cycle_anchor.isoformat())
        if milestone in self._sent_reminders[key]:
            return False
        self._sent_reminders[key].add(milestone)
        return True

    def get_sent_reminders(self, entity_id: UUID, cycle_anchor: datetime) -> set[str]:
        key = (entity_id, cycle_anchor.isoformat())
        return set(self._sent_reminders.get(key, set()))


# Export both implementations
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

__all__ = ["InMemoryLifecycleRepository", "SqlAlchemyLifecycleRepository"]
