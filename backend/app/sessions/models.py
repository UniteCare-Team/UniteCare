"""SQLAlchemy ORM models for UniteCare session persistence."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def _utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Ensure a datetime is timezone-aware in UTC (guards against SQLite naive datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class UserSession(Base):
    """Represents an active or revoked authenticated user session."""

    __tablename__ = "user_sessions"

    __table_args__ = (
        CheckConstraint(
            "client_type IN ('web', 'android', 'api')",
            name="ck_user_sessions_client_type",
        ),
        Index(
            "ix_user_sessions_user_active",
            "user_id",
            postgresql_where=mapped_column("revoked_at").is_(None),
            sqlite_where=mapped_column("revoked_at").is_(None),
        ),
        Index("ix_user_sessions_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )

    client_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    original_auth_method: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    assurance_level: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    mfa_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    verified_identifier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_identifiers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    active_scope_type: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )

    active_scope_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    active_scope_jurisdiction_code: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )

    authenticated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        nullable=False,
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utcnow,
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    absolute_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revocation_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    ip_address: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True,
    )

    user_agent: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    @property
    def is_active(self) -> bool:
        """Return True if the session has not been revoked and has not expired."""
        now = _utcnow()
        exp = _ensure_utc(self.expires_at)
        abs_exp = _ensure_utc(self.absolute_expires_at)
        return (
            self.revoked_at is None
            and exp is not None
            and exp > now
            and abs_exp is not None
            and abs_exp > now
        )

    @property
    def is_expired(self) -> bool:
        """Return True if current UTC time exceeds idle or absolute expiration."""
        now = _utcnow()
        exp = _ensure_utc(self.expires_at)
        abs_exp = _ensure_utc(self.absolute_expires_at)
        if exp is None or abs_exp is None:
            return True
        return exp <= now or abs_exp <= now

    @property
    def is_revoked(self) -> bool:
        """Return True if revoked_at is populated."""
        return self.revoked_at is not None

    def __repr__(self) -> str:
        """Masked string representation revealing no secret token material."""
        return (
            f"<UserSession(id={self.id}, user_id={self.user_id}, "
            f"client_type={self.client_type}, is_active={self.is_active})>"
        )
