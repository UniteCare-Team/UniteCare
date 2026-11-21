"""Tests verifying honest notification delivery semantics and direct applicant registration.

Verifies:
1. When email backend is set to 'console' in staging (zero-billing deployment),
   applicant registration creates a canonical applicant account immediately without
   requiring Platform Admin approval and without falsely claiming email is verified.
2. Applicants can sign in immediately via password login while holding zero NGO roles.
3. Outbox still marks notification items as failed honestly when channels are unavailable.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher
from app.auth.service import PasswordAuthService
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import AccountStatus, IdentifierType, IdentityService
from app.lifecycle.events import LifecycleEvent
from app.lifecycle.notifications import UnifiedLifecycleNotificationDispatcher
from app.lifecycle.outbox import LifecycleOutboxService
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository
from app.main import create_app
from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine):
    return sessionmaker(
        bind=db_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@pytest.fixture
def session(session_factory) -> Session:
    sess = session_factory()
    try:
        yield sess
    finally:
        sess.rollback()
        sess.close()


def test_applicant_registration_succeeds_honestly_in_staging_with_console_email(
    session: Session,
) -> None:
    """In staging with console email backend, applicant registration succeeds immediately,
    keeps is_verified=False honestly, omits debug tokens, and permits immediate login."""
    staging_settings = Settings(
        environment="staging",
        email_backend="console",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )

    identity_service = IdentityService(session)
    password_repo = PasswordCredentialRepository(session)
    hasher = PasswordHasher(settings=staging_settings)

    provisioner = OnboardingApplicantProvisioner(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
        settings=staging_settings,
    )

    email = "applicant.unverified@example.org"
    password = "SecurePassword123!"
    result = provisioner.initiate_registration(
        email=email,
        password=password,
        full_name="Dr. Sample Applicant",
    )
    session.flush()

    assert result.success is True
    assert result.user_id is not None
    assert result.email == email
    assert result.email_verified is False
    assert result.debug_raw_token is None
    assert "Platform Administrator" not in result.message

    found = identity_service.find_user_by_identifier(
        IdentifierType.EMAIL, email, require_verified=False
    )
    assert found is not None
    user, ident = found
    assert user.account_status == AccountStatus.ACTIVE
    assert ident.is_verified is False
    assert ident.verified_at is None
    assert ident.is_primary is False
    assert identity_service.list_role_grants(user.id) == ()

    # Immediate login succeeds with exact email & password without any admin action
    auth_svc = PasswordAuthService(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=hasher,
    )
    auth_res = auth_svc.authenticate_with_password(email, password)
    assert auth_res.principal.user_id == user.id
    assert auth_res.principal.identifier_verified is False


def test_applicant_registration_http_endpoint_succeeds_in_staging_console_mode(
    session: Session,
) -> None:
    """FastAPI /api/v1/onboarding/register returns HTTP 201 in staging with console email."""
    staging_settings = Settings(
        environment="staging",
        email_backend="console",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    staging_app = create_app(settings=staging_settings)
    staging_app.dependency_overrides[get_db] = lambda: session
    staging_app.dependency_overrides[get_settings] = lambda: staging_settings

    with TestClient(staging_app) as client:
        response = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "applicant.test@example.org",
                "password": "ValidPassword123!",
                "full_name": "Test NGO Founder",
            },
        )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["email"] == "applicant.test@example.org"
    assert body["email_verified"] is False
    assert body["debug_raw_token"] is None
    assert "account has been created successfully" in body["message"].lower()
    assert "Platform Administrator" not in body["message"]


def test_outbox_marks_message_failed_when_dispatcher_reports_unavailable(
    session: Session,
) -> None:
    """Verify outbox marks message as failed (without infinite retries) when channels are unavailable."""
    from app.organizations.enums import (
        OrganizationCategory,
        OrganizationStatus,
        VerificationStatus,
    )
    from app.organizations.models import Organization

    repo = SqlAlchemyLifecycleRepository(session)
    outbox_svc = LifecycleOutboxService(session)
    org_id = uuid4()
    now = datetime.now(UTC)

    session.add(
        Organization(
            id=org_id,
            name="Outbox Test Organization",
            display_name="Outbox Test Org",
            slug=f"outbox-test-{org_id.hex[:8]}",
            category=OrganizationCategory.DISASTER_RELIEF.value,
            registration_number=f"WB-OUT-{org_id.hex[:8]}",
            contact_email="outbox@example.org",
            contact_phone="+919830011111",
            address_line1="10 Park Street",
            city="Kolkata",
            state_province="West Bengal",
            postal_code="700016",
            country_code="IN",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=now,
        )
    )
    session.flush()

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
