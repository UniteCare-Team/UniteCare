"""Inactivity calculation engine enforcing the 180-day inactivity policy.

Provides deterministic, timezone-aware date calculations for:
- Elapsed inactivity duration.
- Standby pause adjustments.
- Remaining days until deactivation.
- 30, 14, 7, 1-day reminder milestone triggers.
- Inactive transition eligibility.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from app.lifecycle.enums import ReminderMilestone

INACTIVITY_THRESHOLD_DAYS: Final[int] = 180


@dataclass(frozen=True, slots=True)
class StandbyInterval:
    """Historical or active standby interval for pausing the inactivity clock."""

    started_at: datetime
    ended_at: datetime | None = None

    def __post_init__(self) -> None:
        """Validate timezone-aware UTC timestamps."""
        if self.started_at.tzinfo is None:
            raise ValueError("StandbyInterval started_at must be timezone-aware.")
        if self.ended_at is not None and self.ended_at.tzinfo is None:
            raise ValueError("StandbyInterval ended_at must be timezone-aware.")
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at cannot precede started_at.")

    def duration_within(
        self, window_start: datetime, window_end: datetime
    ) -> timedelta:
        """Calculate overlap duration between this interval and [window_start, window_end]."""
        if window_end <= window_start:
            return timedelta(0)

        effective_start = max(self.started_at, window_start)
        interval_end = self.ended_at if self.ended_at is not None else window_end
        effective_end = min(interval_end, window_end)

        if effective_end > effective_start:
            return effective_end - effective_start
        return timedelta(0)


@dataclass(frozen=True, slots=True)
class InactivityEvaluation:
    """Result of an inactivity evaluation at an evaluation point in time."""

    entity_id: UUID
    is_branch: bool
    last_meaningful_activity_at: datetime
    as_of: datetime
    is_currently_on_standby: bool
    total_elapsed_calendar_days: int
    paused_standby_days: int
    effective_elapsed_days: int
    remaining_days: int
    due_milestone: ReminderMilestone | None
    is_threshold_reached: bool
    eligible_for_inactive_transition: bool


@dataclass
class InactivityCycleTracker:
    """Tracks sent reminder milestones within a single inactivity cycle.

    A cycle is anchored to a specific `last_meaningful_activity_at`. If new
    qualifying activity advances that timestamp, the tracker resets sent milestones.
    """

    cycle_anchor: datetime
    sent_milestones: set[ReminderMilestone] = field(default_factory=set)

    def record_activity(self, new_anchor: datetime) -> None:
        """Reset sent milestones if new meaningful activity advanced the anchor."""
        if new_anchor > self.cycle_anchor:
            self.cycle_anchor = new_anchor
            self.sent_milestones.clear()

    def has_sent(self, milestone: ReminderMilestone) -> bool:
        """Check if milestone was already sent in this cycle."""
        return milestone in self.sent_milestones

    def mark_sent(self, milestone: ReminderMilestone) -> None:
        """Record milestone as sent."""
        self.sent_milestones.add(milestone)


def calculate_inactivity(
    entity_id: UUID,
    is_branch: bool,
    last_meaningful_activity_at: datetime,
    as_of: datetime | None = None,
    standby_intervals: list[StandbyInterval] | None = None,
    is_currently_on_standby: bool = False,
    already_sent_milestones: set[ReminderMilestone] | None = None,
) -> InactivityEvaluation:
    """Calculate inactivity duration, remaining days, and pending reminders.

    Args:
        entity_id: UUID of organization or branch.
        is_branch: True if evaluating a branch; False for organization/HQ.
        last_meaningful_activity_at: Timezone-aware UTC timestamp of last qualifying activity.
        as_of: Timezone-aware UTC evaluation timestamp (defaults to current UTC).
        standby_intervals: Historical or active standby intervals.
        is_currently_on_standby: Whether entity is currently in STANDBY state.
        already_sent_milestones: Milestones already sent during this cycle for idempotency.

    Returns:
        InactivityEvaluation containing exact day counts and due actions.
    """
    eval_time = as_of or datetime.now(UTC)
    if eval_time.tzinfo is None:
        raise ValueError("as_of must be timezone-aware.")
    if last_meaningful_activity_at.tzinfo is None:
        raise ValueError("last_meaningful_activity_at must be timezone-aware.")

    if eval_time < last_meaningful_activity_at:
        # Evaluation time is before last activity (e.g. clock anomaly or future timestamp)
        total_calendar_td = timedelta(0)
    else:
        total_calendar_td = eval_time - last_meaningful_activity_at

    # Calculate paused duration from standby intervals overlapping the activity window
    paused_td = timedelta(0)
    if standby_intervals:
        for interval in standby_intervals:
            paused_td += interval.duration_within(
                last_meaningful_activity_at, eval_time
            )

    effective_td = max(timedelta(0), total_calendar_td - paused_td)

    # Use exact integer days based on 24-hour days (86400 seconds)
    total_calendar_days = int(total_calendar_td.total_seconds() // 86400)
    paused_days = int(paused_td.total_seconds() // 86400)
    effective_elapsed_days = int(effective_td.total_seconds() // 86400)

    remaining_days = max(0, INACTIVITY_THRESHOLD_DAYS - effective_elapsed_days)
    threshold_reached = effective_elapsed_days >= INACTIVITY_THRESHOLD_DAYS

    # If entity is on standby, inactivity countdown is frozen; it cannot transition to inactive
    eligible_for_inactive = threshold_reached and not is_currently_on_standby

    # Determine due reminder milestone
    due_milestone: ReminderMilestone | None = None
    sent = already_sent_milestones or set()

    if not is_currently_on_standby:
        candidate_milestone: ReminderMilestone | None = None
        if threshold_reached:
            candidate_milestone = ReminderMilestone.DAY_0
        elif remaining_days <= 1:
            candidate_milestone = ReminderMilestone.DAY_1
        elif remaining_days <= 7:
            candidate_milestone = ReminderMilestone.DAY_7
        elif remaining_days <= 14:
            candidate_milestone = ReminderMilestone.DAY_14
        elif remaining_days <= 30:
            candidate_milestone = ReminderMilestone.DAY_30

        if candidate_milestone is not None and candidate_milestone not in sent:
            due_milestone = candidate_milestone

    return InactivityEvaluation(
        entity_id=entity_id,
        is_branch=is_branch,
        last_meaningful_activity_at=last_meaningful_activity_at,
        as_of=eval_time,
        is_currently_on_standby=is_currently_on_standby,
        total_elapsed_calendar_days=total_calendar_days,
        paused_standby_days=paused_days,
        effective_elapsed_days=effective_elapsed_days,
        remaining_days=remaining_days,
        due_milestone=due_milestone,
        is_threshold_reached=threshold_reached,
        eligible_for_inactive_transition=eligible_for_inactive,
    )
