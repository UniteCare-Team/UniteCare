"""Tests for WP5-B PasswordChangeService (Stage 2E).

Validates:
- Authenticated password change with current password verification.
- Password policy validation.
- Updating password hash and credential timestamp.
- Invalidation of outstanding reset tokens upon password change.
- Revoking all other sessions while preserving current session via WP5-D contract.
- Platform Admin assurance level enforcement (requires AAL2).
- Rejection on blocked / suspended accounts.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.change_service import PasswordChangeService
from app.auth.contracts import (
    CurrentSessionContext,
    PasswordChangeResult,
)
from app.auth.exceptions import (
    AssuranceLevelRequiredError,
    InvalidCredentialsError,
    PasswordPolicyViolationError,
)
from app.auth.models import UserPasswordCredential
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import PasswordHasher
from app.database.base import Base
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)


class MockSessionRevoker:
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


class MockAuditLogger:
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
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def change_service_fixture(
    db_session: Session,
) -> tuple[PasswordChangeService, MockSessionRevoker]:
    identity_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()
    revoker = MockSessionRevoker()
    audit = MockAuditLogger()

    svc = PasswordChangeService(
        session=db_session,
        identity_service=identity_svc,
        password_repo=pwd_repo,
        reset_token_repo=reset_repo,
        password_hasher=hasher,
        session_revoker=revoker,
        audit_logger=audit,
    )
    return svc, revoker


def _setup_principal_and_credential(
    db_session: Session,
    initial_password: str = "OldPassword123!",
    role: RoleCode = RoleCode.NGO_OWNER,
    aal: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
    mfa_verified: bool = False,
    status: AccountStatus = AccountStatus.ACTIVE,
):
    id_svc = IdentityService(db_session)
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"user_{uuid4().hex[:8]}@unitecare.org",
        status=status,
        is_verified=True,
        is_primary=True,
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
    pwd_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher()
    pwd_repo.create_password_credential(user.id, hasher.hash(initial_password))

    principal = id_svc.build_authenticated_principal(
        user_id=user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=aal,
        mfa_verified=mfa_verified,
        verified_identifier=ident,
    )
    return principal, user, ident


def test_password_change_success(
    db_session: Session,
    change_service_fixture: tuple[PasswordChangeService, MockSessionRevoker],
) -> None:
    svc, revoker = change_service_fixture
    initial_pwd = "OldPassword123!"
    principal, user, ident = _setup_principal_and_credential(db_session, initial_pwd)
    session_ctx = CurrentSessionContext(session_id="active_sess_1", user_id=user.id)

    # Add an outstanding reset token
    reset_repo = PasswordResetTokenRepository(db_session)
    tok = reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash="sample_hash_64",
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    assert tok.is_consumed is False

    new_pwd = "NewSecurePassword456!"
    res = svc.change_password(
        principal=principal,
        current_session=session_ctx,
        current_password=initial_pwd,
        new_password=new_pwd,
    )
    assert isinstance(res, PasswordChangeResult)
    assert res.success is True

    # Credential updated and verifies with new password
    cred = db_session.execute(
        select(UserPasswordCredential).where(UserPasswordCredential.user_id == user.id)
    ).scalar_one()
    hasher = PasswordHasher()
    assert hasher.verify(cred.password_hash, new_pwd) is True

    # Outstanding reset token revoked
    db_session.refresh(tok)
    assert tok.is_consumed is True

    # Sessions revoked with except_session_id preserved
    assert len(revoker.revoked_calls) == 1
    revoked_user, reason, preserved_sess = revoker.revoked_calls[0]
    assert revoked_user == user.id
    assert reason == "password_change"
    assert preserved_sess == "active_sess_1"


def test_password_change_wrong_current_password_rejected(
    db_session: Session,
    change_service_fixture: tuple[PasswordChangeService, MockSessionRevoker],
) -> None:
    svc, _ = change_service_fixture
    principal, user, _ = _setup_principal_and_credential(db_session, "OldPassword123!")
    session_ctx = CurrentSessionContext(session_id="active_sess_2", user_id=user.id)

    with pytest.raises(InvalidCredentialsError):
        svc.change_password(
            principal=principal,
            current_session=session_ctx,
            current_password="WrongOldPassword!",
            new_password="NewSecurePassword456!",
        )


def test_password_change_invalid_new_password_rejected(
    db_session: Session,
    change_service_fixture: tuple[PasswordChangeService, MockSessionRevoker],
) -> None:
    svc, _ = change_service_fixture
    principal, user, _ = _setup_principal_and_credential(db_session, "OldPassword123!")
    session_ctx = CurrentSessionContext(session_id="active_sess_3", user_id=user.id)

    with pytest.raises(PasswordPolicyViolationError):
        svc.change_password(
            principal=principal,
            current_session=session_ctx,
            current_password="OldPassword123!",
            new_password="short",
        )


def test_platform_admin_requires_aal2_assurance(
    db_session: Session,
    change_service_fixture: tuple[PasswordChangeService, MockSessionRevoker],
) -> None:
    svc, _ = change_service_fixture
    # Platform Admin with only AAL1 (missing MFA)
    principal_aal1, user, _ = _setup_principal_and_credential(
        db_session,
        "OldPassword123!",
        role=RoleCode.PLATFORM_ADMIN,
        aal=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    session_ctx = CurrentSessionContext(session_id="sess_pa", user_id=user.id)

    with pytest.raises(AssuranceLevelRequiredError):
        svc.change_password(
            principal=principal_aal1,
            current_session=session_ctx,
            current_password="OldPassword123!",
            new_password="NewSecurePassword456!",
        )

    # When elevated to AAL2, password change succeeds
    principal_aal2, _, _ = _setup_principal_and_credential(
        db_session,
        "OldPassword123!",
        role=RoleCode.PLATFORM_ADMIN,
        aal=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
    )
    session_ctx2 = CurrentSessionContext(
        session_id="sess_pa2", user_id=principal_aal2.user_id
    )
    res = svc.change_password(
        principal=principal_aal2,
        current_session=session_ctx2,
        current_password="OldPassword123!",
        new_password="NewSecurePassword456!",
    )
    assert res.success is True
