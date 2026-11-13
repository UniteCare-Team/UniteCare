"""Tests for WP5-C Phone change and Account recovery workflows."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.exceptions import (
    ChallengeNotFoundError,
    InvalidRecoveryAuthorizationError,
    RecoveryAuthorizationUnavailableError,
)
from app.auth.otp.recovery import (
    FailClosedRecoveryAuthorizer,
    MockRecoveryAuthorizer,
)
from app.auth.otp.service import OTPService
from app.core.config import Settings
from app.database.base import Base
from app.identity.enums import IdentifierType
from app.identity.exceptions import DuplicateIdentifierError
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
def mock_recovery_authorizer() -> MockRecoveryAuthorizer:
    return MockRecoveryAuthorizer()


@pytest.fixture
def otp_service(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_recovery_authorizer: MockRecoveryAuthorizer,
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
        recovery_authorizer=mock_recovery_authorizer,
    )


def test_phone_change_full_lifecycle(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Phone change adds unverified identifier, verifies OTP, promotes to primary, preserves history."""
    id_svc = IdentityService(otp_service._session)
    old_phone = "+919876543210"
    new_phone = "+919876543211"

    user, old_ident = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        old_phone,
        is_verified=True,
        is_primary=True,
    )
    otp_service._session.commit()

    # Initiate phone change
    challenge = otp_service.request_phone_change(user.id, new_phone)
    otp_service._session.commit()

    # The new identifier starts unverified and not primary
    new_ident = id_svc.repository.get_identifier(IdentifierType.PHONE, new_phone)
    assert new_ident is not None
    assert new_ident.is_verified is False
    assert new_ident.is_primary is False

    # Old identifier remains verified and primary
    otp_service._session.refresh(old_ident)
    assert old_ident.is_verified is True
    assert old_ident.is_primary is True

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    # Complete verification
    promoted = otp_service.verify_phone_change(user.id, challenge.id, otp_code)
    otp_service._session.commit()

    assert promoted.id == new_ident.id
    assert promoted.is_verified is True
    assert promoted.is_primary is True

    # Old identifier is still retained (history preserved) but demoted
    otp_service._session.refresh(old_ident)
    assert old_ident.is_verified is True
    assert old_ident.is_primary is False


def test_phone_change_rejects_already_registered_number(
    otp_service: OTPService,
) -> None:
    """Phone change cannot target a number that is already verified on another account."""
    id_svc = IdentityService(otp_service._session)

    user1, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    user2, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543211",
        is_verified=True,
        is_primary=True,
    )
    assert user2.id is not None
    otp_service._session.commit()

    # user1 attempts to change phone to user2's number
    with pytest.raises(DuplicateIdentifierError):
        otp_service.request_phone_change(user1.id, "+919876543211")


def test_phone_change_verification_rejects_different_user(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """A user cannot verify another user's phone change challenge."""
    id_svc = IdentityService(otp_service._session)

    user1, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    user2, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543211",
        is_verified=True,
        is_primary=True,
    )
    assert user2.id is not None
    otp_service._session.commit()

    challenge = otp_service.request_phone_change(user1.id, "+919876543212")
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    # user2 attempts to verify user1's challenge
    with pytest.raises(ChallengeNotFoundError):
        otp_service.verify_phone_change(user2.id, challenge.id, otp_code)


def test_account_recovery_with_valid_authorization(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
    mock_recovery_authorizer: MockRecoveryAuthorizer,
) -> None:
    """Account recovery updates phone and preserves canonical identity when authorized."""
    id_svc = IdentityService(otp_service._session)
    old_phone = "+919876543210"
    new_phone = "+919876543212"
    recovery_token = "secure-recovery-token-xyz"

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        old_phone,
        is_verified=True,
        is_primary=True,
    )
    otp_service._session.commit()

    # Register authorized recovery token
    mock_recovery_authorizer.register_authorization(user.id, recovery_token, new_phone)

    # Request recovery OTP
    challenge = otp_service.request_account_recovery(
        user.id,
        new_phone,
        recovery_token,
    )
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    # Verify recovery OTP
    promoted = otp_service.verify_account_recovery(
        user.id,
        challenge.id,
        otp_code,
        recovery_token,
    )
    otp_service._session.commit()

    assert promoted.user_id == user.id
    assert promoted.normalized_value == new_phone
    assert promoted.is_verified is True
    assert promoted.is_primary is True


def test_account_recovery_fails_with_invalid_token(
    otp_service: OTPService,
) -> None:
    """Account recovery fails when invalid recovery credentials are provided."""
    id_svc = IdentityService(otp_service._session)
    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    otp_service._session.commit()

    with pytest.raises(InvalidRecoveryAuthorizationError):
        otp_service.request_account_recovery(
            user.id,
            "+919876543212",
            "unauthorized-token",
        )


def test_account_recovery_fails_closed_without_authorizer(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Missing recovery authorizer fails closed to protect account ownership."""
    service = OTPService(
        session=test_db_session,
        delivery_provider=mock_delivery_provider,
        recovery_authorizer=FailClosedRecoveryAuthorizer(),
    )
    id_svc = IdentityService(test_db_session)
    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    test_db_session.commit()

    with pytest.raises(RecoveryAuthorizationUnavailableError):
        service.request_account_recovery(
            user.id,
            "+919876543212",
            "any-token",
        )
