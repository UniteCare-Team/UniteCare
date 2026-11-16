"""Unit tests for branch closure readiness and strict fail-closed obligation checks."""

from uuid import UUID, uuid4

import pytest

from app.lifecycle.domain.closure import (
    ClosureCheckResult,
    ClosureReadinessEvaluator,
)
from app.lifecycle.enums import ClosureCheckType, ClosureReadinessStatus
from app.lifecycle.exceptions import ClosureReadinessBlockedError


class FakeVolunteerChecker:
    """Mock volunteer obligation checker."""

    def __init__(self, count: int = 0, should_error: bool = False) -> None:
        self.count = count
        self.should_error = should_error

    def check_volunteers(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        if self.should_error:
            raise RuntimeError("Volunteer database service unavailable")
        status = (
            ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED
        )
        return ClosureCheckResult(
            check_type=ClosureCheckType.VOLUNTEERS,
            status=status,
            outstanding_count=self.count,
            details=f"{self.count} active volunteer assignments",
        )


class FakeInventoryChecker:
    """Mock inventory obligation checker."""

    def __init__(self, count: int = 0, should_error: bool = False) -> None:
        self.count = count
        self.should_error = should_error

    def check_inventory(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        if self.should_error:
            raise RuntimeError("Inventory service connection timeout")
        status = (
            ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED
        )
        return ClosureCheckResult(
            check_type=ClosureCheckType.INVENTORY,
            status=status,
            outstanding_count=self.count,
            details=f"{self.count} reserved stock batches",
        )


class FakeAssistanceChecker:
    """Mock assistance obligation checker."""

    def __init__(self, count: int = 0, should_error: bool = False) -> None:
        self.count = count
        self.should_error = should_error

    def check_assistance(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        if self.should_error:
            raise RuntimeError("Assistance tracking service error")
        status = (
            ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED
        )
        return ClosureCheckResult(
            check_type=ClosureCheckType.ASSISTANCE,
            status=status,
            outstanding_count=self.count,
            details=f"{self.count} pending assistance distributions",
        )


class TestBranchClosureReadiness:
    """Test suite verifying fail-closed obligation checks."""

    def test_all_obligations_clear_permits_closure(self) -> None:
        """When volunteers, inventory, and assistance are zero, closure is ready."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=FakeInventoryChecker(count=0),
            assistance_checker=FakeAssistanceChecker(count=0),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is True
        assert len(assessment.blocking_reasons) == 0
        assessment.assert_ready_for_closure()

    def test_active_volunteers_block_closure(self) -> None:
        """Outstanding volunteer assignments block closure."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=4),
            inventory_checker=FakeInventoryChecker(count=0),
            assistance_checker=FakeAssistanceChecker(count=0),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is False
        assert any("volunteers" in r and "4" in r for r in assessment.blocking_reasons)

        with pytest.raises(ClosureReadinessBlockedError) as exc_info:
            assessment.assert_ready_for_closure()
        assert "4 active volunteer assignments" in str(exc_info.value)

    def test_active_inventory_blocks_closure(self) -> None:
        """Outstanding inventory obligations block closure."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=FakeInventoryChecker(count=12),
            assistance_checker=FakeAssistanceChecker(count=0),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is False
        assert any("inventory" in r and "12" in r for r in assessment.blocking_reasons)

        with pytest.raises(ClosureReadinessBlockedError):
            assessment.assert_ready_for_closure()

    def test_active_assistance_blocks_closure(self) -> None:
        """Active assistance commitments block closure."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=FakeInventoryChecker(count=0),
            assistance_checker=FakeAssistanceChecker(count=3),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is False
        assert any("assistance" in r and "3" in r for r in assessment.blocking_reasons)

        with pytest.raises(ClosureReadinessBlockedError):
            assessment.assert_ready_for_closure()

    def test_missing_provider_fails_closed(self) -> None:
        """Missing provider (None) must strictly block closure (fail-closed)."""
        # inventory_checker is missing
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=None,
            assistance_checker=FakeAssistanceChecker(count=0),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is False
        assert any("not configured" in r for r in assessment.blocking_reasons)

        with pytest.raises(ClosureReadinessBlockedError):
            assessment.assert_ready_for_closure()

    def test_provider_exception_fails_closed(self) -> None:
        """Provider throwing an exception must strictly block closure (fail-closed)."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=FakeInventoryChecker(count=0),
            assistance_checker=FakeAssistanceChecker(should_error=True),
        )

        assessment = evaluator.evaluate_closure_readiness(uuid4(), is_branch=True)
        assert assessment.is_closure_ready is False
        assert any("raised exception" in r for r in assessment.blocking_reasons)

        with pytest.raises(ClosureReadinessBlockedError):
            assessment.assert_ready_for_closure()

    def test_organization_closure_blocked_by_active_branches(self) -> None:
        """Organization closure is blocked if any child branch is active."""
        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=FakeVolunteerChecker(count=0),
            inventory_checker=FakeInventoryChecker(count=0),
            assistance_checker=FakeAssistanceChecker(count=0),
        )

        assessment = evaluator.evaluate_closure_readiness(
            uuid4(), is_branch=False, active_branches_count=2
        )
        assert assessment.is_closure_ready is False
        assert any(
            "2 active or open branch(es)" in r for r in assessment.blocking_reasons
        )

        with pytest.raises(ClosureReadinessBlockedError):
            assessment.assert_ready_for_closure()
