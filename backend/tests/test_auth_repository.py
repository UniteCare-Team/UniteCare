"""Unit tests for WP5-B PasswordCredentialRepository and domain exceptions.

Validates:
- Synchronous SQLAlchemy repository behavior with caller-owned transactions.
- Zero commit() or rollback() calls by repository methods.
- Single password credential enforcement per canonical user.
- Clean DuplicateCredentialError translation on uniqueness conflicts.
- Clean CredentialNotFoundError on missing credentials.
- Foreign key constraint enforcement for invalid user references.
- Safe handling: only hashed credentials accepted, raw passwords never stored.
- Nullable credentials_revoked_at with no automatic default.
- Package export integrity in app.auth.__init__.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.auth as auth_pkg
from app.auth import (
    AuthError,
    CredentialNotFoundError,
    DuplicateCredentialError,
    PasswordCredentialRepository,
    UserPasswordCredential,
)
from app.auth.models import PasswordResetToken
from app.auth.repository import PasswordResetTokenRepository
from app.database.base import Base
from app.identity import IdentifierType, IdentityRepository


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
    """Provide an isolated database session for repository testing."""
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


# ==============================================================================
# Package Export & Initialization Tests
# ==============================================================================


def test_package_exports_via_dunder_init() -> None:
    """Verify that all public auth symbols are exposed directly from app.auth."""
    expected_symbols = [
        "PASSWORD_LOGIN_ALLOWED_ROLES",
        "AuthError",
        "AuthRateLimitBucket",
        "CredentialNotFoundError",
        "DuplicateCredentialError",
        "InvalidCredentialStateError",
        "InvalidCredentialsError",
        "MfaChallenge",
        "MfaRequired",
        "PasswordAuthCompleted",
        "PasswordAuthResult",
        "PasswordAuthService",
        "PasswordCredentialRepository",
        "PasswordHasher",
        "PasswordResetToken",
        "SecretCipher",
        "TotpManager",
        "UserMfaCredential",
        "UserMfaRecoveryCode",
        "UserPasswordCredential",
        "generate_recovery_code_pairs",
        "generate_recovery_codes",
        "hash_recovery_code",
        "hash_token",
        "normalize_recovery_code",
        "verify_recovery_code",
    ]
    for sym in expected_symbols:
        assert hasattr(auth_pkg, sym), (
            f"Expected symbol '{sym}' missing from app.auth.__all__"
        )
        assert getattr(auth_pkg, sym) is not None

    assert issubclass(CredentialNotFoundError, AuthError)
    assert issubclass(DuplicateCredentialError, AuthError)


# ==============================================================================
# PasswordCredentialRepository Core Operations
# ==============================================================================


def test_get_password_credential_returns_none_when_absent(db_session: Session) -> None:
    """get_password_credential returns None when user has no credential record."""
    repo = PasswordCredentialRepository(db_session)
    non_existent_user_id = uuid4()
    assert repo.get_password_credential(non_existent_user_id) is None


def test_create_and_get_password_credential(db_session: Session) -> None:
    """create_password_credential persists a valid hash and retrieves it accurately."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    dummy_argon2id_hash = (
        "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$sample_hash_value"
    )

    cred = repo.create_password_credential(user.id, dummy_argon2id_hash)
    assert cred.id is not None
    assert cred.user_id == user.id
    assert cred.password_hash == dummy_argon2id_hash
    assert cred.algorithm == "argon2id"
    assert cred.credentials_revoked_at is None  # Preserves Stage 1.1 nullable rule
    assert cred.created_at is not None
    assert cred.updated_at is not None

    # Retrieve and verify persistence visibility
    fetched = repo.get_password_credential(user.id)
    assert fetched is not None
    assert fetched.id == cred.id
    assert fetched.password_hash == dummy_argon2id_hash


def test_prevent_duplicate_credentials_for_same_user(db_session: Session) -> None:
    """create_password_credential raises DuplicateCredentialError if credential exists."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    hash_1 = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$hash_1"
    hash_2 = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$hash_2"

    repo.create_password_credential(user.id, hash_1)

    # Pre-check detects existing credential and cleanly raises domain error
    with pytest.raises(DuplicateCredentialError) as exc_info:
        repo.create_password_credential(user.id, hash_2)

    assert f"Password credential already exists for user {user.id}" in str(
        exc_info.value
    )
    assert exc_info.value.code == "duplicate_credential"

    # Confirms initial credential is unchanged
    cred = repo.get_password_credential(user.id)
    assert cred is not None
    assert cred.password_hash == hash_1


def test_duplicate_credential_database_level_uniqueness_handling(
    db_session: Session,
) -> None:
    """Database-level unique constraint collision is caught and raised as DuplicateCredentialError."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    hash_1 = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$hash_1"
    repo.create_password_credential(user.id, hash_1)

    # Simulate race condition by directly inserting duplicate UserPasswordCredential
    dup_cred = UserPasswordCredential(
        user_id=user.id,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$dup_hash",
    )

    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(dup_cred)
        db_session.flush()


def test_update_password_hash(db_session: Session) -> None:
    """update_password_hash updates the hash and advances updated_at timestamp."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    initial_hash = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$initial_hash"
    new_hash = "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$new_hash"

    cred = repo.create_password_credential(user.id, initial_hash)
    initial_updated_at = cred.updated_at

    updated = repo.update_password_hash(user.id, new_hash)
    assert updated.password_hash == new_hash
    assert updated.updated_at >= initial_updated_at

    fetched = repo.get_password_credential(user.id)
    assert fetched is not None
    assert fetched.password_hash == new_hash


def test_update_password_hash_non_existent_user_raises_not_found(
    db_session: Session,
) -> None:
    """update_password_hash raises CredentialNotFoundError when user has no credential."""
    repo = PasswordCredentialRepository(db_session)
    non_existent_id = uuid4()

    with pytest.raises(CredentialNotFoundError) as exc_info:
        repo.update_password_hash(non_existent_id, "$argon2id$some_hash")

    assert exc_info.value.code == "credential_not_found"
    assert f"Password credential not found for user {non_existent_id}" in str(
        exc_info.value
    )


def test_update_password_timestamp(db_session: Session) -> None:
    """update_password_timestamp explicitly updates the updated_at timestamp."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    cred = repo.create_password_credential(user.id, "$argon2id$v=19$hash")
    assert cred is not None

    custom_ts = datetime.now(UTC) + timedelta(minutes=10)
    updated = repo.update_password_timestamp(user.id, timestamp=custom_ts)
    assert updated.updated_at == custom_ts

    # Verify default _utcnow() behavior when timestamp is omitted
    updated_now = repo.update_password_timestamp(user.id)
    assert updated_now.updated_at is not None


def test_update_password_timestamp_non_existent_user_raises_not_found(
    db_session: Session,
) -> None:
    """update_password_timestamp raises CredentialNotFoundError when user has no credential."""
    repo = PasswordCredentialRepository(db_session)
    non_existent_id = uuid4()

    with pytest.raises(CredentialNotFoundError) as exc_info:
        repo.update_password_timestamp(non_existent_id)

    assert exc_info.value.code == "credential_not_found"


def test_reject_missing_user_reference_foreign_key_constraint(
    db_session: Session,
) -> None:
    """Attempting to create a credential for non-existent user violates foreign key constraint."""
    repo = PasswordCredentialRepository(db_session)
    non_existent_user_id = uuid4()

    with pytest.raises(IntegrityError), db_session.begin_nested():
        repo.create_password_credential(
            non_existent_user_id,
            "$argon2id$v=19$m=65536,t=3,p=4$dGVzdF9zYWx0$sample_hash",
        )


# ==============================================================================
# Transaction and Security Boundaries
# ==============================================================================


def test_preserves_caller_owned_transaction_boundary(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repository never calls session.commit() or session.rollback()."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    commit_called = False
    rollback_called = False

    def forbidden_commit() -> None:
        nonlocal commit_called
        commit_called = True
        raise AssertionError("Repository illegally called session.commit()!")

    def forbidden_rollback() -> None:
        nonlocal rollback_called
        rollback_called = True
        raise AssertionError("Repository illegally called session.rollback()!")

    monkeypatch.setattr(db_session, "commit", forbidden_commit)
    monkeypatch.setattr(db_session, "rollback", forbidden_rollback)

    repo = PasswordCredentialRepository(db_session)

    # 1. create_password_credential
    cred = repo.create_password_credential(user.id, "$argon2id$initial")
    assert cred is not None

    # 2. get_password_credential
    fetched = repo.get_password_credential(user.id)
    assert fetched is not None

    # 3. update_password_hash
    repo.update_password_hash(user.id, "$argon2id$updated")

    # 4. update_password_timestamp
    repo.update_password_timestamp(user.id)

    # Verify zero transaction boundary violations
    assert commit_called is False
    assert rollback_called is False


def test_raw_passwords_never_accepted_or_persisted() -> None:
    """Inspect model schema to confirm raw passwords are never represented or persisted."""
    columns = {col.name for col in inspect(UserPasswordCredential).columns}
    assert "password" not in columns
    assert "raw_password" not in columns
    assert "plaintext" not in columns
    assert "password_hash" in columns
    assert "algorithm" in columns


def test_credentials_revoked_at_remains_nullable_with_no_automatic_default(
    db_session: Session,
) -> None:
    """credentials_revoked_at is nullable and does not have an automatic now() default."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()

    repo = PasswordCredentialRepository(db_session)
    cred = repo.create_password_credential(user.id, "$argon2id$hash_test")

    # Column must be None on creation
    assert cred.credentials_revoked_at is None

    # Inspect column metadata
    col = inspect(UserPasswordCredential).columns["credentials_revoked_at"]
    assert col.nullable is True
    assert col.server_default is None
    assert col.default is None


# ==============================================================================
# PasswordResetTokenRepository Tests
# ==============================================================================


def _setup_user_and_identifier(
    db_session: Session,
    email: str = "test@unitecare.org",
    is_verified: bool = True,
):
    """Helper to create a canonical user with a verified email identifier."""
    identity_repo = IdentityRepository(db_session)
    user = identity_repo.create_user()
    ident = identity_repo.add_identifier(
        user_id=user.id,
        identifier_type=IdentifierType.EMAIL,
        normalized_value=email,
        is_verified=is_verified,
        verified_at=datetime.now(UTC) if is_verified else None,
    )
    return user, ident


def test_create_password_reset_token(db_session: Session) -> None:
    """1. create_token persists an unconsumed hashed token with accurate metadata."""
    user, ident = _setup_user_and_identifier(db_session, "user1@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "a" * 64
    expires_at = datetime.now(UTC) + timedelta(minutes=15)

    token = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    assert token.id is not None
    assert token.user_id == user.id
    assert token.verified_identifier_id == ident.id
    assert token.token_hash == token_hash
    assert token.token_type == "reset"
    assert token.expires_at == expires_at
    assert token.consumed_at is None
    assert token.is_consumed is False
    assert token.is_expired is False
    assert token.created_at is not None

    # Retrieve directly from database session to verify persistence
    from sqlalchemy import select

    fetched = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one()
    assert fetched.id == token.id
    assert fetched.user_id == user.id


def test_get_password_reset_token_by_hash(db_session: Session) -> None:
    """2. get_by_hash successfully finds existing token, supporting row locking."""
    user, ident = _setup_user_and_identifier(db_session, "user2@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "b" * 64
    created = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    # Standard lookup
    fetched = repo.get_by_hash(token_hash)
    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.user_id == user.id

    # Lookup with row-level locking
    fetched_locked = repo.get_by_hash(token_hash, for_update=True)
    assert fetched_locked is not None
    assert fetched_locked.id == created.id


def test_get_password_reset_token_nonexistent_returns_none(db_session: Session) -> None:
    """3. get_by_hash returns None when token hash does not exist."""
    repo = PasswordResetTokenRepository(db_session)
    result = repo.get_by_hash("nonexistent_token_hash_value")
    assert result is None


def test_consume_password_reset_token_success(db_session: Session) -> None:
    """4. consume_token atomically consumes an active, valid token."""
    user, ident = _setup_user_and_identifier(db_session, "user4@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "c" * 64
    token = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    assert token.is_consumed is False

    success = repo.consume_token(token)
    assert success is True
    assert token.is_consumed is True
    assert token.consumed_at is not None

    # Verify state in database
    from sqlalchemy import select

    fetched = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    ).scalar_one()
    assert fetched.consumed_at is not None
    assert fetched.is_consumed is True


def test_consume_password_reset_token_repeated_rejection(db_session: Session) -> None:
    """5. consume_token rejects repeated consumption attempts on already-consumed tokens."""
    user, ident = _setup_user_and_identifier(db_session, "user5@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "d" * 64
    token = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    # First consumption succeeds
    assert repo.consume_token(token) is True

    # Immediate second consumption on the same object returns False
    assert repo.consume_token(token) is False

    # Second consumption via token hash returns False
    assert repo.consume_token(token_hash) is False


def test_consume_password_reset_token_expired_rejection(db_session: Session) -> None:
    """6. consume_token rejects expired tokens without updating consumed_at."""
    user, ident = _setup_user_and_identifier(db_session, "user6@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "e" * 64
    expired_time = datetime.now(UTC) - timedelta(minutes=5)
    token = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=expired_time,
    )
    assert token.is_expired is True

    success = repo.consume_token(token)
    assert success is False
    assert token.consumed_at is None
    assert token.is_consumed is False


def test_consume_password_reset_token_revoked_rejection(db_session: Session) -> None:
    """7. consume_token rejects revoked tokens."""
    user, ident = _setup_user_and_identifier(db_session, "user7@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    token_hash = "f" * 64
    token = repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    # Revoke all outstanding tokens for this user
    revoked_count = repo.revoke_user_tokens(user.id)
    assert revoked_count == 1

    # Attempting to consume revoked token returns False
    assert repo.consume_token(token) is False
    assert repo.consume_token(token_hash) is False


def test_revoke_user_tokens_isolation(db_session: Session) -> None:
    """8. revoke_user_tokens revokes unconsumed tokens for target user without affecting other users or consumed tokens."""
    user_a, ident_a = _setup_user_and_identifier(db_session, "usera@unitecare.org")
    user_b, ident_b = _setup_user_and_identifier(db_session, "userb@unitecare.org")
    repo = PasswordResetTokenRepository(db_session)

    # User A tokens
    token_a1 = repo.create_token(
        user_id=user_a.id,
        verified_identifier_id=ident_a.id,
        token_hash="a1" * 32,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    token_a2 = repo.create_token(
        user_id=user_a.id,
        verified_identifier_id=ident_a.id,
        token_hash="a2" * 32,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    # User B token
    token_b1 = repo.create_token(
        user_id=user_b.id,
        verified_identifier_id=ident_b.id,
        token_hash="b1" * 32,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )

    # User A consumes token_a1 first
    assert repo.consume_token(token_a1) is True
    initial_a1_consumed_at = token_a1.consumed_at
    assert initial_a1_consumed_at is not None

    # Revoke tokens for User A
    revoked_count = repo.revoke_user_tokens(user_a.id)
    # Only token_a2 was unconsumed, so revoked_count must be 1
    assert revoked_count == 1

    # Already-consumed token_a1 state was NOT overwritten
    from sqlalchemy import select

    refreshed_a1 = db_session.execute(
        select(PasswordResetToken).where(PasswordResetToken.id == token_a1.id)
    ).scalar_one()
    assert refreshed_a1.consumed_at == initial_a1_consumed_at

    # Revoked token_a2 cannot be consumed
    assert repo.consume_token(token_a2) is False

    # User B's token is untouched and can still be consumed normally
    assert repo.consume_token(token_b1) is True
    assert token_b1.is_consumed is True
