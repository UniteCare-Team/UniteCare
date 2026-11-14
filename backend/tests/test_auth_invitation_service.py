"""Tests for WP5-B InvitationPasswordService (Stage 2F).

Validates:
- Redeeming NGO Administrator invitation tokens.
- Initializing password credentials.
- Promoting unverified email identifiers to verified via WP5-A IdentityService.
- Rejection of invalid, expired, or reused invitations.
- Prevention of duplicate credential creation.
- Password policy validation.
- Atomicity under failure.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.contracts import (
    InvitationSetupResult,
    InvitationTokenData,
)
from app.auth.exceptions import (
    DuplicateCredentialError,
    InvitationError,
    PasswordPolicyViolationError,
)
from app.auth.invitation_service import InvitationPasswordService
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import PasswordHasher, hash_token
from app.database.base import Base
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
    UserIdentifier,
)


class MockInvitationValidator:
    """Test double implementing WP6 InvitationValidator contract."""

    def __init__(self) -> None:
        self.tokens: dict[str, InvitationTokenData] = {}
        self.consumed: set[str] = set()

    def validate_invitation(self, raw_token: str) -> InvitationTokenData | None:
        if raw_token in self.consumed:
            return None
        return self.tokens.get(raw_token)

    def consume_invitation(self, raw_token: str) -> bool:
        if raw_token in self.consumed or raw_token not in self.tokens:
            return False
        self.consumed.add(raw_token)
        return True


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


def _setup_invited_user_and_identifier(
    db_session: Session,
    email: str = "invited_admin@unitecare.org",
    ident_type: IdentifierType = IdentifierType.EMAIL,
):
    id_svc = IdentityService(db_session)
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=ident_type,
        raw_identifier=email,
        is_verified=False,
        is_primary=False,
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=uuid4(),
    )
    return user, ident


def test_invitation_setup_success_with_db_token(db_session: Session) -> None:
    """Redeeming an invitation stored in DB creates credential, verifies email, and consumes token."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "invitee1@unitecare.org"
    )
    assert ident.is_verified is False

    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "raw_invite_token_123"
    tok = reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )
    assert tok.is_consumed is False

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    new_pwd = "InitialSecurePassword123!"
    res = svc.setup_invited_password(raw_token, new_pwd)
    assert isinstance(res, InvitationSetupResult)
    assert res.success is True
    assert res.user_id == user.id

    # Credential created
    cred = pwd_repo.get_password_credential(user.id)
    assert cred is not None
    assert hasher.verify(cred.password_hash, new_pwd) is True

    # Identifier is now verified!
    refreshed_ident = db_session.execute(
        select(UserIdentifier).where(UserIdentifier.id == ident.id)
    ).scalar_one()
    assert refreshed_ident.is_verified is True

    # Token is consumed
    db_session.refresh(tok)
    assert tok.is_consumed is True


def test_invitation_setup_success_with_injected_validator(db_session: Session) -> None:
    """Redeeming an invitation via injected WP6 validator."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "invitee2@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher()

    validator = MockInvitationValidator()
    raw_token = "wp6_contract_token_abc"
    validator.tokens[raw_token] = InvitationTokenData(
        user_id=user.id,
        identifier_id=ident.id,
        email="invitee2@unitecare.org",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        invitation_validator=validator,
    )

    res = svc.setup_invited_password(raw_token, "InitialSecurePassword123!")
    assert res.success is True
    assert raw_token in validator.consumed


def test_invitation_setup_duplicate_credential_rejected(db_session: Session) -> None:
    """Cannot initialize password if user already possesses a password credential."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "existing@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    # Pre-create credential
    pwd_repo.create_password_credential(user.id, hasher.hash("ExistingPassword123!"))

    raw_token = "invite_existing_cred"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(DuplicateCredentialError):
        svc.setup_invited_password(raw_token, "InitialSecurePassword123!")


def test_invitation_setup_invalid_password_policy_rejected(db_session: Session) -> None:
    """Short password (<12 chars) rejected by policy."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "short_pwd@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_short_pwd"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(PasswordPolicyViolationError):
        svc.setup_invited_password(raw_token, "short123")


def test_invitation_setup_expired_token_rejected(db_session: Session) -> None:
    """Expired invitation token cannot be redeemed."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "expired_inv@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_expired"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) - timedelta(hours=1),
        token_type="invitation",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(InvitationError):
        svc.setup_invited_password(raw_token, "ValidPassword123!")


def test_invitation_setup_fails_closed_in_production_without_validator(
    db_session: Session,
) -> None:
    """In production, invitation setup must fail closed when authoritative WP6 validator is absent."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "prod_inv@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_prod_missing_validator"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )

    prod_settings = MagicMock()
    prod_settings.is_production = True
    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
        invitation_validator=None,
        settings=prod_settings,
    )

    with pytest.raises(
        InvitationError, match="Authoritative WP6 invitation service is not configured"
    ):
        svc.setup_invited_password(raw_token, "ValidPassword123!")


def test_invitation_setup_invalid_token_rejected(db_session: Session) -> None:
    """Non-existent invitation token is rejected."""
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(InvitationError, match="not found"):
        svc.setup_invited_password("completely_nonexistent_token", "ValidPassword123!")


def test_invitation_setup_already_consumed_rejected(db_session: Session) -> None:
    """Already consumed token cannot be redeemed a second time."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "consumed_inv@unitecare.org"
    )
    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_already_consumed"
    tok = reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )
    reset_repo.consume_token(tok)
    db_session.flush()

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(InvitationError, match="already been consumed"):
        svc.setup_invited_password(raw_token, "ValidPassword123!")


def test_invitation_setup_wrong_user_identifier_rejected(db_session: Session) -> None:
    """Rejects invitation where identifier does not belong to the invited user."""
    user1, _ident1 = _setup_invited_user_and_identifier(
        db_session, "user1@unitecare.org"
    )
    _user2, ident2 = _setup_invited_user_and_identifier(
        db_session, "user2@unitecare.org"
    )

    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    # Token points to user1, but identifier id of user2
    raw_token = "invite_mismatched_user"
    reset_repo.create_token(
        user_id=user1.id,
        verified_identifier_id=ident2.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(InvitationError, match="does not belong to the target user"):
        svc.setup_invited_password(raw_token, "ValidPassword123!")


def test_invitation_setup_wrong_identifier_type_rejected(db_session: Session) -> None:
    """Rejects invitation when identifier is PHONE instead of EMAIL."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "+919876543210", ident_type=IdentifierType.PHONE
    )

    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_phone_type"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    with pytest.raises(InvitationError, match="associated with an email identifier"):
        svc.setup_invited_password(raw_token, "ValidPassword123!")


def test_invitation_setup_transaction_rollback_on_failure(db_session: Session) -> None:
    """If credential initialization fails, the caller's rollback leaves database uncorrupted."""
    user, ident = _setup_invited_user_and_identifier(
        db_session, "rollback_test@unitecare.org"
    )

    id_svc = IdentityService(db_session)
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    raw_token = "invite_rollback"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )
    db_session.commit()

    svc = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
    )

    # Attempt with invalid password policy (<12 chars)
    with pytest.raises(PasswordPolicyViolationError):
        svc.setup_invited_password(raw_token, "short")

    db_session.rollback()

    # Verify no credential was created and token remains unconsumed
    assert pwd_repo.get_password_credential(user.id) is None
    refreshed_tok = reset_repo.get_by_hash(hash_token(raw_token))
    assert refreshed_tok is not None
    assert refreshed_tok.is_consumed is False
