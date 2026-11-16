"""State machines and transition policies for organizations and branches.

Enforces valid lifecycle transitions, prevents invalid movements, guards
terminal states, and asserts mandatory approval and closure-readiness conditions.
"""

from dataclasses import dataclass
from typing import ClassVar

from app.lifecycle.enums import BranchLifecycleState, OrganizationLifecycleState
from app.lifecycle.exceptions import (
    ApprovalRequiredError,
    InvalidLifecycleTransitionError,
    TerminalLifecycleStateError,
)


@dataclass(frozen=True, slots=True)
class TransitionContext:
    """Context accompanying a lifecycle transition attempt."""

    actor_id: str | None = None
    is_approved: bool = False
    is_closure_ready: bool = False
    reason: str | None = None


class OrganizationStateMachine:
    """State machine governing NGO Organization (and Headquarters) lifecycle.

    Canonical states:
    - pending_activation -> active (only with approval)
    - active -> standby, inactive, suspended, closed (closure readiness required)
    - standby -> active, suspended, closed (closure readiness required)
    - inactive -> active (only with reverification & approval), suspended, closed (closure readiness required)
    - suspended -> active (only with approval), closed (closure readiness required)
    - closed -> terminal (no transitions allowed)
    """

    ALLOWED_TRANSITIONS: ClassVar[
        dict[OrganizationLifecycleState, frozenset[OrganizationLifecycleState]]
    ] = {
        OrganizationLifecycleState.PENDING_ACTIVATION: frozenset(
            {OrganizationLifecycleState.ACTIVE}
        ),
        OrganizationLifecycleState.ACTIVE: frozenset(
            {
                OrganizationLifecycleState.STANDBY,
                OrganizationLifecycleState.INACTIVE,
                OrganizationLifecycleState.SUSPENDED,
                OrganizationLifecycleState.CLOSED,
            }
        ),
        OrganizationLifecycleState.STANDBY: frozenset(
            {
                OrganizationLifecycleState.ACTIVE,
                OrganizationLifecycleState.SUSPENDED,
                OrganizationLifecycleState.CLOSED,
            }
        ),
        OrganizationLifecycleState.INACTIVE: frozenset(
            {
                OrganizationLifecycleState.ACTIVE,
                OrganizationLifecycleState.SUSPENDED,
                OrganizationLifecycleState.CLOSED,
            }
        ),
        OrganizationLifecycleState.SUSPENDED: frozenset(
            {
                OrganizationLifecycleState.ACTIVE,
                OrganizationLifecycleState.CLOSED,
            }
        ),
        OrganizationLifecycleState.CLOSED: frozenset(),
    }

    @classmethod
    def can_transition(
        cls,
        current_state: OrganizationLifecycleState,
        target_state: OrganizationLifecycleState,
    ) -> bool:
        """Check if target_state is structurally reachable from current_state."""
        if current_state.is_terminal:
            return False
        return target_state in cls.ALLOWED_TRANSITIONS.get(current_state, frozenset())

    @classmethod
    def validate_transition(
        cls,
        current_state: OrganizationLifecycleState,
        target_state: OrganizationLifecycleState,
        context: TransitionContext | None = None,
        entity_id: str = "unknown",
    ) -> None:
        """Validate state transition rules and guard conditions.

        Raises:
            TerminalLifecycleStateError: If current state is CLOSED.
            InvalidLifecycleTransitionError: If the transition is structurally disallowed.
            ApprovalRequiredError: If the transition requires explicit approval not provided.
        """
        if current_state.is_terminal:
            raise TerminalLifecycleStateError("Organization", entity_id)

        if not cls.can_transition(current_state, target_state):
            raise InvalidLifecycleTransitionError(
                entity_type="Organization",
                current_state=current_state.value,
                target_state=target_state.value,
                reason="Transition path is not permitted by domain policy.",
            )

        ctx = context or TransitionContext()

        # Rule: pending_activation -> active requires explicit approval
        if (
            current_state == OrganizationLifecycleState.PENDING_ACTIVATION
            and target_state == OrganizationLifecycleState.ACTIVE
            and not ctx.is_approved
        ):
            raise ApprovalRequiredError(
                f"Organization '{entity_id}' cannot become active without verification and approval."
            )

        # Rule: inactive -> active requires reverification and approval
        if (
            current_state == OrganizationLifecycleState.INACTIVE
            and target_state == OrganizationLifecycleState.ACTIVE
            and not ctx.is_approved
        ):
            raise ApprovalRequiredError(
                f"Reactivation of inactive organization '{entity_id}' requires reverification and approval."
            )

        # Rule: suspended -> active requires authorized approval
        if (
            current_state == OrganizationLifecycleState.SUSPENDED
            and target_state == OrganizationLifecycleState.ACTIVE
            and not ctx.is_approved
        ):
            raise ApprovalRequiredError(
                f"Lifting suspension for organization '{entity_id}' requires authorized review and approval."
            )

        # Rule: closing requires closure readiness
        if (
            target_state == OrganizationLifecycleState.CLOSED
            and not ctx.is_closure_ready
        ):
            raise InvalidLifecycleTransitionError(
                entity_type="Organization",
                current_state=current_state.value,
                target_state=target_state.value,
                reason="Organization closure requires verified closure readiness across all branches and commitments.",
            )


class BranchStateMachine:
    """State machine governing NGO Branch lifecycle.

    Canonical states:
    - active -> standby, inactive, suspended, closure_pending
    - standby -> active, suspended, closure_pending
    - inactive -> active (approval required), suspended, closure_pending
    - suspended -> active (approval required), closure_pending
    - closure_pending -> active (cancellation), closed (closure readiness satisfied)
    - closed -> terminal (no transitions allowed)

    Note: A branch CANNOT transition directly from active/standby/inactive/suspended to closed.
    It MUST pass through closure_pending before reaching closed.
    """

    ALLOWED_TRANSITIONS: ClassVar[
        dict[BranchLifecycleState, frozenset[BranchLifecycleState]]
    ] = {
        BranchLifecycleState.ACTIVE: frozenset(
            {
                BranchLifecycleState.STANDBY,
                BranchLifecycleState.INACTIVE,
                BranchLifecycleState.SUSPENDED,
                BranchLifecycleState.CLOSURE_PENDING,
            }
        ),
        BranchLifecycleState.STANDBY: frozenset(
            {
                BranchLifecycleState.ACTIVE,
                BranchLifecycleState.SUSPENDED,
                BranchLifecycleState.CLOSURE_PENDING,
            }
        ),
        BranchLifecycleState.INACTIVE: frozenset(
            {
                BranchLifecycleState.ACTIVE,
                BranchLifecycleState.SUSPENDED,
                BranchLifecycleState.CLOSURE_PENDING,
            }
        ),
        BranchLifecycleState.SUSPENDED: frozenset(
            {
                BranchLifecycleState.ACTIVE,
                BranchLifecycleState.CLOSURE_PENDING,
            }
        ),
        BranchLifecycleState.CLOSURE_PENDING: frozenset(
            {
                BranchLifecycleState.ACTIVE,
                BranchLifecycleState.CLOSED,
            }
        ),
        BranchLifecycleState.CLOSED: frozenset(),
    }

    @classmethod
    def can_transition(
        cls,
        current_state: BranchLifecycleState,
        target_state: BranchLifecycleState,
    ) -> bool:
        """Check if target_state is structurally reachable from current_state."""
        if current_state.is_terminal:
            return False
        return target_state in cls.ALLOWED_TRANSITIONS.get(current_state, frozenset())

    @classmethod
    def validate_transition(
        cls,
        current_state: BranchLifecycleState,
        target_state: BranchLifecycleState,
        context: TransitionContext | None = None,
        entity_id: str = "unknown",
    ) -> None:
        """Validate branch state transition rules and guard conditions.

        Raises:
            TerminalLifecycleStateError: If current state is CLOSED.
            InvalidLifecycleTransitionError: If the transition is structurally disallowed.
            ApprovalRequiredError: If the transition requires explicit approval not provided.
        """
        if current_state.is_terminal:
            raise TerminalLifecycleStateError("Branch", entity_id)

        if not cls.can_transition(current_state, target_state):
            reason = "Transition path is not permitted by domain policy."
            if target_state == BranchLifecycleState.CLOSED:
                reason = "A branch must enter closure_pending before reaching closed."
            raise InvalidLifecycleTransitionError(
                entity_type="Branch",
                current_state=current_state.value,
                target_state=target_state.value,
                reason=reason,
            )

        ctx = context or TransitionContext()

        # Rule: inactive -> active requires approved reactivation
        if (
            current_state == BranchLifecycleState.INACTIVE
            and target_state == BranchLifecycleState.ACTIVE
            and not ctx.is_approved
        ):
            raise ApprovalRequiredError(
                f"Reactivation of inactive branch '{entity_id}' requires approved reactivation."
            )

        # Rule: suspended -> active requires approved restoration
        if (
            current_state == BranchLifecycleState.SUSPENDED
            and target_state == BranchLifecycleState.ACTIVE
            and not ctx.is_approved
        ):
            raise ApprovalRequiredError(
                f"Restoration of suspended branch '{entity_id}' requires approved restoration process."
            )

        # Rule: closure_pending -> closed requires closure readiness verification
        if (
            current_state == BranchLifecycleState.CLOSURE_PENDING
            and target_state == BranchLifecycleState.CLOSED
            and not ctx.is_closure_ready
        ):
            raise InvalidLifecycleTransitionError(
                entity_type="Branch",
                current_state=current_state.value,
                target_state=target_state.value,
                reason="Branch closure requires all obligation checks to be verified ready.",
            )
