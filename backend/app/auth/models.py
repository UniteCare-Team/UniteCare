"""SQLAlchemy ORM models for WP5-B authentication and credential management.

Follows SQLAlchemy 2.x declarative standards with typed mappings (Mapped, mapped_column),
explicit PostgreSQL-friendly types (Uuid, DateTime(timezone=True)), strict foreign keys
preserving ON DELETE RESTRICT on all identity references, composite ownership constraints,
and strict history preservation without cascading deletion.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class UserPasswordCredential(Base):
    """Stores the active Argon2id password hash for a canonical user account."""

    __tablename__ = "user_password_credentials"

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_password_credentials_user_id"),
        CheckConstraint("length(trim(password_hash)) > 0", name="hash_non_empty"),
        CheckConstraint("algorithm IN ('argon2id')", name="algorithm_valid"),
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
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    algorithm: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="argon2id",
        server_default=text("'argon2id'"),
    )
    credentials_revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    user: Mapped[UserAccount] = relationship(  # noqa: F821
        "UserAccount",
        foreign_keys=[user_id],
    )

    def __repr__(self) -> str:
        return f"<UserPasswordCredential id={self.id} user_id={self.user_id} algorithm={self.algorithm}>"


class UserMfaCredential(Base):
    """Enrolled MFA authenticator secret and replay tracking for a canonical user."""

    __tablename__ = "user_mfa_credentials"

    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_user_mfa_credentials_id_user_id"),
        Index(
            "ix_user_mfa_credentials_active_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_enabled IS TRUE AND revoked_at IS NULL"),
            sqlite_where=text("is_enabled = 1 AND revoked_at IS NULL"),
        ),
        CheckConstraint("mfa_type IN ('totp')", name="mfa_type_valid"),
        CheckConstraint("length(trim(encrypted_secret)) > 0", name="secret_non_empty"),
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
    )
    mfa_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="totp",
        server_default=text("'totp'"),
    )
    encrypted_secret: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    last_verified_step: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_reason: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    # Relationships
    user: Mapped[UserAccount] = relationship(  # noqa: F821
        "UserAccount",
        foreign_keys=[user_id],
    )
    recovery_codes: Mapped[list[UserMfaRecoveryCode]] = relationship(
        "UserMfaRecoveryCode",
        back_populates="mfa_credential",
        passive_deletes=True,
    )

    @property
    def is_active(self) -> bool:
        """Return True if this credential is enabled and not revoked."""
        return self.is_enabled and self.revoked_at is None

    def __repr__(self) -> str:
        return (
            f"<UserMfaCredential id={self.id} user_id={self.user_id} "
            f"type={self.mfa_type} enabled={self.is_enabled} active={self.is_active}>"
        )


class MfaChallenge(Base):
    """Persistent MFA challenge tracking for login and initial enrollment flows."""

    __tablename__ = "mfa_challenges"

    __table_args__ = (
        ForeignKeyConstraint(
            ["mfa_credential_id", "user_id"],
            ["user_mfa_credentials.id", "user_mfa_credentials.user_id"],
            name="fk_mfa_challenges_credential_user",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("token_hash", name="uq_mfa_challenges_token_hash"),
        Index(
            "ix_mfa_challenges_active_lookup",
            "token_hash",
            postgresql_where=text("consumed_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL"),
        ),
        CheckConstraint(
            "challenge_type IN ('login', 'enrollment')",
            name="challenge_type_valid",
        ),
        CheckConstraint(
            "attempts_count >= 0 AND attempts_count <= max_attempts",
            name="attempts_valid",
        ),
        CheckConstraint(
            "("
            "(challenge_type = 'login' AND mfa_credential_id IS NOT NULL AND pending_encrypted_secret IS NULL) OR "
            "(challenge_type = 'enrollment' AND mfa_credential_id IS NULL AND pending_encrypted_secret IS NOT NULL)"
            ")",
            name="challenge_shape_valid",
        ),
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
    )
    verified_identifier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_identifiers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mfa_credential_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    challenge_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    pending_encrypted_secret: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )
    attempts_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        server_default=text("5"),
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    @property
    def is_expired(self) -> bool:
        """Return True if the challenge has expired."""
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        return _utcnow() >= exp

    @property
    def is_consumed(self) -> bool:
        """Return True if the challenge was consumed."""
        return self.consumed_at is not None

    def __repr__(self) -> str:
        return (
            f"<MfaChallenge id={self.id} user_id={self.user_id} type={self.challenge_type} "
            f"attempts={self.attempts_count}/{self.max_attempts} consumed={self.is_consumed}>"
        )


class UserMfaRecoveryCode(Base):
    """Single-use backup recovery code hashes for emergency MFA bypass."""

    __tablename__ = "user_mfa_recovery_codes"

    __table_args__ = (
        ForeignKeyConstraint(
            ["mfa_credential_id", "user_id"],
            ["user_mfa_credentials.id", "user_mfa_credentials.user_id"],
            name="fk_user_mfa_recovery_codes_credential_user",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_user_mfa_recovery_codes_active",
            "user_id",
            "code_hash",
            postgresql_where=text("consumed_at IS NULL AND revoked_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL AND revoked_at IS NULL"),
        ),
        CheckConstraint("length(trim(code_hash)) > 0", name="code_hash_non_empty"),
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
    )
    mfa_credential_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    # Relationships
    mfa_credential: Mapped[UserMfaCredential] = relationship(
        "UserMfaCredential",
        back_populates="recovery_codes",
        foreign_keys=[mfa_credential_id],
    )

    @property
    def is_usable(self) -> bool:
        """Return True if this recovery code is unconsumed and not revoked."""
        return self.consumed_at is None and self.revoked_at is None

    def __repr__(self) -> str:
        return (
            f"<UserMfaRecoveryCode id={self.id} user_id={self.user_id} "
            f"usable={self.is_usable}>"
        )


class PasswordResetToken(Base):
    """Cryptographically secure expiring single-use reset and invitation tokens."""

    __tablename__ = "password_reset_tokens"

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        Index(
            "ix_password_reset_tokens_active",
            "token_hash",
            postgresql_where=text("consumed_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL"),
        ),
        CheckConstraint(
            "token_type IN ('reset', 'invitation')",
            name="token_type_valid",
        ),
        CheckConstraint(
            "length(trim(token_hash)) > 0",
            name="token_hash_non_empty",
        ),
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
    )
    verified_identifier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_identifiers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    token_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="reset",
        server_default=text("'reset'"),
    )
    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        default=_utcnow,
    )

    @property
    def is_expired(self) -> bool:
        """Return True if the token has expired."""
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        return _utcnow() >= exp

    @property
    def is_consumed(self) -> bool:
        """Return True if the token was consumed."""
        return self.consumed_at is not None

    def __repr__(self) -> str:
        return (
            f"<PasswordResetToken id={self.id} user_id={self.user_id} type={self.token_type} "
            f"consumed={self.is_consumed}>"
        )


class AuthRateLimitBucket(Base):
    """Atomic rate limit bucket for IP and keyed target sliding-window enforcement."""

    __tablename__ = "auth_rate_limit_buckets"

    __table_args__ = (
        Index("ix_auth_rate_limit_buckets_window", "window_start"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_non_negative"),
    )

    bucket_key: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
    )
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=_utcnow,
        default=_utcnow,
    )

    def __repr__(self) -> str:
        return (
            f"<AuthRateLimitBucket key={self.bucket_key} window={self.window_start} "
            f"count={self.attempt_count}>"
        )
