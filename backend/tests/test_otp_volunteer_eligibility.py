"""Tests for WP5-C Volunteer NGO membership validation and fail-closed WP7 integration."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.eligibility import (
    FailClosedVolunteerEligibilityProvider,
    MockVolunteerEligibilityProvider,
)
from app.auth.otp.enums import OTPPurpose
from app.auth.otp.exceptions import (
    InactiveNGOMembershipError,
    NGOMembershipUnavailableError,
)
from app.auth.otp.service import OTPService
from app.core.config import Settings
from app.database.base import Base
from app.identity.contracts import ScopeContext
from app.identity.enums import IdentifierType, RoleCode, ScopeType
from app.identity.service import IdentityService


@pytest.fixture
def test_db_session() -> Session:
    """In-memory SQLite session with all tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def mock_delivery_provider() -> MockSMSDeliveryProvider:
    return MockSMSDeliveryProvider()


@pytest.fixture
def mock_membership_provider() -> MockVolunteerEligibilityProvider:
    return MockVolunteerEligibilityProvider()


@pytest.fixture
def otp_service(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_membership_provider: MockVolunteerEligibilityProvider,
) -> OTPService:
    settings = Settings(
        otp_length=6,
        otp_expiry_seconds=300,
        otp_max_attempts=5,
        otp_resend_cooldown_seconds=30,
    )
    return OTPService(
        session=test_db_session,
        settings=settings,
        delivery_provider=mock_delivery_provider,
        membership_provider=mock_membership_provider,
    )


def test_volunteer_login_with_active_membership_succeeds(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_membership_provider: MockVolunteerEligibilityProvider,
) -> None:
    """Volunteer with verified active NGO membership successfully authenticates."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"
    org_id = uuid4()

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    otp_service._session.commit()

    # Register active membership in mock provider
    mock_membership_provider.register_active_membership(
        user_id=user.id,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )

    challenge, eligible = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    assert eligible is True
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    active_scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    principal = otp_service.authenticate_login_with_otp(
        challenge.id,
        otp_code,
        active_scope=active_scope,
    )
    assert principal.user_id == user.id
    assert principal.active_scope == active_scope


def test_volunteer_login_with_inactive_membership_rejected(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Volunteer without active NGO membership is rejected with InactiveNGOMembershipError."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"
    org_id = uuid4()

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    otp_service._session.commit()

    # Note: user is NOT registered in mock_membership_provider
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    with pytest.raises(InactiveNGOMembershipError):
        otp_service.authenticate_login_with_otp(challenge.id, otp_code)


def test_missing_wp7_provider_fails_closed(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """When WP7 membership integration is unconfigured, volunteer login fails closed."""
    service = OTPService(
        session=test_db_session,
        delivery_provider=mock_delivery_provider,
        membership_provider=FailClosedVolunteerEligibilityProvider(),
    )
    id_svc = IdentityService(test_db_session)
    phone = "+919876543210"
    org_id = uuid4()

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    test_db_session.commit()

    challenge, _ = service.request_otp(phone, OTPPurpose.LOGIN)
    test_db_session.commit()

    with pytest.raises(NGOMembershipUnavailableError):
        service.authenticate_login_with_otp(
            challenge.id,
            mock_delivery_provider.last_otp,
        )


def test_platform_scoped_volunteer_without_membership_rejected(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Volunteer grant at platform scope without NGO/branch membership is rejected."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.PLATFORM,
    )
    otp_service._session.commit()

    challenge, _ = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    otp_service._session.commit()

    with pytest.raises(InactiveNGOMembershipError, match="organization or branch"):
        otp_service.authenticate_login_with_otp(
            challenge.id,
            mock_delivery_provider.last_otp,
        )
