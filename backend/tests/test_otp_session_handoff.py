"""Tests for WP5-C Session Handoff integration with WP5-D."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.enums import OTPPurpose
from app.auth.otp.exceptions import SessionServiceUnavailableError
from app.auth.otp.service import OTPService
from app.auth.otp.session_handoff import (
    FailClosedSessionIssuer,
    MockSessionIssuer,
)
from app.core.config import Settings
from app.database.base import Base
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
def mock_session_issuer() -> MockSessionIssuer:
    return MockSessionIssuer()


@pytest.fixture
def otp_service(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_session_issuer: MockSessionIssuer,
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
        session_issuer=mock_session_issuer,
    )


def test_session_handoff_preserves_principal_metadata(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_session_issuer: MockSessionIssuer,
) -> None:
    """AuthenticatedPrincipal metadata is preserved during handoff to WP5-D."""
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
        role_code=RoleCode.FIELD_REPORTER,
        scope_type=ScopeType.PLATFORM,
    )
    otp_service._session.commit()

    challenge, _ = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    otp_service._session.commit()

    principal = otp_service.authenticate_login_with_otp(
        challenge.id,
        mock_delivery_provider.last_otp,
    )

    # Hand off to WP5-D session issuer
    session_result = otp_service.issue_session_for_principal(principal)

    assert session_result.user_id == user.id
    assert session_result.auth_method == "otp"
    assert session_result.original_auth_method == "otp"
    assert session_result.assurance_level == "aal1"
    assert session_result.mfa_verified is False
    assert len(mock_session_issuer.issued_sessions) == 1
    assert mock_session_issuer.issued_sessions[0] == principal


def test_session_handoff_fails_closed_when_unconfigured(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Missing WP5-D session service integration fails closed."""
    service = OTPService(
        session=test_db_session,
        delivery_provider=mock_delivery_provider,
        session_issuer=FailClosedSessionIssuer(),
    )
    id_svc = IdentityService(test_db_session)
    phone = "+919876543210"

    _user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    test_db_session.commit()

    challenge, _ = service.request_otp(phone, OTPPurpose.LOGIN)
    test_db_session.commit()

    principal = service.authenticate_login_with_otp(
        challenge.id,
        mock_delivery_provider.last_otp,
    )

    with pytest.raises(SessionServiceUnavailableError):
        service.issue_session_for_principal(principal)
