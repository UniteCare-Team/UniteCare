"""Unit tests for standby management, extension workflows, and automatic resumption."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.lifecycle.domain.standby import (
    DEFAULT_MAX_EXTENSION_DAYS,
    DEFAULT_MAX_STANDBY_DAYS,
    create_standby,
)
from app.lifecycle.enums import StandbyStatus
from app.lifecycle.exceptions import (
    StandbyDurationExceededError,
    StandbyExtensionNotAllowedError,
)


class TestStandbyCreation:
    """Test suite verifying standby record initialization and duration constraints."""

    def test_valid_standby_creation(self) -> None:
        """Create a valid standby record within allowed duration limits."""
        t0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
        entity_id = uuid4()
        user_id = uuid4()

        standby = create_standby(
            entity_id=entity_id,
            is_branch=True,
            requested_by=user_id,
            duration_days=30,
            reason="Renovation and inventory audit",
            started_at=t0,
        )

        assert standby.entity_id == entity_id
        assert standby.is_branch is True
        assert standby.requested_by == user_id
        assert standby.status == StandbyStatus.ACTIVE
        assert standby.approved_duration_days == 30
        assert standby.started_at == t0
        assert standby.expires_at == t0 + timedelta(days=30)
        assert standby.is_active is True

    @pytest.mark.parametrize("duration", [0, -5, DEFAULT_MAX_STANDBY_DAYS + 1, 120])
    def test_invalid_standby_duration(self, duration: int) -> None:
        """Reject standby durations exceeding limits or <= 0."""
        with pytest.raises(StandbyDurationExceededError):
            create_standby(
                entity_id=uuid4(),
                is_branch=False,
                requested_by=uuid4(),
                duration_days=duration,
                reason="Invalid duration test",
            )


class TestStandbyResumption:
    """Test suite verifying manual and automatic standby resumption."""

    def test_manual_resumption(self) -> None:
        """Administrator manually resumes standby before expiration."""
        t0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            duration_days=60,
            reason="Temporary operational pause",
            started_at=t0,
        )

        t_resumed = t0 + timedelta(days=20)
        standby.resume(t_resumed, reason="HQ renovation finished early")

        assert standby.status == StandbyStatus.RESUMED
        assert standby.resumed_at == t_resumed
        assert standby.resumed_reason == "HQ renovation finished early"
        assert standby.is_active is False

    def test_automatic_resumption_when_expired(self) -> None:
        """Automatically resumes operations when current time reaches or passes expiration."""
        t0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=True,
            requested_by=uuid4(),
            duration_days=45,
            reason="Temporary local pause",
            started_at=t0,
        )

        # Before expiration (day 40)
        t_before = t0 + timedelta(days=40)
        assert standby.is_expired(t_before) is False
        assert standby.auto_resume_if_expired(t_before) is False
        assert standby.is_active is True

        # At expiration (day 45)
        t_exact = t0 + timedelta(days=45)
        assert standby.is_expired(t_exact) is True
        resumed = standby.auto_resume_if_expired(t_exact)
        assert resumed is True
        assert standby.status == StandbyStatus.EXPIRED
        assert standby.resumed_at == t_exact
        assert standby.is_active is False


class TestStandbyExtension:
    """Test suite verifying extension requests and approval workflows."""

    def test_extension_workflow_approval(self) -> None:
        """Request standby extension and have Platform Admin approve it."""
        t0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            duration_days=30,
            reason="System overhaul",
            started_at=t0,
        )

        t_req = t0 + timedelta(days=20)
        standby.request_extension(
            days=30,
            reason="Overhaul taking longer than expected",
            requested_at=t_req,
        )

        assert standby.extension_requested_days == 30
        assert standby.extension_approved is None

        # Platform Admin approves
        reviewer_id = uuid4()
        t_rev = t0 + timedelta(days=22)
        standby.review_extension(
            approved=True,
            reviewer_id=reviewer_id,
            reviewed_at=t_rev,
            review_notes="Approved for additional 30 days.",
        )

        assert standby.extension_approved is True
        assert standby.extension_reviewed_by == reviewer_id
        assert standby.extension_reviewed_at == t_rev
        assert standby.status == StandbyStatus.EXTENDED
        assert standby.approved_duration_days == 60  # 30 + 30
        assert standby.expires_at == t0 + timedelta(days=60)
        assert standby.is_active is True

    def test_extension_workflow_rejection(self) -> None:
        """Request standby extension and have Platform Admin reject it."""
        t0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=True,
            requested_by=uuid4(),
            duration_days=30,
            reason="Inventory consolidation",
            started_at=t0,
        )

        standby.request_extension(days=15, reason="Need more time")

        reviewer_id = uuid4()
        standby.review_extension(
            approved=False,
            reviewer_id=reviewer_id,
            review_notes="Rejected. Branch must resume promptly.",
        )

        assert standby.extension_approved is False
        assert standby.extension_reviewed_by == reviewer_id
        # Status remains ACTIVE with original duration and expiration
        assert standby.status == StandbyStatus.ACTIVE
        assert standby.approved_duration_days == 30
        assert standby.expires_at == t0 + timedelta(days=30)

    @pytest.mark.parametrize("ext_days", [0, -1, DEFAULT_MAX_EXTENSION_DAYS + 1])
    def test_invalid_extension_days(self, ext_days: int) -> None:
        """Reject extension requests with invalid duration."""
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            duration_days=30,
            reason="Test pause",
        )

        with pytest.raises(StandbyDurationExceededError):
            standby.request_extension(days=ext_days, reason="Invalid days")

    def test_duplicate_pending_extension_rejected(self) -> None:
        """Reject submitting a second extension request while one is already pending."""
        standby = create_standby(
            entity_id=uuid4(),
            is_branch=False,
            requested_by=uuid4(),
            duration_days=30,
            reason="Test pause",
        )

        standby.request_extension(days=15, reason="First extension")

        with pytest.raises(StandbyExtensionNotAllowedError, match="already pending"):
            standby.request_extension(days=10, reason="Second extension")
