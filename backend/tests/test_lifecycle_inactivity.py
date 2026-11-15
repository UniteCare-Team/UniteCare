"""Unit tests for the 180-day inactivity engine, reminders, and standby pause."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.lifecycle.domain.inactivity import (
    InactivityCycleTracker,
    StandbyInterval,
    calculate_inactivity,
)
from app.lifecycle.enums import ReminderMilestone


class TestInactivityCalculations:
    """Test suite verifying exact date calculations and boundary handling."""

    def test_day_zero_initial_state(self) -> None:
        """Immediately after activity, remaining days is 180 and no reminder is due."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t0,
        )
        assert result.effective_elapsed_days == 0
        assert result.remaining_days == 180
        assert result.due_milestone is None
        assert result.is_threshold_reached is False
        assert result.eligible_for_inactive_transition is False

    def test_day_149_before_first_reminder(self) -> None:
        """At 149 days elapsed, remaining days is 31 and no reminder is triggered."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t149 = t0 + timedelta(days=149)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t149,
        )
        assert result.effective_elapsed_days == 149
        assert result.remaining_days == 31
        assert result.due_milestone is None

    def test_day_150_first_reminder_30_days_remaining(self) -> None:
        """At 150 days elapsed (30 days remaining), DAY_30 reminder is due."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t150 = t0 + timedelta(days=150)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t150,
        )
        assert result.effective_elapsed_days == 150
        assert result.remaining_days == 30
        assert result.due_milestone == ReminderMilestone.DAY_30

    def test_day_166_second_reminder_14_days_remaining(self) -> None:
        """At 166 days elapsed (14 days remaining), DAY_14 reminder is due."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t166 = t0 + timedelta(days=166)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t166,
        )
        assert result.effective_elapsed_days == 166
        assert result.remaining_days == 14
        assert result.due_milestone == ReminderMilestone.DAY_14

    def test_day_173_third_reminder_7_days_remaining(self) -> None:
        """At 173 days elapsed (7 days remaining), DAY_7 reminder is due."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t173 = t0 + timedelta(days=173)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t173,
        )
        assert result.effective_elapsed_days == 173
        assert result.remaining_days == 7
        assert result.due_milestone == ReminderMilestone.DAY_7

    def test_day_179_final_reminder_1_day_remaining(self) -> None:
        """At 179 days elapsed (1 day remaining), DAY_1 reminder is due."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t179 = t0 + timedelta(days=179)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t179,
        )
        assert result.effective_elapsed_days == 179
        assert result.remaining_days == 1
        assert result.due_milestone == ReminderMilestone.DAY_1
        assert result.eligible_for_inactive_transition is False

    def test_day_180_exact_threshold_inactive_transition_eligible(self) -> None:
        """At exact 180 days elapsed (0 days remaining), DAY_0 milestone is due and transition is eligible."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t180 = t0 + timedelta(days=180)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t180,
        )
        assert result.effective_elapsed_days == 180
        assert result.remaining_days == 0
        assert result.due_milestone == ReminderMilestone.DAY_0
        assert result.is_threshold_reached is True
        assert result.eligible_for_inactive_transition is True

    def test_day_181_past_threshold(self) -> None:
        """At 181 days, remaining days stays 0 and transition remains eligible."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t181 = t0 + timedelta(days=181)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t181,
        )
        assert result.effective_elapsed_days == 181
        assert result.remaining_days == 0
        assert result.is_threshold_reached is True
        assert result.eligible_for_inactive_transition is True

    def test_reminder_idempotency_does_not_repeat_sent_milestone(self) -> None:
        """When milestone is recorded as already sent, due_milestone is None."""
        t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        t150 = t0 + timedelta(days=150)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t150,
            already_sent_milestones={ReminderMilestone.DAY_30},
        )
        assert result.due_milestone is None

    def test_standby_pauses_inactivity_countdown(self) -> None:
        """Standby duration subtracts from elapsed days, preserving remaining days."""
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        # Standby for 30 days between day 20 and day 50
        standby = StandbyInterval(
            started_at=t0 + timedelta(days=20),
            ended_at=t0 + timedelta(days=50),
        )

        # Evaluate at day 180 calendar days
        t180 = t0 + timedelta(days=180)
        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t180,
            standby_intervals=[standby],
            is_currently_on_standby=False,
        )

        assert result.total_elapsed_calendar_days == 180
        assert result.paused_standby_days == 30
        assert result.effective_elapsed_days == 150  # 180 - 30
        assert result.remaining_days == 30
        assert result.due_milestone == ReminderMilestone.DAY_30
        assert result.eligible_for_inactive_transition is False

    def test_current_standby_freezes_inactive_transition(self) -> None:
        """An entity currently on standby cannot transition to inactive."""
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        t200 = t0 + timedelta(days=200)

        # Currently in active standby started at day 170
        standby = StandbyInterval(
            started_at=t0 + timedelta(days=170),
            ended_at=None,
        )

        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t200,
            standby_intervals=[standby],
            is_currently_on_standby=True,
        )
        assert result.is_currently_on_standby is True
        assert result.eligible_for_inactive_transition is False
        assert result.due_milestone is None

    def test_leap_year_handling(self) -> None:
        """Leap year date arithmetic calculates 180 24-hour days precisely."""
        # 2028 is a leap year (Feb 29 exists)
        t0 = datetime(2028, 1, 1, 0, 0, tzinfo=UTC)
        t_180 = t0 + timedelta(days=180)

        result = calculate_inactivity(
            entity_id=uuid4(),
            is_branch=False,
            last_meaningful_activity_at=t0,
            as_of=t_180,
        )
        assert result.effective_elapsed_days == 180
        assert result.remaining_days == 0
        assert result.is_threshold_reached is True

    def test_cycle_tracker_resets_upon_new_activity(self) -> None:
        """InactivityCycleTracker clears sent milestones when new activity advances anchor."""
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        tracker = InactivityCycleTracker(cycle_anchor=t0)

        tracker.mark_sent(ReminderMilestone.DAY_30)
        assert tracker.has_sent(ReminderMilestone.DAY_30) is True

        # Activity occurs at day 10
        t10 = t0 + timedelta(days=10)
        tracker.record_activity(t10)

        assert tracker.has_sent(ReminderMilestone.DAY_30) is False
        assert tracker.cycle_anchor == t10
