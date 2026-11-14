"""Unit tests for SessionRepository operations and transaction ownership."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.identity.models  # noqa: F401
from app.database.base import Base
from app.identity import IdentifierType, IdentityService
from app.sessions.repository import SessionRepository


@pytest.fixture
def db_session() -> Session:
    """Isolated SQLite test session."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_session_repository_crud_and_revocation(db_session: Session) -> None:
    """Verify repository CRUD, touch, and selective revocation."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "repo.test@example.com",
        is_verified=True,
    )
    db_session.flush()

    repo = SessionRepository(db_session)
    now = datetime.now(UTC)
    token_hash1 = "1" * 64
    token_hash2 = "2" * 64

    # Create session 1
    sess1 = repo.create(
        user_id=user.id,
        token_hash=token_hash1,
        client_type="web",
        original_auth_method="password",
        assurance_level="aal1",
        mfa_verified=False,
        verified_identifier_id=identifier.id,
        authenticated_at=now,
        expires_at=now + timedelta(hours=24),
        absolute_expires_at=now + timedelta(days=7),
    )
    assert sess1.id is not None
    assert repo.get_by_id(sess1.id) == sess1
    assert repo.get_by_token_hash(token_hash1) == sess1

    # Create session 2 for same user
    repo.create(
        user_id=user.id,
        token_hash=token_hash2,
        client_type="android",
        original_auth_method="password",
        assurance_level="aal1",
        mfa_verified=False,
        verified_identifier_id=identifier.id,
        authenticated_at=now,
        expires_at=now + timedelta(days=30),
        absolute_expires_at=now + timedelta(days=90),
    )

    active = repo.list_active_for_user(user.id)
    assert len(active) == 2

    # Touch session 1
    original_last_seen = sess1.last_seen_at
    repo.touch(sess1, idle_duration=timedelta(hours=48))
    assert sess1.last_seen_at >= original_last_seen

    # Revoke single session
    repo.revoke(sess1, reason="manual_test")
    assert sess1.is_revoked is True
    assert sess1.revocation_reason == "manual_test"
    assert len(repo.list_active_for_user(user.id)) == 1

    # Revoke all for user (excluding nothing)
    count = repo.revoke_all_for_user(user.id, reason="logout_all")
    assert count == 1  # sess2 was revoked; sess1 was already revoked
    assert len(repo.list_active_for_user(user.id)) == 0


def test_session_repository_never_commits(db_session: Session) -> None:
    """Verify repository methods flush but never commit the database transaction."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "commit.test@example.com",
        is_verified=True,
    )
    db_session.flush()

    repo = SessionRepository(db_session)
    now = datetime.now(UTC)
    sess = repo.create(
        user_id=user.id,
        token_hash="c" * 64,
        client_type="web",
        original_auth_method="password",
        assurance_level="aal1",
        mfa_verified=False,
        verified_identifier_id=identifier.id,
        authenticated_at=now,
        expires_at=now + timedelta(hours=24),
        absolute_expires_at=now + timedelta(days=7),
    )
    assert sess.id is not None

    # Rollback removes the uncommitted record
    db_session.rollback()
    assert repo.get_by_id(sess.id) is None
