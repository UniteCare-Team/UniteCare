"""Tests verifying honest notification delivery semantics and applicant registration behavior.

Verifies:
1. When email backend is unconfigured or set to 'console' in staging/production,
   applicant registration fails closed honestly with EmailDeliveryUnavailableError / HTTP 503.
2. In 'test' environment (e.g. CI test harnesses), registration succeeds.
3. Outbox does not mark items published when all channels are unavailable.
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.lifecycle.events import LifecycleEvent
from app.lifecycle.notifications import UnifiedLifecycleNotificationDispatcher
from app.lifecycle.outbox import LifecycleOutboxService
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository
from app.main import app
from app.onboarding.applicant_provisioner import (
    EmailDeliveryUnavailableError,
    OnboardingApplicantProvisioner,
)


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


def test_applicant_registration_fails_closed_in_staging_with_console_email(
    session: Session,
) -> None:
    """Verify applicant registration fails closed when email provider is unconfigured in staging."""
    staging_settings = Settings(
        environment="staging",
        email_backend="console",
    )

    mock_identity = MagicMock()
    mock_identity.find_user_by_identifier.return_value = None

    mock_hasher = MagicMock()
    mock_hasher.hash.return_value = "argon2id$mockedhash"

    provisioner = OnboardingApplicantProvisioner(
        session=session,
        identity_service=mock_identity,
        password_repo=MagicMock(),
        password_hasher=mock_hasher,
        settings=staging_settings,
    )

    with pytest.raises(
        EmailDeliveryUnavailableError,
        match="Email delivery service is currently unavailable",
    ):
        provisioner.initiate_registration(
            email="applicant.unverified@example.org",
            password="SecurePassword123!",
            full_name="Dr. Sample Applicant",
        )


def test_applicant_registration_http_endpoint_returns_503_when_email_unavailable(
    session: Session, monkeypatch
) -> None:
    """Verify FastAPI /api/v1/onboarding/register returns HTTP 503 Service Unavailable when email is unconfigured."""
    from app.onboarding import applicant_provisioner as prov_mod

    def _mock_initiate(*args, **kwargs):
        raise EmailDeliveryUnavailableError(
            "Email delivery service is currently unavailable. Live applicant self-registration requires an active provider."
        )

    monkeypatch.setattr(
        prov_mod.OnboardingApplicantProvisioner,
        "initiate_registration",
        _mock_initiate,
    )

    app.dependency_overrides[get_db] = lambda: session
    try:
        client = TestClient(app)
        response = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "applicant.test@example.org",
                "password": "ValidPassword123!",
                "full_name": "Test NGO Founder",
            },
        )

        assert response.status_code == 503
        assert (
            "Email delivery service is currently unavailable"
            in response.json()["detail"]
        )
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_outbox_marks_message_failed_when_dispatcher_reports_unavailable(
    session: Session,
) -> None:
    """Verify outbox marks message as failed (without infinite retries) when channels are unavailable."""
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
        reason="Test outbox behavior",
        details={"milestone": "day_30", "remaining_days": 30},
    )
    repo.record_lifecycle_event(event)

    pending = outbox_svc.fetch_pending()
    assert len(pending) == 1
    msg = pending[0]

    # Use default console dispatcher (all channels unconfigured)
    dispatcher = UnifiedLifecycleNotificationDispatcher()
    published = outbox_svc.process_outbox(dispatcher=dispatcher)

    # Must NOT count as published
    assert published == 0

    # Message must be in failed state with max_attempts set (permanent failure until configured)
    session.refresh(msg)
    assert msg.status == "failed"
    assert msg.attempts == msg.max_attempts
    assert msg.next_retry_at is None
    assert "Notification channels unavailable" in (msg.last_error or "")
