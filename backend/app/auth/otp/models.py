"""SQLAlchemy ORM models for WP5-C Mobile OTP Authentication."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.otp.enums import OTPDeliveryStatus, OTPPurpose, OTPStatus
from app.database.base import Base

_OTP_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in OTPStatus)
_OTP_PURPOSE_VALUES = ", ".join(f"'{p.value}'" for p in OTPPurpose)
_DELIVERY_STATUS_VALUES = ", ".join(f"'{d.value}'" for d in OTPDeliveryStatus)


def _utcnow() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class OTPChallenge(Base):
    """Stores mobile OTP challenge state, HMAC digest, attempts, and lifecycle."""

    __tablename__ = "otp_challenges"

    __table_args__ = (
        CheckConstraint(
            f"status IN ({_OTP_STATUS_VALUES})",
            name="ck_otp_challenges_status_valid",
        ),
        CheckConstraint(
            f"purpose IN ({_OTP_PURPOSE_VALUES})",
            name="ck_otp_challenges_purpose_valid",
        ),
        CheckConstraint(
            f"delivery_status IN ({_DELIVERY_STATUS_VALUES})",
            name="ck_otp_challenges_delivery_status_valid",
        ),
        CheckConstraint(
            "attempts_count >= 0",
            name="ck_otp_challenges_attempts_non_negative",
        ),
        CheckConstraint(
            "max_attempts > 0",
            name="ck_otp_challenges_max_attempts_positive",
        ),
        Index("ix_otp_challenges_phone_status", "phone", "status"),
        Index("ix_otp_challenges_user_purpose", "user_id", "purpose"),
        Index("ix_otp_challenges_expires_at", "expires_at"),
        Index("ix_otp_challenges_created_at", "created_at"),
        Index("ix_otp_challenges_source_fingerprint", "request_source_fingerprint"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    phone: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    identifier_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_identifiers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    purpose: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OTPPurpose.LOGIN.value,
        server_default=text(f"'{OTPPurpose.LOGIN.value}'"),
        index=True,
    )
    otp_digest: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    salt: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OTPStatus.PENDING.value,
        server_default=text(f"'{OTPStatus.PENDING.value}'"),
        index=True,
    )
    delivery_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OTPDeliveryStatus.PENDING.value,
        server_default=text(f"'{OTPDeliveryStatus.PENDING.value}'"),
        index=True,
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
    resend_cooldown_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    superseded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    request_source_fingerprint: Mapped[str | None] = mapped_column(
        String(128),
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

    # Relationships to WP5-A canonical models without cascade deletes
    user = relationship(
        "UserAccount",
        foreign_keys=[user_id],
        passive_deletes=True,
    )
    identifier = relationship(
        "UserIdentifier",
        foreign_keys=[identifier_id],
        passive_deletes=True,
    )

    @property
    def challenge_status(self) -> OTPStatus:
        """Return typed OTPStatus."""
        return OTPStatus(self.status)

    @property
    def challenge_purpose(self) -> OTPPurpose:
        """Return typed OTPPurpose."""
        return OTPPurpose(self.purpose)

    @property
    def challenge_delivery_status(self) -> OTPDeliveryStatus:
        """Return typed OTPDeliveryStatus."""
        return OTPDeliveryStatus(self.delivery_status)

    @property
    def is_expired(self) -> bool:
        """Return True if the challenge has expired."""
        exp = (
            self.expires_at.replace(tzinfo=UTC)
            if self.expires_at.tzinfo is None
            else self.expires_at
        )
        return _utcnow() > exp

    @property
    def is_locked(self) -> bool:
        """Return True if attempts limit has been reached or exceeded."""
        return (
            self.attempts_count >= self.max_attempts
            or self.status == OTPStatus.LOCKED.value
        )

    def __repr__(self) -> str:
        masked_phone = (
            f"{self.phone[:3]}***{self.phone[-4:]}" if len(self.phone) >= 7 else "***"
        )
        return (
            f"<OTPChallenge id={self.id} phone={masked_phone} "
            f"purpose={self.purpose} status={self.status} attempts={self.attempts_count}>"
        )
