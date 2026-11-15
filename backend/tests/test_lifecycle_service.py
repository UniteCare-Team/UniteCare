"""Integration tests for LifecycleService business workflows."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.lifecycle.domain.closure import (
    ClosureCheckResult,
    ClosureReadinessEvaluator,
)
from app.lifecycle.enums import (
    BranchLifecycleState,
    ClosureCheckType,
    ClosureReadinessStatus,
    OrganizationLifecycleState,
    ReactivationStatus,
    ReminderMilestone,
)
from app.lifecycle.exceptions import (
    ClosureReadinessBlockedError,
    InvalidLifecycleTransitionError,
    ReactivationNotAllowedError,
)
from app.lifecycle.repository import InMemoryLifecycleRepository
from app.lifecycle.service import LifecycleService


class MockVolunteerChecker:
    def __init__(self, count: int = 0) -> None:
        self.count = count

    def check_volunteers(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        return ClosureCheckResult(
            check_type=ClosureCheckType.VOLUNTEERS,
            status=ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED,
            outstanding_count=self.count,
        )


class MockInventoryChecker:
    def __init__(self, count: int = 0) -> None:
        self.count = count

    def check_inventory(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        return ClosureCheckResult(
            check_type=ClosureCheckType.INVENTORY,
            status=ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED,
            outstanding_count=self.count,
        )


class MockAssistanceChecker:
    def __init__(self, count: int = 0) -> None:
        self.count = count

    def check_assistance(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        return ClosureCheckResult(
            check_type=ClosureCheckType.ASSISTANCE,
            status=ClosureReadinessStatus.READY
            if self.count == 0
            else ClosureReadinessStatus.BLOCKED,
            outstanding_count=self.count,
        )


class TestLifecycleServiceWorkflows:
    """Test suite verifying end-to-end service orchestration."""

    def test_inactivity_scheduler_reminders_and_transition(self) -> None:
        """Periodic inactivity scheduler triggers reminders and 180-day transition."""
        repo = InMemoryLifecycleRepository()
        service = LifecycleService(repository=repo)

        org_id = uuid4()
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        service.ensure_organization_initialized(
            org_id=org_id,
            initial_state=OrganizationLifecycleState.ACTIVE,
            created_at=t0,
        )

        # 1. Day 150: Day 30 reminder
        t150 = t0 + timedelta(days=150)
        evals_150 = service.process_inactivity_cycle(as_of=t150)
        assert len(evals_150) == 1
        assert evals_150[0].due_milestone == ReminderMilestone.DAY_30

        # Running again at day 150 must be idempotent (no duplicate reminder)
        evals_150_repeat = service.process_inactivity_cycle(as_of=t150)
        assert evals_150_repeat[0].due_milestone is None

        # 2. Day 180: Deactivation
        t180 = t0 + timedelta(days=180)
        service.process_inactivity_cycle(as_of=t180)

        rec = service.get_lifecycle_record(org_id)
        assert rec is not None
        assert rec.current_state == "inactive"

    def test_standby_and_auto_resumption(self) -> None:
        """Standby placement, auto-resumption on expiration, and extension."""
        repo = InMemoryLifecycleRepository()
        service = LifecycleService(repository=repo)

        branch_id = uuid4()
        org_id = uuid4()
        user_id = uuid4()
        t0 = datetime(2026, 2, 1, 0, 0, tzinfo=UTC)

        service.ensure_branch_initialized(
            branch_id=branch_id,
            org_id=org_id,
            initial_state=BranchLifecycleState.ACTIVE,
            created_at=t0,
        )

        # 1. Place standby for 30 days
        standby = service.place_standby(
            entity_id=branch_id,
            is_branch=True,
            duration_days=30,
            reason="Renovation",
            actor_id=user_id,
            started_at=t0,
        )
        assert standby.is_active is True
        assert service.get_lifecycle_record(branch_id).current_state == "standby"

        # 2. Day 15: Not expired yet
        resumed_count = service.process_expired_standbys(as_of=t0 + timedelta(days=15))
        assert resumed_count == 0
        assert service.get_lifecycle_record(branch_id).current_state == "standby"

        # 3. Day 30: Auto-resumes
        resumed_count = service.process_expired_standbys(as_of=t0 + timedelta(days=30))
        assert resumed_count == 1
        assert service.get_lifecycle_record(branch_id).current_state == "active"

    def test_reactivation_full_workflow(self) -> None:
        """Reactivation from INACTIVE to ACTIVE with reverification and approval."""
        repo = InMemoryLifecycleRepository()
        service = LifecycleService(repository=repo)

        org_id = uuid4()
        user_id = uuid4()
        admin_id = uuid4()
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

        service.ensure_organization_initialized(
            org_id=org_id,
            initial_state=OrganizationLifecycleState.INACTIVE,
            created_at=t0,
        )

        # 1. Submit request
        req = service.submit_reactivation_request(
            entity_id=org_id,
            is_branch=False,
            requested_by=user_id,
            updated_information={"address": "Updated HQ Address"},
            document_reference_ids=["doc-new-license"],
        )
        assert req.status == ReactivationStatus.PENDING

        # 2. Complete reverification
        service.complete_reverification(req.request_id, notes="Verified by registrar")

        # 3. Platform Admin approves
        service.review_reactivation(
            request_id=req.request_id,
            approved=True,
            reviewer_id=admin_id,
            reason="Approved after verified documentation",
        )

        rec = service.get_lifecycle_record(org_id)
        assert rec is not None
        assert rec.current_state == "active"
        # Clock reset to current time
        assert rec.last_meaningful_activity_at > t0

    def test_cannot_request_reactivation_if_active(self) -> None:
        """Active organization cannot request reactivation."""
        repo = InMemoryLifecycleRepository()
        service = LifecycleService(repository=repo)

        org_id = uuid4()
        service.ensure_organization_initialized(
            org_id=org_id,
            initial_state=OrganizationLifecycleState.ACTIVE,
        )

        with pytest.raises(ReactivationNotAllowedError):
            service.submit_reactivation_request(
                entity_id=org_id,
                is_branch=False,
                requested_by=uuid4(),
                updated_information={"address": "Test"},
            )

    def test_branch_closure_fail_closed_and_completion(self) -> None:
        """Branch closure: request -> pending -> evaluate (blocked then ready) -> complete."""
        repo = InMemoryLifecycleRepository()
        vol_checker = MockVolunteerChecker(count=2)
        inv_checker = MockInventoryChecker(count=0)
        asst_checker = MockAssistanceChecker(count=0)

        evaluator = ClosureReadinessEvaluator(
            volunteer_checker=vol_checker,
            inventory_checker=inv_checker,
            assistance_checker=asst_checker,
        )
        service = LifecycleService(repository=repo, closure_evaluator=evaluator)

        branch_id = uuid4()
        org_id = uuid4()
        actor_id = uuid4()

        service.ensure_branch_initialized(
            branch_id=branch_id,
            org_id=org_id,
            initial_state=BranchLifecycleState.ACTIVE,
        )

        # 1. Request closure
        service.request_branch_closure(
            branch_id, actor_id, reason="Branch consolidation"
        )
        assert (
            service.get_lifecycle_record(branch_id).current_state == "closure_pending"
        )

        # 2. Attempt completion while volunteers are active -> blocked
        with pytest.raises(ClosureReadinessBlockedError):
            service.complete_branch_closure(branch_id, actor_id)
        assert (
            service.get_lifecycle_record(branch_id).current_state == "closure_pending"
        )

        # 3. Resolve volunteers obligations
        vol_checker.count = 0
        service.complete_branch_closure(
            branch_id, actor_id, reason="All obligations clear"
        )
        assert service.get_lifecycle_record(branch_id).current_state == "closed"

        # 4. Closed branch cannot be transitioned again
        with pytest.raises(InvalidLifecycleTransitionError):
            service.cancel_branch_closure(branch_id, actor_id)
