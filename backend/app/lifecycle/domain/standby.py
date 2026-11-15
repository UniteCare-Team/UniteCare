"""Domain model and policies for standby management.

Enforces:
- Standby duration limits (default max 90 days).
- Platform Admin approval for standby extensions.
- Automatic operational resumption when standby expires.
- Inactivity countdown pause preservation.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

from app.lifecycle.enums import StandbyStatus
from app.lifecycle.exceptions import (
    StandbyDurationExceededError,
    StandbyExtensionNotAllowedError,
)

DEFAULT_MAX_STANDBY_DAYS: Final[int] = 90
DEFAULT_MAX_EXTENSION_DAYS: Final[int] = 90


@dataclass
class StandbyRecord:
    """Record representing a standby period and any associated extension."""

    standby_id: UUID
    entity_id: UUID
    is_branch: bool
    status: StandbyStatus
    requested_by: UUID
    reason: str
    started_at: datetime
    approved_duration_days: int
    expires_at: datetime
    resumed_at: datetime | None = None
    resumed_reason: str | None = None
    extension_requested_days: int | None = None
    extension_requested_at: datetime | None = None
    extension_reason: str | None = None
    extension_approved: bool | None = None
    extension_reviewed_by: UUID | None = None
    extension_reviewed_at: datetime | None = None
    extension_review_notes: str | None = None

    @property
    def is_active(self) -> bool:
        """Return True if standby is currently active or extended."""
        return self.status in {StandbyStatus.ACTIVE, StandbyStatus.EXTENDED}

    def is_expired(self, as_of: datetime | None = None) -> bool:
        """Check if standby period has elapsed as of given UTC time."""
        eval_time = as_of or datetime.now(UTC)
        if eval_time.tzinfo is None:
            raise ValueError("as_of must be timezone-aware.")
        return self.is_active and eval_time >= self.expires_at

    def resume(
        self, resumed_at: datetime, reason: str = "Resumed by administrator"
    ) -> None:
        """Manually resume operations before scheduled expiration."""
        if not self.is_active:
            raise ValueError(f"Cannot resume standby in status '{self.status}'.")
        self.status = StandbyStatus.RESUMED
        self.resumed_at = resumed_at
        self.resumed_reason = reason

    def auto_resume_if_expired(
        self, as_of: datetime, reason: str = "Scheduled standby duration expired"
    ) -> bool:
        """Automatically resume operations if current time is past expiration."""
        if self.is_expired(as_of):
            self.status = StandbyStatus.EXPIRED
            self.resumed_at = as_of
            self.resumed_reason = reason
            return True
        return False

    def request_extension(
        self,
        days: int,
        reason: str,
        requested_at: datetime | None = None,
        max_extension_days: int = DEFAULT_MAX_EXTENSION_DAYS,
    ) -> None:
        """Request a duration extension for this standby period."""
        if not self.is_active:
            raise StandbyExtensionNotAllowedError(
                "Cannot extend an inactive standby period."
            )
        if (
            self.extension_requested_days is not None
            and self.extension_approved is None
        ):
            raise StandbyExtensionNotAllowedError(
                "An extension request is already pending review."
            )
        if days <= 0 or days > max_extension_days:
            raise StandbyDurationExceededError(
                f"Extension days must be between 1 and {max_extension_days} days. Requested: {days}."
            )

        self.extension_requested_days = days
        self.extension_reason = reason
        self.extension_requested_at = requested_at or datetime.now(UTC)
        self.extension_approved = None

    def review_extension(
        self,
        approved: bool,
        reviewer_id: UUID,
        reviewed_at: datetime | None = None,
        review_notes: str | None = None,
    ) -> None:
        """Platform Admin review decision for a pending extension request."""
        if self.extension_requested_days is None:
            raise StandbyExtensionNotAllowedError("No extension request is pending.")
        if self.extension_approved is not None:
            raise StandbyExtensionNotAllowedError(
                "This extension request has already been reviewed."
            )

        rev_time = reviewed_at or datetime.now(UTC)
        self.extension_approved = approved
        self.extension_reviewed_by = reviewer_id
        self.extension_reviewed_at = rev_time
        self.extension_review_notes = review_notes

        if approved:
            self.approved_duration_days += self.extension_requested_days
            self.expires_at += timedelta(days=self.extension_requested_days)
            self.status = StandbyStatus.EXTENDED


def create_standby(
    entity_id: UUID,
    is_branch: bool,
    requested_by: UUID,
    duration_days: int,
    reason: str,
    started_at: datetime | None = None,
    max_days: int = DEFAULT_MAX_STANDBY_DAYS,
) -> StandbyRecord:
    """Initialize a valid StandbyRecord enforcing duration limits."""
    if duration_days <= 0 or duration_days > max_days:
        raise StandbyDurationExceededError(
            f"Standby duration must be between 1 and {max_days} days. Requested: {duration_days}."
        )

    start_time = started_at or datetime.now(UTC)
    if start_time.tzinfo is None:
        raise ValueError("started_at must be timezone-aware.")

    expires_time = start_time + timedelta(days=duration_days)

    return StandbyRecord(
        standby_id=uuid4(),
        entity_id=entity_id,
        is_branch=is_branch,
        status=StandbyStatus.ACTIVE,
        requested_by=requested_by,
        reason=reason,
        started_at=start_time,
        approved_duration_days=duration_days,
        expires_at=expires_time,
    )
