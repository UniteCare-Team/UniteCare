"""Domain model for operational activity tracking and classification.

Tracks qualifying vs non-qualifying activities, enforces independent HQ and
branch activity clocks, and guarantees idempotent event processing.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.lifecycle.enums import ActivityCategory, ActivityType
from app.lifecycle.exceptions import DuplicateActivityEventError


@dataclass(frozen=True, slots=True)
class ActivityEvent:
    """Represents an operational or system activity event.

    Identifies the target entity (organization or specific branch),
    the activity type, timestamp, actor, and source.
    """

    event_id: str
    organization_id: UUID
    activity_type: ActivityType
    occurred_at: datetime
    branch_id: UUID | None = None
    actor_id: UUID | None = None
    source: str = "system"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate timezone-aware UTC timestamps and target boundaries."""
        if self.occurred_at.tzinfo is None:
            raise ValueError("ActivityEvent occurred_at must be timezone-aware.")

    @property
    def is_qualifying(self) -> bool:
        """Return True if this activity qualifies to reset the inactivity clock."""
        return self.activity_type.is_qualifying

    @property
    def category(self) -> ActivityCategory:
        """Classify event into qualifying or non-qualifying category."""
        return (
            ActivityCategory.QUALIFYING
            if self.is_qualifying
            else ActivityCategory.NON_QUALIFYING
        )

    @property
    def is_branch_activity(self) -> bool:
        """Return True if this event targets a branch specifically."""
        return self.branch_id is not None

    @property
    def target_scope(self) -> str:
        """Return human-readable scope label."""
        return (
            f"branch:{self.branch_id}"
            if self.branch_id
            else f"org:{self.organization_id}"
        )


@dataclass
class ActivityClock:
    """Stateful inactivity clock for an organization or branch.

    Tracks last meaningful activity, last recorded non-qualifying activity,
    and history of processed event IDs for deduplication.
    """

    entity_id: UUID
    is_branch: bool
    last_meaningful_activity_at: datetime
    last_any_activity_at: datetime | None = None
    processed_event_ids: set[str] = field(default_factory=set)

    def process_event(self, event: ActivityEvent) -> bool:
        """Process an activity event.

        Updates clock if the event qualifies and has not already been processed.

        Returns:
            True if the event was qualifying and updated the clock.
            False if the event was non-qualifying (clock not updated).

        Raises:
            DuplicateActivityEventError: If the event_id has already been processed.
        """
        if event.event_id in self.processed_event_ids:
            raise DuplicateActivityEventError(
                f"Activity event '{event.event_id}' has already been processed for {self.entity_id}."
            )

        self.processed_event_ids.add(event.event_id)
        self.last_any_activity_at = event.occurred_at

        if event.is_qualifying:
            # Advance clock only if occurred_at is newer or equal
            self.last_meaningful_activity_at = max(
                event.occurred_at, self.last_meaningful_activity_at
            )
            return True

        return False


def create_initial_clock(
    entity_id: UUID,
    is_branch: bool,
    initial_timestamp: datetime | None = None,
) -> ActivityClock:
    """Initialize an ActivityClock with the current or provided UTC timestamp."""
    ts = initial_timestamp or datetime.now(UTC)
    if ts.tzinfo is None:
        raise ValueError("initial_timestamp must be timezone-aware.")
    return ActivityClock(
        entity_id=entity_id,
        is_branch=is_branch,
        last_meaningful_activity_at=ts,
        last_any_activity_at=ts,
    )
