"""Tests for WP5-B PasswordResetService (Stage 2D.2).

Validates:
- Enumeration-resistant password reset requests across known, unknown, and ineligible accounts.
- Cryptographic SHA-256 token hashing and expiry enforcement.
- Password policy validation on confirm.
- Revocation of outstanding reset tokens upon successful confirmation.
- Revocation of all user sessions via WP5-D SessionRevoker contract.
- Rejection of invalid, expired, and already-consumed reset tokens.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.contracts import (
    PasswordResetConfirmResult,
    PasswordResetRequestResult,
)
from app.auth.exceptions import (
    PasswordPolicyViolationError,
    TokenInvalidOrExpiredError,
)
from app.auth.models import PasswordResetToken, UserPasswordCredential
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.reset_service import PasswordResetService
from app.auth.security import PasswordHasher, hash_token
from app.database.base import Base
from app.identity import (
    AccountStatus,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)


class MockSessionRevoker:
    """Test double recording session revocation requests."""

    def __init__(self) -> None:
        self.revoked_calls: list[tuple[UUID, str, str | None]] = []

    def revoke_user_sessions(
        self,
        user_id: UUID,
        *,
        reason: str = "security_event",
        except_session_id: str | None = None,
    ) -> int:
        self.revoked_calls.append((user_id, reason, except_session_id))
        return 1


class MockNotificationDispatcher:
    """Test double capturing dispatched reset emails and raw tokens."""

    def __init__(self) -> None:
        self.sent_emails: list[dict[str, object]] = []

    def send_password_reset_email(
        self,
        *,
        user_id: UUID,
        email: str,
        raw_token: str,
        expires_at: datetime,
    ) -> bool:
        self.sent_emails.append(
            {
                "user_id": user_id,
                "email": email,
                "raw_token": raw_token,
                "expires_at": expires_at,
            }
        )
        return True


class MockAuditLogger:
    """Test double capturing security audit events."""

    def __init__(self) -> None:
        self.events: list[tuple[str, UUID | None, dict[str, object] | None]] = []

    def log_auth_event(
        self,
        event_name: str,
        *,
        user_id: UUID | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.events.append((event_name, user_id, details))


@pytest.fixture
def sqlite_engine() -> Generator[Engine]:
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session]:
    """Provide an isolated database session."""
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def reset_service_fixture(
    db_session: Session,
) -> tuple[PasswordResetService, MockSessionRevoker, MockNotificationDispatcher]:
    identity_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    token_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()
    revoker = MockSessionRevoker()
    dispatcher = MockNotificationDispatcher()
    audit = MockAuditLogger()

    svc = PasswordResetService(
        session=db_session,
        identity_service=identity_svc,
        password_repo=pwd_repo,
        reset_token_repo=token_repo,
        password_hasher=hasher,
        session_revoker=revoker,
        notification_dispatcher=dispatcher,
        audit_logger=audit,
    )
    return svc, revoker, dispatcher


def _create_user_with_role(
    db_session: Session,
    email: str = "admin@unitecare.org",
    role: RoleCode = RoleCode.PLATFORM_ADMIN,
    is_verified: bool = True,
    status: AccountStatus = AccountStatus.ACTIVE,
):
    id_svc = IdentityService(db_session)
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        status=status,
        is_verified=is_verified,
        is_primary=is_verified,
    )
    scope_type = (
        ScopeType.PLATFORM
        if role == RoleCode.PLATFORM_ADMIN
        else ScopeType.ORGANIZATION
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=scope_type,
        scope_id=None if scope_type == ScopeType.PLATFORM else uuid4(),
    )
    # Give initial credential
    pwd_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher()
    pwd_repo.create_password_credential(user.id, hasher.hash("OldPassword123!"))
    return user, ident


# ==============================================================================
# Request Password Reset Tests
# ==============================================================================


def test_request_reset_known_eligible_email(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    user, ident = _create_user_with_role(db_session, "user1@unitecare.org")

    res = svc.request_password_reset("user1@unitecare.org")
    assert isinstance(res, PasswordResetRequestResult)
    assert res.success is True

    # Notification sent with raw token
    assert len(dispatcher.sent_emails) == 1
    sent = dispatcher.sent_emails[0]
    assert sent["user_id"] == user.id
    raw_token = str(sent["raw_token"])

    # Token persisted as SHA-256 hash
    token_hash = hash_token(raw_token)
    token_rec = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one()
    assert token_rec.user_id == user.id
    assert token_rec.verified_identifier_id == ident.id
    assert token_rec.is_consumed is False


def test_request_reset_unknown_email_returns_generic_response(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    res = svc.request_password_reset("unknown@unitecare.org")
    assert res.success is True
    # Zero notifications dispatched and zero tokens created
    assert len(dispatcher.sent_emails) == 0
    tokens = db_session.execute(select(PasswordResetToken)).scalars().all()
    assert len(tokens) == 0


def test_request_reset_unverified_email_returns_generic_response(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    _create_user_with_role(db_session, "unverified@unitecare.org", is_verified=False)

    res = svc.request_password_reset("unverified@unitecare.org")
    assert res.success is True
    assert len(dispatcher.sent_emails) == 0


def test_request_reset_ineligible_role_returns_generic_response(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    # Volunteer is ineligible for password authentication
    _create_user_with_role(
        db_session, "volunteer@unitecare.org", role=RoleCode.VOLUNTEER
    )

    res = svc.request_password_reset("volunteer@unitecare.org")
    assert res.success is True
    assert len(dispatcher.sent_emails) == 0


def test_request_reset_suspended_account_returns_generic_response(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    _create_user_with_role(
        db_session, "suspended@unitecare.org", status=AccountStatus.SUSPENDED
    )

    res = svc.request_password_reset("suspended@unitecare.org")
    assert res.success is True
    assert len(dispatcher.sent_emails) == 0


# ==============================================================================
# Confirm Password Reset Tests
# ==============================================================================


def test_confirm_password_reset_success(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, revoker, dispatcher = reset_service_fixture
    user, _ = _create_user_with_role(db_session, "confirm@unitecare.org")

    svc.request_password_reset("confirm@unitecare.org")
    raw_token = str(dispatcher.sent_emails[0]["raw_token"])

    new_password = "BrandNewSecurePassword123!"
    confirm_res = svc.confirm_password_reset(raw_token, new_password)
    assert isinstance(confirm_res, PasswordResetConfirmResult)
    assert confirm_res.success is True

    # Token is consumed
    token_hash = hash_token(raw_token)
    tok = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one()
    assert tok.is_consumed is True

    # Credential updated and verifies with new password
    cred = db_session.execute(
        select(UserPasswordCredential).where(UserPasswordCredential.user_id == user.id)
    ).scalar_one()
    hasher = PasswordHasher()
    assert hasher.verify(cred.password_hash, new_password) is True

    # All user sessions revoked via WP5-D contract
    assert len(revoker.revoked_calls) == 1
    revoked_user_id, reason, except_sess = revoker.revoked_calls[0]
    assert revoked_user_id == user.id
    assert reason == "password_reset"
    assert except_sess is None


def test_confirm_password_reset_invalid_token_rejected(
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, _ = reset_service_fixture
    with pytest.raises(TokenInvalidOrExpiredError):
        svc.confirm_password_reset("nonexistent_raw_token", "ValidPassword123!")


def test_confirm_password_reset_expired_token_rejected(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    _create_user_with_role(db_session, "expired@unitecare.org")

    svc.request_password_reset("expired@unitecare.org")
    raw_token = str(dispatcher.sent_emails[0]["raw_token"])

    # Force expiration in DB
    token_hash = hash_token(raw_token)
    tok = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one()
    tok.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.flush()

    with pytest.raises(TokenInvalidOrExpiredError):
        svc.confirm_password_reset(raw_token, "ValidPassword123!")


def test_confirm_password_reset_reused_token_rejected(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    _create_user_with_role(db_session, "reuse@unitecare.org")

    svc.request_password_reset("reuse@unitecare.org")
    raw_token = str(dispatcher.sent_emails[0]["raw_token"])

    # First reset succeeds
    svc.confirm_password_reset(raw_token, "FirstNewPassword123!")

    # Second reset with same token fails
    with pytest.raises(TokenInvalidOrExpiredError):
        svc.confirm_password_reset(raw_token, "SecondNewPassword123!")


def test_confirm_password_reset_violating_password_policy_rejected(
    db_session: Session,
    reset_service_fixture: tuple[
        PasswordResetService, MockSessionRevoker, MockNotificationDispatcher
    ],
) -> None:
    svc, _, dispatcher = reset_service_fixture
    _create_user_with_role(db_session, "policy@unitecare.org")

    svc.request_password_reset("policy@unitecare.org")
    raw_token = str(dispatcher.sent_emails[0]["raw_token"])

    # Less than 12 characters
    with pytest.raises(PasswordPolicyViolationError):
        svc.confirm_password_reset(raw_token, "short123")
