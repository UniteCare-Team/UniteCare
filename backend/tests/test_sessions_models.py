"""Unit tests for UserSession ORM model definitions and representations."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.identity.models  # noqa: F401
from app.database.base import Base
from app.sessions.models import UserSession


@pytest.fixture
def db_session() -> Session:
    """Provide an isolated in-memory SQLite session with all metadata registered."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_user_session_active_and_expiry_properties(db_session: Session) -> None:
    """Verify is_active, is_expired, and is_revoked computed properties."""
    now = datetime.now(UTC)
    session_record = UserSession(
        user_id=uuid4(),
        token_hash="a" * 64,
        client_type="web",
        original_auth_method="password",
        assurance_level="aal1",
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        authenticated_at=now,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=24),
        absolute_expires_at=now + timedelta(days=7),
    )

    assert session_record.is_active is True
    assert session_record.is_expired is False
    assert session_record.is_revoked is False
    assert "token_hash" not in repr(session_record)
    assert "a" * 64 not in repr(session_record)

    # Expiration test
    session_record.expires_at = now - timedelta(seconds=1)
    assert session_record.is_active is False
    assert session_record.is_expired is True

    # Revocation test
    session_record.expires_at = now + timedelta(hours=1)
    session_record.revoked_at = now
    assert session_record.is_active is False
    assert session_record.is_revoked is True
