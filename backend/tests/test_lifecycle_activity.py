"""Unit tests for meaningful activity classification and activity clock tracking."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.lifecycle.domain.activity import (
    ActivityEvent,
    create_initial_clock,
)
from app.lifecycle.enums import ActivityCategory, ActivityType
from app.lifecycle.exceptions import DuplicateActivityEventError


class TestActivityEventClassification:
    """Test suite verifying activity classification rules."""

    @pytest.mark.parametrize(
        "activity_type",
        [
            ActivityType.NEED_REVIEW,
            ActivityType.NEED_PROCESSING,
            ActivityType.NEED_VERIFICATION,
            ActivityType.ASSISTANCE_DELIVERY,
            ActivityType.VOLUNTEER_ASSIGNMENT_COMPLETED,
            ActivityType.INVENTORY_STOCK_TRANSACTION,
            ActivityType.OPERATIONAL_ACTION,
        ],
    )
    def test_qualifying_activities(self, activity_type: ActivityType) -> None:
        """Verify qualifying operational activities qualify to reset inactivity."""
        event = ActivityEvent(
            event_id=f"evt-{uuid4()}",
            organization_id=uuid4(),
            activity_type=activity_type,
            occurred_at=datetime.now(UTC),
        )
        assert event.is_qualifying is True
        assert event.category == ActivityCategory.QUALIFYING

    @pytest.mark.parametrize(
        "activity_type",
        [
            ActivityType.USER_LOGIN,
            ActivityType.USER_LOGOUT,
            ActivityType.DASHBOARD_VIEW,
            ActivityType.APP_OPEN,
            ActivityType.PROFILE_VIEW,
            ActivityType.NOTIFICATION_VIEW,
            ActivityType.NOTIFICATION_RECEIVED,
            ActivityType.BACKGROUND_POLL,
            ActivityType.SYSTEM_HEALTH_CHECK,
            ActivityType.EMPTY_STATUS_CHANGE,
        ],
    )
    def test_non_qualifying_activities(self, activity_type: ActivityType) -> None:
        """Verify administrative and passive activities do NOT qualify."""
        event = ActivityEvent(
            event_id=f"evt-{uuid4()}",
            organization_id=uuid4(),
            activity_type=activity_type,
            occurred_at=datetime.now(UTC),
        )
        assert event.is_qualifying is False
        assert event.category == ActivityCategory.NON_QUALIFYING

    def test_rejects_naive_timestamp(self) -> None:
        """Activity event must reject naive timestamps."""
        with pytest.raises(ValueError, match="timezone-aware"):
            ActivityEvent(
                event_id="evt-1",
                organization_id=uuid4(),
                activity_type=ActivityType.ASSISTANCE_DELIVERY,
                occurred_at=datetime(2026, 1, 1, 12, 0, 0),  # Naive
            )


class TestActivityClock:
    """Test suite verifying activity clock behavior and independence."""

    def test_qualifying_event_updates_clock(self) -> None:
        """Qualifying events advance last_meaningful_activity_at."""
        t0 = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
        clock = create_initial_clock(uuid4(), is_branch=False, initial_timestamp=t0)

        t1 = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
        event = ActivityEvent(
            event_id="evt-1",
            organization_id=clock.entity_id,
            activity_type=ActivityType.ASSISTANCE_DELIVERY,
            occurred_at=t1,
        )

        updated = clock.process_event(event)
        assert updated is True
        assert clock.last_meaningful_activity_at == t1
        assert clock.last_any_activity_at == t1

    def test_non_qualifying_event_does_not_update_meaningful_clock(self) -> None:
        """Non-qualifying events do NOT advance last_meaningful_activity_at."""
        t0 = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
        clock = create_initial_clock(uuid4(), is_branch=False, initial_timestamp=t0)

        t1 = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
        event = ActivityEvent(
            event_id="evt-login-1",
            organization_id=clock.entity_id,
            activity_type=ActivityType.USER_LOGIN,
            occurred_at=t1,
        )

        updated = clock.process_event(event)
        assert updated is False
        assert clock.last_meaningful_activity_at == t0  # Unchanged!
        assert clock.last_any_activity_at == t1  # Tracked for telemetry

    def test_duplicate_event_rejection(self) -> None:
        """Processing an event with the same event_id raises DuplicateActivityEventError."""
        t0 = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
        clock = create_initial_clock(uuid4(), is_branch=False, initial_timestamp=t0)

        event = ActivityEvent(
            event_id="evt-dup-check",
            organization_id=clock.entity_id,
            activity_type=ActivityType.NEED_PROCESSING,
            occurred_at=datetime(2026, 1, 2, 10, 0, tzinfo=UTC),
        )

        clock.process_event(event)

        with pytest.raises(DuplicateActivityEventError):
            clock.process_event(event)

    def test_independent_hq_and_branch_clocks(self) -> None:
        """Branch activity updates only the branch clock; HQ clock remains untouched."""
        org_id = uuid4()
        branch_id = uuid4()

        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        hq_clock = create_initial_clock(org_id, is_branch=False, initial_timestamp=t0)
        branch_clock = create_initial_clock(
            branch_id, is_branch=True, initial_timestamp=t0
        )

        # Branch performs operational activity
        t1 = t0 + timedelta(days=10)
        branch_event = ActivityEvent(
            event_id="branch-evt-1",
            organization_id=org_id,
            branch_id=branch_id,
            activity_type=ActivityType.INVENTORY_STOCK_TRANSACTION,
            occurred_at=t1,
        )

        branch_clock.process_event(branch_event)

        # Branch clock advanced
        assert branch_clock.last_meaningful_activity_at == t1
        # HQ clock MUST NOT advance
        assert hq_clock.last_meaningful_activity_at == t0

    def test_out_of_order_event_does_not_rewind_clock(self) -> None:
        """An older qualifying event received later does not wind back the clock."""
        t10 = datetime(2026, 1, 10, 0, 0, tzinfo=UTC)
        clock = create_initial_clock(uuid4(), is_branch=False, initial_timestamp=t10)

        # Event from day 5
        t5 = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)
        older_event = ActivityEvent(
            event_id="evt-older",
            organization_id=clock.entity_id,
            activity_type=ActivityType.NEED_VERIFICATION,
            occurred_at=t5,
        )

        clock.process_event(older_event)
        assert clock.last_meaningful_activity_at == t10
