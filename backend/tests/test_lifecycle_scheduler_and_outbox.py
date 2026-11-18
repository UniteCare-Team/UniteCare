"""Tests for LifecycleScheduler, LifecycleOutboxService, and Notification dispatching."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.lifecycle.models
import app.organizations.models  # noqa: F401
from app.database.base import Base
from app.lifecycle.contracts import EntityLifecycleRecord
from app.lifecycle.domain.standby import StandbyRecord
from app.lifecycle.enums import StandbyStatus
from app.lifecycle.events import LifecycleEvent
from app.lifecycle.notifications import (
    LifecycleNotificationFormatter,
    UnifiedLifecycleNotificationDispatcher,
)
from app.lifecycle.outbox import LifecycleOutboxService
from app.lifecycle.scheduler import LifecycleScheduler
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine):
    return sessionmaker(bind=db_engine, autoflush=False, autocommit=False)


@pytest.fixture
def session(session_factory) -> Session:
    sess = session_factory()
    try:
        yield sess
    finally:
        sess.rollback()
        sess.close()


class TestLifecycleSchedulerAndOutbox:
    """Verifies autonomous scheduler execution, outbox processing, and notification routing."""

    def test_scheduler_resumes_expired_standbys(
        self, session_factory, session: Session
    ) -> None:
        """Verify scheduler automatically resumes expired standbys and records audit event."""
        repo = SqlAlchemyLifecycleRepository(session)
        org_id = uuid4()
        user_id = uuid4()
        past = datetime.now(UTC) - timedelta(days=70)

        # Standby expired 10 days ago (approved for 60 days)
        record = EntityLifecycleRecord(
            entity_id=org_id,
            is_branch=False,
            organization_id=org_id,
            current_state="standby",
            last_meaningful_activity_at=past,
            updated_at=past,
            created_at=past,
        )
        repo.save_lifecycle_record(record)

        standby = StandbyRecord(
            standby_id=uuid4(),
            entity_id=org_id,
            is_branch=False,
            status=StandbyStatus.ACTIVE,
            requested_by=user_id,
            reason="Renovation",
            started_at=past,
            approved_duration_days=60,
            expires_at=past + timedelta(days=60),
        )
        repo.save_standby(standby)
        session.commit()

        # Run scheduler
        scheduler = LifecycleScheduler(session_factory=session_factory)
        result = scheduler.run_once()

        assert result.is_success is True
        assert result.resumed_standbys == 1

        # Verify state is restored to active
        fresh_session = session_factory()
        fresh_repo = SqlAlchemyLifecycleRepository(fresh_session)
        fresh_record = fresh_repo.get_lifecycle_record(org_id)
        assert fresh_record is not None
        assert fresh_record.current_state == "active"

        # Verify standby is no longer active
        assert fresh_repo.get_active_standby(org_id) is None
        fresh_session.close()

    def test_outbox_processing_and_exponential_backoff(self, session: Session) -> None:
        """Verify outbox queuing, dispatching, and exponential backoff retry on failure."""
        repo = SqlAlchemyLifecycleRepository(session)
        outbox_svc = LifecycleOutboxService(session)
        org_id = uuid4()
        now = datetime.now(UTC)

        event = LifecycleEvent(
            event_name="organization_inactivity_warning",
            organization_id=org_id,
            branch_id=None,
            actor_id=None,
            previous_state="active",
            new_state="active",
            timestamp=now,
            reason="30 days remaining",
            details={"milestone": "day_30", "remaining_days": 30},
        )
        repo.record_lifecycle_event(event)

        pending = outbox_svc.fetch_pending()
        assert len(pending) == 1
        msg = pending[0]
        assert msg.status == "pending"
        assert msg.attempts == 0

        # Simulate failed delivery
        outbox_svc.mark_delivery_failed(msg, "SMTP connection refused")
        assert msg.status == "failed"
        assert msg.attempts == 1
        assert msg.next_retry_at is not None
        assert msg.next_retry_at > now

        # Successful publication
        outbox_svc.mark_published(msg)
        assert msg.status == "published"
        assert msg.published_at is not None

    def test_notification_formatter_and_dispatcher(self) -> None:
        """Verify notification formatter builds user-friendly messages for lifecycle milestones."""
        payload = {
            "event_name": "organization_inactivity_warning",
            "organization_id": str(uuid4()),
            "branch_id": None,
            "details": {"milestone": "14_days", "remaining_days": 14},
        }

        notif = LifecycleNotificationFormatter.format(payload)
        assert "14 days remaining" in notif.title
        assert "meaningful operational activity" in notif.body
        assert notif.priority == "normal"
        assert "email" in notif.channels
        assert "in_app" in notif.channels

        # 1. Console backend must NOT be counted as successful delivery
        console_dispatcher = UnifiedLifecycleNotificationDispatcher()
        res_console = console_dispatcher.dispatch_lifecycle_event(payload)
        assert res_console is False

        # 2. Configured live email provider counts as successful delivery
        from unittest.mock import MagicMock

        live_settings = MagicMock()
        live_settings.email_backend = "smtp"
        live_settings.push_notification_server_key = None
        live_dispatcher = UnifiedLifecycleNotificationDispatcher(settings=live_settings)
        res_live = live_dispatcher.dispatch_lifecycle_event(payload)
        assert res_live is True

    def test_scheduler_skips_when_advisory_lock_held(
        self, session_factory, monkeypatch
    ) -> None:
        """Verify scheduler skips cycle and logs warning when PostgreSQL advisory lock is held."""
        from app.lifecycle import scheduler as sched_module

        # Simulate active advisory lock held by another worker
        monkeypatch.setattr(sched_module, "_try_acquire_advisory_lock", lambda s: False)

        scheduler = LifecycleScheduler(session_factory=session_factory)
        result = scheduler.run_once()

        assert result.is_success is True
        assert result.resumed_standbys == 0
        assert len(result.inactivity_evaluations) == 0
        assert result.outbox_published == 0
        assert len(result.errors) == 0

    def test_scheduler_fails_closed_on_lock_acquisition_database_error(
        self, session_factory, monkeypatch
    ) -> None:
        """Verify scheduler fails closed and records error when PostgreSQL lock query fails."""
        from app.lifecycle import scheduler as sched_module
        from app.lifecycle.scheduler import AdvisoryLockAcquisitionError

        def _raise_error(s):
            raise AdvisoryLockAcquisitionError("Connection terminated by peer")

        monkeypatch.setattr(sched_module, "_try_acquire_advisory_lock", _raise_error)

        scheduler = LifecycleScheduler(session_factory=session_factory)
        result = scheduler.run_once()

        assert result.is_success is False
        assert len(result.errors) == 1
        assert result.errors[0]["stage"] == "advisory_lock_acquisition"
        assert "Connection terminated by peer" in result.errors[0]["error"]
        assert result.resumed_standbys == 0
        assert len(result.inactivity_evaluations) == 0
        assert result.outbox_published == 0

    def test_scheduler_advisory_lock_sqlite_bypass(self, session: Session) -> None:
        """Verify SQLite dialect gracefully bypasses PostgreSQL advisory lock."""
        from app.lifecycle.scheduler import (
            _release_advisory_lock,
            _try_acquire_advisory_lock,
        )

        # Should return True without error for SQLite
        assert _try_acquire_advisory_lock(session) is True
        # Should not raise exception
        assert _release_advisory_lock(session) is True

    def test_advisory_lock_pg_error_handling(
        self, session: Session, monkeypatch
    ) -> None:
        """Verify _try_acquire_advisory_lock raises AdvisoryLockAcquisitionError on SQLAlchemyError."""
        from unittest.mock import MagicMock

        from sqlalchemy.exc import OperationalError

        from app.lifecycle.scheduler import (
            AdvisoryLockAcquisitionError,
            _try_acquire_advisory_lock,
        )

        # Mock dialect name as postgresql and session.execute to raise OperationalError
        mock_bind = MagicMock()
        mock_bind.dialect.name = "postgresql"
        monkeypatch.setattr(session, "get_bind", lambda: mock_bind)
        monkeypatch.setattr(
            session,
            "execute",
            MagicMock(side_effect=OperationalError("SELECT", {}, Exception("DB down"))),
        )

        with pytest.raises(
            AdvisoryLockAcquisitionError, match="Advisory lock query failed"
        ):
            _try_acquire_advisory_lock(session)
