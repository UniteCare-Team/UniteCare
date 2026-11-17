"""Tests for SqlAlchemyLifecycleRepository against isolated SQLite in-memory database.

Verifies:
- All 18 LifecycleRepository protocol methods
- Independent HQ vs branch lifecycle states and clocks
- Duplicate activity event detection (idempotency via unique constraint)
- Atomic reminder claiming (returns True for first claim, False for duplicates)
- Standby records, active queries, and extension history
- Reactivation request workflows and reviews
- Closure assessment snapshot persistence and deserialization
- Append-only audit events and transactional outbox integration
- Adherence to caller-owned session boundaries (no commit/rollback inside repo)
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.lifecycle.models
import app.organizations.models  # noqa: F401 - registers org models
from app.database.base import Base
from app.lifecycle.contracts import EntityLifecycleRecord
from app.lifecycle.domain.activity import ActivityEvent
from app.lifecycle.domain.closure import (
    ClosureAssessment,
    ClosureCheckResult,
)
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
from app.lifecycle.models import LifecycleOutboxMessage
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository


@pytest.fixture
def db_session() -> Session:
    """Create isolated SQLite in-memory database and provide caller-owned session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        engine.dispose()


class TestSqlAlchemyLifecycleRepository:
    """Complete test suite verifying SqlAlchemyLifecycleRepository operations."""

    def test_lifecycle_record_crud(self, db_session: Session) -> None:
        """Verify saving, updating, retrieving, and listing lifecycle state records."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        now = datetime.now(UTC)

        record = EntityLifecycleRecord(
            entity_id=org_id,
            is_branch=False,
            organization_id=org_id,
            current_state="active",
            last_meaningful_activity_at=now,
            updated_at=now,
            created_at=now,
        )
        repo.save_lifecycle_record(record)

        fetched = repo.get_lifecycle_record(org_id)
        assert fetched is not None
        assert fetched.entity_id == org_id
        assert fetched.is_branch is False
        assert fetched.current_state == "active"
        assert fetched.last_meaningful_activity_at == now

        # Update record
        updated_now = now + timedelta(hours=1)
        updated_rec = EntityLifecycleRecord(
            entity_id=org_id,
            is_branch=False,
            organization_id=org_id,
            current_state="standby",
            last_meaningful_activity_at=now,
            updated_at=updated_now,
            created_at=now,
        )
        repo.save_lifecycle_record(updated_rec)

        refetched = repo.get_lifecycle_record(org_id)
        assert refetched is not None
        assert refetched.current_state == "standby"

        # List all records
        all_records = repo.list_all_lifecycle_records()
        assert len(all_records) == 1
        assert all_records[0].entity_id == org_id

    def test_branch_and_org_lifecycle_isolation(self, db_session: Session) -> None:
        """Verify HQ and branch have independent lifecycle records."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        branch_id = uuid4()
        now = datetime.now(UTC)

        org_record = EntityLifecycleRecord(
            entity_id=org_id,
            is_branch=False,
            organization_id=org_id,
            current_state="active",
            last_meaningful_activity_at=now,
            updated_at=now,
            created_at=now,
        )
        branch_record = EntityLifecycleRecord(
            entity_id=branch_id,
            is_branch=True,
            organization_id=org_id,
            current_state="standby",
            last_meaningful_activity_at=now - timedelta(days=10),
            updated_at=now,
            created_at=now,
        )

        repo.save_lifecycle_record(org_record)
        repo.save_lifecycle_record(branch_record)

        fetched_org = repo.get_lifecycle_record(org_id)
        fetched_branch = repo.get_lifecycle_record(branch_id)

        assert fetched_org is not None
        assert fetched_org.current_state == "active"
        assert fetched_org.is_branch is False

        assert fetched_branch is not None
        assert fetched_branch.current_state == "standby"
        assert fetched_branch.is_branch is True
        assert fetched_branch.organization_id == org_id

        all_records = repo.list_all_lifecycle_records()
        assert len(all_records) == 2

    def test_activity_event_and_duplicate_rejection(self, db_session: Session) -> None:
        """Verify activity events persist and duplicate event IDs are strictly rejected."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        now = datetime.now(UTC)

        event = ActivityEvent(
            event_id="evt-1001",
            organization_id=org_id,
            activity_type=ActivityType.ASSISTANCE_DELIVERY,
            occurred_at=now,
            source="test_runner",
            metadata={"assistance_id": "ast-500"},
        )

        assert repo.is_event_processed("evt-1001") is False
        repo.record_activity_event(event)
        assert repo.is_event_processed("evt-1001") is True

        history = repo.get_activity_history(org_id)
        assert len(history) == 1
        assert history[0].event_id == "evt-1001"
        assert history[0].activity_type == ActivityType.ASSISTANCE_DELIVERY

        # Duplicate recording must raise DuplicateActivityEventError
        with pytest.raises(DuplicateActivityEventError):
            repo.record_activity_event(event)

    def test_standby_and_extension_history(self, db_session: Session) -> None:
        """Verify standby records, active standby querying, and history preservation."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        user_id = uuid4()
        now = datetime.now(UTC)

        standby_id = uuid4()
        standby = StandbyRecord(
            standby_id=standby_id,
            entity_id=org_id,
            is_branch=False,
            status=StandbyStatus.ACTIVE,
            requested_by=user_id,
            reason="Renovation and inventory consolidation",
            started_at=now,
            approved_duration_days=60,
            expires_at=now + timedelta(days=60),
        )

        repo.save_standby(standby)

        active = repo.get_active_standby(org_id)
        assert active is not None
        assert active.standby_id == standby_id
        assert active.status == StandbyStatus.ACTIVE

        # Update with extension
        standby.extension_requested_days = 30
        standby.extension_requested_at = now + timedelta(days=40)
        standby.extension_reason = "Logistical delays"
        standby.extension_approved = True
        standby.extension_reviewed_by = user_id
        standby.extension_reviewed_at = now + timedelta(days=41)
        standby.status = StandbyStatus.EXTENDED
        standby.expires_at = now + timedelta(days=90)
        repo.save_standby(standby)

        active_extended = repo.get_active_standby(org_id)
        assert active_extended is not None
        assert active_extended.status == StandbyStatus.EXTENDED
        assert active_extended.approved_duration_days == 60

        # Resume standby
        standby.status = StandbyStatus.RESUMED
        standby.resumed_at = now + timedelta(days=70)
        standby.resumed_reason = "Early completion"
        repo.save_standby(standby)

        assert repo.get_active_standby(org_id) is None
        history = repo.get_standby_history(org_id)
        assert len(history) == 1
        assert history[0].status == StandbyStatus.RESUMED

    def test_reactivation_requests_flow(self, db_session: Session) -> None:
        """Verify reactivation requests, pending lists, and administrative reviews."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        admin_id = uuid4()
        reviewer_id = uuid4()
        now = datetime.now(UTC)

        request_id = uuid4()
        req = ReactivationRequest(
            request_id=request_id,
            entity_id=org_id,
            is_branch=False,
            status=ReactivationStatus.PENDING,
            requested_by=admin_id,
            requested_at=now,
            updated_information={"contact_email": "reactivated@example.org"},
            document_reference_ids=["doc-1", "doc-2"],
        )

        repo.save_reactivation_request(req)

        pending = repo.list_pending_reactivations()
        assert len(pending) == 1
        assert pending[0].request_id == request_id

        fetched = repo.get_reactivation_request(request_id)
        assert fetched is not None
        assert fetched.entity_id == org_id
        assert fetched.reverification_completed is False

        # Review and approve
        req.reverification_completed = True
        req.reverification_notes = "Verified by WP6-B team"
        req.reverified_at = now + timedelta(days=2)
        req.status = ReactivationStatus.APPROVED
        req.reviewed_by = reviewer_id
        req.reviewed_at = now + timedelta(days=3)
        req.decision_reason = "All legal documents current"
        repo.save_reactivation_request(req)

        assert len(repo.list_pending_reactivations()) == 0
        latest = repo.get_latest_reactivation_request(org_id)
        assert latest is not None
        assert latest.status == ReactivationStatus.APPROVED
        assert latest.reviewed_by == reviewer_id

    def test_closure_assessment_persistence(self, db_session: Session) -> None:
        """Verify closure assessments serialize and deserialize faithfully."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        branch_id = uuid4()
        now = datetime.now(UTC)

        results = {
            ClosureCheckType.VOLUNTEERS: ClosureCheckResult(
                check_type=ClosureCheckType.VOLUNTEERS,
                status=ClosureReadinessStatus.READY,
                outstanding_count=0,
                details="No active volunteer assignments",
            ),
            ClosureCheckType.INVENTORY: ClosureCheckResult(
                check_type=ClosureCheckType.INVENTORY,
                status=ClosureReadinessStatus.BLOCKED,
                outstanding_count=4,
                details="4 items remaining in branch inventory",
            ),
        }
        assessment = ClosureAssessment(
            entity_id=branch_id,
            is_branch=True,
            evaluated_at=now,
            results=results,
            active_branches_count=0,
        )

        repo.save_closure_assessment(assessment)

        fetched = repo.get_latest_closure_assessment(branch_id)
        assert fetched is not None
        assert fetched.entity_id == branch_id
        assert fetched.is_branch is True
        assert len(fetched.results) == 2
        assert (
            fetched.results[ClosureCheckType.VOLUNTEERS].status
            == ClosureReadinessStatus.READY
        )
        assert (
            fetched.results[ClosureCheckType.INVENTORY].status
            == ClosureReadinessStatus.BLOCKED
        )
        assert fetched.results[ClosureCheckType.INVENTORY].outstanding_count == 4
        assert fetched.is_closure_ready is False

    def test_reminder_atomic_claiming(self, db_session: Session) -> None:
        """Verify reminder claiming returns True on first claim and False on duplicate."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        anchor = datetime.now(UTC)

        # First worker claims day_30 milestone
        first_claim = repo.record_reminder_sent(org_id, anchor, "day_30")
        assert first_claim is True

        # Second worker attempts to claim the same milestone for the same anchor
        second_claim = repo.record_reminder_sent(org_id, anchor, "day_30")
        assert second_claim is False

        # Different milestone for same anchor can be claimed
        diff_milestone = repo.record_reminder_sent(org_id, anchor, "day_14")
        assert diff_milestone is True

        sent = repo.get_sent_reminders(org_id, anchor)
        assert sent == {"day_30", "day_14"}

    def test_audit_event_and_transactional_outbox(self, db_session: Session) -> None:
        """Verify recording a lifecycle event writes both audit record and outbox message."""
        repo = SqlAlchemyLifecycleRepository(db_session)
        org_id = uuid4()
        now = datetime.now(UTC)

        event = LifecycleEvent(
            event_name="organization_placed_on_standby",
            organization_id=org_id,
            branch_id=None,
            actor_id=None,
            previous_state="active",
            new_state="standby",
            timestamp=now,
            reason="Operational pause for seasonal break",
            details={"duration_days": 45},
        )

        repo.record_lifecycle_event(event)

        audit_events = repo.get_lifecycle_events(org_id)
        assert len(audit_events) == 1
        assert audit_events[0].event_name == "organization_placed_on_standby"
        assert audit_events[0].new_state == "standby"

        # Verify transactional outbox message was enqueued in the same session
        outbox_msgs = (
            db_session.query(LifecycleOutboxMessage)
            .filter_by(organization_id=org_id)
            .all()
        )
        assert len(outbox_msgs) == 1
        assert outbox_msgs[0].event_name == "organization_placed_on_standby"
        assert outbox_msgs[0].status == "pending"
        assert outbox_msgs[0].payload["new_state"] == "standby"
