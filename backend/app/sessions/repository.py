"""Session repository following caller-owned transaction conventions."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from app.sessions.models import UserSession


def _utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


class SessionRepository:
    """Synchronous SQLAlchemy repository managing UserSession entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, session_id: UUID) -> UserSession | None:
        """Fetch a session record by its primary key UUID."""
        return self._session.get(UserSession, session_id)

    def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        """Fetch a session record by its SHA-256 token digest."""
        stmt = select(UserSession).where(UserSession.token_hash == token_hash)
        return self._session.scalars(stmt).first()

    def create(
        self,
        *,
        user_id: UUID,
        token_hash: str,
        client_type: str,
        original_auth_method: str,
        assurance_level: str,
        mfa_verified: bool,
        verified_identifier_id: UUID,
        authenticated_at: datetime,
        expires_at: datetime,
        absolute_expires_at: datetime,
        active_scope_type: str | None = None,
        active_scope_id: UUID | None = None,
        active_scope_jurisdiction_code: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> UserSession:
        """Create and flush a new UserSession record."""
        session_record = UserSession(
            user_id=user_id,
            token_hash=token_hash,
            client_type=client_type,
            original_auth_method=original_auth_method,
            assurance_level=assurance_level,
            mfa_verified=mfa_verified,
            verified_identifier_id=verified_identifier_id,
            authenticated_at=authenticated_at,
            expires_at=expires_at,
            absolute_expires_at=absolute_expires_at,
            active_scope_type=active_scope_type,
            active_scope_id=active_scope_id,
            active_scope_jurisdiction_code=active_scope_jurisdiction_code,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self._session.add(session_record)
        self._session.flush()
        return session_record

    def touch(
        self,
        session_record: UserSession,
        *,
        idle_duration: timedelta,
    ) -> None:
        """Update last_seen_at and extend expires_at up to absolute_expires_at."""
        now = _utcnow()
        new_expiry = min(now + idle_duration, session_record.absolute_expires_at)
        session_record.last_seen_at = now
        session_record.expires_at = new_expiry
        self._session.flush()

    def revoke(
        self,
        session_record: UserSession,
        *,
        reason: str,
        revoked_by_user_id: UUID | None = None,
    ) -> None:
        """Mark a single session as revoked."""
        session_record.revoked_at = _utcnow()
        session_record.revocation_reason = reason
        session_record.revoked_by_user_id = revoked_by_user_id
        self._session.flush()

    def revoke_all_for_user(
        self,
        user_id: UUID,
        *,
        reason: str,
        revoked_by_user_id: UUID | None = None,
        except_session_id: UUID | None = None,
    ) -> int:
        """Revoke all active sessions for a user, optionally excluding a specific session."""
        now = _utcnow()
        conditions = [
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        ]
        if except_session_id is not None:
            conditions.append(UserSession.id != except_session_id)

        stmt = (
            update(UserSession)
            .where(and_(*conditions))
            .values(
                revoked_at=now,
                revocation_reason=reason,
                revoked_by_user_id=revoked_by_user_id,
            )
        )
        result = self._session.execute(stmt)
        self._session.flush()
        return int(result.rowcount)

    def list_active_for_user(self, user_id: UUID) -> list[UserSession]:
        """Return all active, non-expired sessions for a user."""
        now = _utcnow()
        stmt = (
            select(UserSession)
            .where(
                and_(
                    UserSession.user_id == user_id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                    UserSession.absolute_expires_at > now,
                )
            )
            .order_by(UserSession.last_seen_at.desc())
        )
        return list(self._session.scalars(stmt).all())
