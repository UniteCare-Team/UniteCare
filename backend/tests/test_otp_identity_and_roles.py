"""Tests for WP5-C Mobile OTP Identity integration, role registration, and principal contract."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.enums import OTPPurpose
from app.auth.otp.exceptions import (
    InvalidOTPError,
    InvalidPhoneError,
    PrivilegedRoleAssignmentForbiddenError,
)
from app.auth.otp.service import OTPService
from app.core.config import Settings
from app.database.base import Base
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.exceptions import (
    AccountStatusBlockedError,
)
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
def otp_service(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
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
    )


def test_verified_phone_login_flow(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Verified phone number logs in and produces canonical AuthenticatedPrincipal."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"

    user, ident = id_svc.create_user_with_identifier(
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

    # Request login OTP
    challenge, eligible = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    assert eligible is True
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    # Authenticate with OTP
    principal = otp_service.authenticate_login_with_otp(challenge.id, otp_code)
    assert principal.user_id == user.id
    assert principal.auth_method == AuthMethod.OTP
    assert principal.assurance_level == AuthAssuranceLevel.AAL1
    assert principal.mfa_verified is False
    assert principal.verified_identifier_id == ident.id
    assert principal.verified_identifier_type == IdentifierType.PHONE
    assert principal.is_restricted is False
    assert len(principal.grants) == 1
    assert principal.grants[0].role_code == RoleCode.FIELD_REPORTER


def test_unverified_phone_cannot_perform_normal_login(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """An unverified phone number is rejected from normal login flow."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"

    # Create account with unverified phone
    id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=False,
        is_primary=False,
    )
    otp_service._session.commit()

    # Login request indicates account is ineligible (anti-enumeration)
    challenge, eligible = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    assert eligible is False
    assert mock_delivery_provider.last_otp is None
    otp_service._session.commit()

    # Attempting to authenticate this challenge fails
    with pytest.raises(InvalidOTPError):
        otp_service.authenticate_login_with_otp(challenge.id, "123456")


def test_invalid_international_phone_rejected(
    otp_service: OTPService,
) -> None:
    """Phone numbers without explicit '+' prefix or invalid numbering plan are rejected."""
    with pytest.raises(InvalidPhoneError):
        otp_service.request_otp("9876543210", OTPPurpose.REGISTRATION)

    with pytest.raises(InvalidPhoneError):
        otp_service.request_otp("+9999999999999999", OTPPurpose.REGISTRATION)


@pytest.mark.parametrize(
    "blocked_status",
    [AccountStatus.SUSPENDED, AccountStatus.DEACTIVATED, AccountStatus.BANNED],
)
def test_blocked_account_statuses_cannot_authenticate(
    otp_service: OTPService,
    blocked_status: AccountStatus,
) -> None:
    """Suspended, deactivated, and banned accounts are blocked from OTP authentication."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"

    _user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        status=blocked_status,
        is_verified=True,
        is_primary=True,
    )
    otp_service._session.commit()

    with pytest.raises(AccountStatusBlockedError):
        otp_service.request_otp(phone, OTPPurpose.LOGIN)


def test_restricted_account_can_authenticate_with_restriction_flag(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Restricted accounts are permitted to authenticate with is_restricted=True."""
    id_svc = IdentityService(otp_service._session)
    phone = "+919876543210"

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        status=AccountStatus.RESTRICTED,
        is_verified=True,
        is_primary=True,
    )
    otp_service._session.commit()

    challenge, eligible = otp_service.request_otp(phone, OTPPurpose.LOGIN)
    assert eligible is True
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    principal = otp_service.authenticate_login_with_otp(challenge.id, otp_code)
    assert principal.user_id == user.id
    assert principal.is_restricted is True


def test_independent_social_worker_registration(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Independent Social Worker self-registration creates canonical identity and role."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    user, ident, principal = otp_service.register_user_with_otp(
        challenge.id,
        otp_code,
        role_code=RoleCode.INDEPENDENT_SOCIAL_WORKER,
        scope_type=ScopeType.PLATFORM,
    )
    otp_service._session.commit()

    assert user.id == principal.user_id
    assert ident.is_verified is True
    assert ident.is_primary is True
    assert len(principal.grants) == 1
    assert principal.grants[0].role_code == RoleCode.INDEPENDENT_SOCIAL_WORKER
    assert principal.grants[0].scope.scope_type == ScopeType.PLATFORM


def test_independent_field_reporter_registration(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Independent Field Reporter self-registration succeeds at platform scope."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    user, _ident, principal = otp_service.register_user_with_otp(
        challenge.id,
        otp_code,
        role_code=RoleCode.FIELD_REPORTER,
        scope_type=ScopeType.PLATFORM,
    )
    otp_service._session.commit()

    assert user.id == principal.user_id
    assert principal.grants[0].role_code == RoleCode.FIELD_REPORTER


def test_multiple_independent_capabilities_coexist_under_one_identity(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """One human identity can hold both social worker and field reporter capabilities."""
    phone = "+919876543210"

    # Step 1: Register as Independent Social Worker
    c1, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()
    user1, _, _p1 = otp_service.register_user_with_otp(
        c1.id,
        mock_delivery_provider.last_otp,
        role_code=RoleCode.INDEPENDENT_SOCIAL_WORKER,
    )
    otp_service._session.commit()

    # Fast-forward cooldown
    c1.resend_cooldown_until = c1.created_at

    # Step 2: Register as Field Reporter using the SAME phone
    c2, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()
    user2, _, p2 = otp_service.register_user_with_otp(
        c2.id,
        mock_delivery_provider.last_otp,
        role_code=RoleCode.FIELD_REPORTER,
    )
    otp_service._session.commit()

    # Verifications: Canonical identity is preserved and NOT duplicated
    assert user1.id == user2.id
    assert p2.user_id == user1.id

    # The single identity now holds both roles
    roles = {g.role_code for g in p2.grants}
    assert RoleCode.INDEPENDENT_SOCIAL_WORKER in roles
    assert RoleCode.FIELD_REPORTER in roles


def test_client_cannot_self_assign_privileged_roles(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Clients cannot obtain administrative or privileged roles via OTP registration."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    otp_code = mock_delivery_provider.last_otp
    assert otp_code is not None

    with pytest.raises(PrivilegedRoleAssignmentForbiddenError):
        otp_service.register_user_with_otp(
            challenge.id,
            otp_code,
            role_code=RoleCode.PLATFORM_ADMIN,
        )

    with pytest.raises(PrivilegedRoleAssignmentForbiddenError):
        otp_service.register_user_with_otp(
            challenge.id,
            otp_code,
            role_code=RoleCode.NGO_OWNER,
        )


def test_independent_worker_invalid_scope_rejected(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Independent worker roles can only be granted at platform scope."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    with pytest.raises(ValueError, match="can only be registered at platform scope"):
        otp_service.register_user_with_otp(
            challenge.id,
            mock_delivery_provider.last_otp,
            role_code=RoleCode.INDEPENDENT_SOCIAL_WORKER,
            scope_type=ScopeType.ORGANIZATION,
        )
