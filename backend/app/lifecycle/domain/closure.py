"""Domain model and evaluation engine for branch closure readiness.

Enforces strict FAIL-CLOSED policy:
Closure is blocked if any obligation provider is missing, unavailable,
returns an error, or detects outstanding active responsibilities.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.lifecycle.enums import ClosureCheckType, ClosureReadinessStatus
from app.lifecycle.exceptions import ClosureReadinessBlockedError


@dataclass(frozen=True, slots=True)
class ClosureCheckResult:
    """Result of an individual obligation check."""

    check_type: ClosureCheckType
    status: ClosureReadinessStatus
    outstanding_count: int = 0
    details: str = ""
    error_message: str | None = None

    @property
    def is_ready(self) -> bool:
        """Return True only if check is strictly READY with 0 outstanding obligations."""
        return (
            self.status == ClosureReadinessStatus.READY
            and self.outstanding_count == 0
            and self.error_message is None
        )


@dataclass(frozen=True, slots=True)
class ClosureAssessment:
    """Consolidated closure readiness assessment across all mandatory categories."""

    entity_id: UUID
    is_branch: bool
    evaluated_at: datetime
    results: dict[ClosureCheckType, ClosureCheckResult] = field(default_factory=dict)
    active_branches_count: int = 0  # Relevant for organization-level closure

    @property
    def is_closure_ready(self) -> bool:
        """Return True only if all mandatory obligation checks are strictly satisfied.

        Strict Fail-Closed Rule:
        - Must contain all mandatory checks (VOLUNTEERS, INVENTORY, ASSISTANCE).
        - Every check must be strictly READY.
        - For organizations, active_branches_count must be 0.
        """
        required_checks = {
            ClosureCheckType.VOLUNTEERS,
            ClosureCheckType.INVENTORY,
            ClosureCheckType.ASSISTANCE,
        }

        # If any check type is missing, fail-closed
        if not required_checks.issubset(self.results.keys()):
            return False

        # If any check is not ready, fail-closed
        if not all(res.is_ready for res in self.results.values()):
            return False

        # For organization closure, cannot close while branches remain active
        if not self.is_branch:
            return self.active_branches_count == 0

        return True

    @property
    def blocking_reasons(self) -> list[str]:
        """Compile detailed human-readable blocking reasons for any unmet conditions."""
        reasons: list[str] = []

        required_checks = [
            ClosureCheckType.VOLUNTEERS,
            ClosureCheckType.INVENTORY,
            ClosureCheckType.ASSISTANCE,
        ]

        for check_type in required_checks:
            result = self.results.get(check_type)
            if result is None:
                reasons.append(
                    f"Mandatory obligation provider '{check_type.value}' is not configured (fail-closed)."
                )
            elif result.status == ClosureReadinessStatus.ERROR:
                reasons.append(
                    f"Check '{check_type.value}' failed with error: {result.error_message or 'Provider unavailable'}."
                )
            elif (
                result.status == ClosureReadinessStatus.BLOCKED
                or result.outstanding_count > 0
            ):
                reasons.append(
                    f"Check '{check_type.value}' has {result.outstanding_count} outstanding obligations: {result.details}."
                )

        if not self.is_branch and self.active_branches_count > 0:
            reasons.append(
                f"Organization has {self.active_branches_count} active or open branch(es). All branches must be closed first."
            )

        return reasons

    def assert_ready_for_closure(self) -> None:
        """Assert that closure is safe, raising ClosureReadinessBlockedError if not."""
        if not self.is_closure_ready:
            raise ClosureReadinessBlockedError(
                entity_type="Branch" if self.is_branch else "Organization",
                entity_id=str(self.entity_id),
                blocking_reasons=self.blocking_reasons,
            )


@runtime_checkable
class VolunteerObligationChecker(Protocol):
    """Integration protocol for checking active volunteer assignments."""

    def check_volunteers(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        """Check for active volunteer memberships/assignments."""
        ...


@runtime_checkable
class InventoryObligationChecker(Protocol):
    """Integration protocol for checking inventory stock and reservations."""

    def check_inventory(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        """Check for outstanding inventory reservations or stock."""
        ...


@runtime_checkable
class AssistanceObligationChecker(Protocol):
    """Integration protocol for checking active assistance commitments."""

    def check_assistance(self, entity_id: UUID, is_branch: bool) -> ClosureCheckResult:
        """Check for active assistance workflows or open distribution needs."""
        ...


class ClosureReadinessEvaluator:
    """Evaluates closure readiness by querying registered obligation providers.

    Guarantees FAIL-CLOSED behavior if providers are missing, raise exceptions,
    or return unresolved commitments.
    """

    def __init__(
        self,
        volunteer_checker: VolunteerObligationChecker | None = None,
        inventory_checker: InventoryObligationChecker | None = None,
        assistance_checker: AssistanceObligationChecker | None = None,
    ) -> None:
        self.volunteer_checker = volunteer_checker
        self.inventory_checker = inventory_checker
        self.assistance_checker = assistance_checker

    def evaluate_closure_readiness(
        self,
        entity_id: UUID,
        is_branch: bool,
        active_branches_count: int = 0,
        as_of: datetime | None = None,
    ) -> ClosureAssessment:
        """Execute all closure checks with fail-closed error handling."""
        eval_time = as_of or datetime.now(UTC)
        results: dict[ClosureCheckType, ClosureCheckResult] = {}

        # 1. Volunteer Obligations Check
        results[ClosureCheckType.VOLUNTEERS] = self._run_check(
            ClosureCheckType.VOLUNTEERS,
            self.volunteer_checker,
            lambda checker: checker.check_volunteers(entity_id, is_branch),
        )

        # 2. Inventory Obligations Check
        results[ClosureCheckType.INVENTORY] = self._run_check(
            ClosureCheckType.INVENTORY,
            self.inventory_checker,
            lambda checker: checker.check_inventory(entity_id, is_branch),
        )

        # 3. Assistance Commitments Check
        results[ClosureCheckType.ASSISTANCE] = self._run_check(
            ClosureCheckType.ASSISTANCE,
            self.assistance_checker,
            lambda checker: checker.check_assistance(entity_id, is_branch),
        )

        return ClosureAssessment(
            entity_id=entity_id,
            is_branch=is_branch,
            evaluated_at=eval_time,
            results=results,
            active_branches_count=active_branches_count,
        )

    def _run_check(
        self,
        check_type: ClosureCheckType,
        checker: object | None,
        check_func: Callable[[object], ClosureCheckResult],
    ) -> ClosureCheckResult:
        """Safely execute a check, returning ERROR (fail-closed) on missing checker or exception."""
        if checker is None:
            return ClosureCheckResult(
                check_type=check_type,
                status=ClosureReadinessStatus.ERROR,
                error_message=f"Provider for '{check_type.value}' is not configured.",
            )

        try:
            result = check_func(checker)
            if not isinstance(result, ClosureCheckResult):
                return ClosureCheckResult(
                    check_type=check_type,
                    status=ClosureReadinessStatus.ERROR,
                    error_message=f"Provider for '{check_type.value}' returned an invalid response contract.",
                )
            return result
        except Exception as exc:  # noqa: BLE001
            return ClosureCheckResult(
                check_type=check_type,
                status=ClosureReadinessStatus.ERROR,
                error_message=f"Provider check raised exception: {exc}",
            )
