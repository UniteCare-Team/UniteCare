"""Unit tests for Organization and Branch lifecycle state machines."""

import pytest

from app.lifecycle.domain.state_machine import (
    BranchStateMachine,
    OrganizationStateMachine,
    TransitionContext,
)
from app.lifecycle.enums import BranchLifecycleState, OrganizationLifecycleState
from app.lifecycle.exceptions import (
    ApprovalRequiredError,
    InvalidLifecycleTransitionError,
    TerminalLifecycleStateError,
)

# ==============================================================================
# Organization State Machine Tests
# ==============================================================================


class TestOrganizationStateMachine:
    """Test suite verifying organization transition policies."""

    @pytest.mark.parametrize(
        ("from_state", "to_state"),
        [
            (
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.ACTIVE,
            ),
            (OrganizationLifecycleState.ACTIVE, OrganizationLifecycleState.STANDBY),
            (OrganizationLifecycleState.ACTIVE, OrganizationLifecycleState.INACTIVE),
            (OrganizationLifecycleState.ACTIVE, OrganizationLifecycleState.SUSPENDED),
            (OrganizationLifecycleState.ACTIVE, OrganizationLifecycleState.CLOSED),
            (OrganizationLifecycleState.STANDBY, OrganizationLifecycleState.ACTIVE),
            (OrganizationLifecycleState.STANDBY, OrganizationLifecycleState.SUSPENDED),
            (OrganizationLifecycleState.STANDBY, OrganizationLifecycleState.CLOSED),
            (OrganizationLifecycleState.INACTIVE, OrganizationLifecycleState.ACTIVE),
            (OrganizationLifecycleState.INACTIVE, OrganizationLifecycleState.SUSPENDED),
            (OrganizationLifecycleState.INACTIVE, OrganizationLifecycleState.CLOSED),
            (OrganizationLifecycleState.SUSPENDED, OrganizationLifecycleState.ACTIVE),
            (OrganizationLifecycleState.SUSPENDED, OrganizationLifecycleState.CLOSED),
        ],
    )
    def test_valid_transitions_structural_reachability(
        self,
        from_state: OrganizationLifecycleState,
        to_state: OrganizationLifecycleState,
    ) -> None:
        """Verify structural reachability of valid organization transitions."""
        assert OrganizationStateMachine.can_transition(from_state, to_state) is True

    @pytest.mark.parametrize(
        ("from_state", "to_state"),
        [
            # From pending_activation, only active is allowed
            (
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.STANDBY,
            ),
            (
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.INACTIVE,
            ),
            (
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.SUSPENDED,
            ),
            (
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.CLOSED,
            ),
            # From active, cannot jump to pending_activation
            (
                OrganizationLifecycleState.ACTIVE,
                OrganizationLifecycleState.PENDING_ACTIVATION,
            ),
            # From standby, cannot jump to pending_activation or inactive directly without resuming
            (
                OrganizationLifecycleState.STANDBY,
                OrganizationLifecycleState.PENDING_ACTIVATION,
            ),
            (OrganizationLifecycleState.STANDBY, OrganizationLifecycleState.INACTIVE),
            # From inactive, cannot jump to standby or pending_activation
            (
                OrganizationLifecycleState.INACTIVE,
                OrganizationLifecycleState.PENDING_ACTIVATION,
            ),
            (OrganizationLifecycleState.INACTIVE, OrganizationLifecycleState.STANDBY),
            # From suspended, cannot jump to standby, inactive, or pending_activation
            (
                OrganizationLifecycleState.SUSPENDED,
                OrganizationLifecycleState.PENDING_ACTIVATION,
            ),
            (OrganizationLifecycleState.SUSPENDED, OrganizationLifecycleState.STANDBY),
            (OrganizationLifecycleState.SUSPENDED, OrganizationLifecycleState.INACTIVE),
        ],
    )
    def test_invalid_transitions_structural_rejection(
        self,
        from_state: OrganizationLifecycleState,
        to_state: OrganizationLifecycleState,
    ) -> None:
        """Verify structural rejection of invalid organization transitions."""
        assert OrganizationStateMachine.can_transition(from_state, to_state) is False
        with pytest.raises(InvalidLifecycleTransitionError) as exc_info:
            OrganizationStateMachine.validate_transition(from_state, to_state)
        assert exc_info.value.current_state == from_state.value
        assert exc_info.value.target_state == to_state.value

    @pytest.mark.parametrize("target_state", list(OrganizationLifecycleState))
    def test_terminal_closed_state_rejects_all_transitions(
        self, target_state: OrganizationLifecycleState
    ) -> None:
        """Verify CLOSED is strictly terminal for organizations."""
        assert (
            OrganizationStateMachine.can_transition(
                OrganizationLifecycleState.CLOSED, target_state
            )
            is False
        )
        with pytest.raises(TerminalLifecycleStateError):
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.CLOSED, target_state
            )

    def test_pending_activation_requires_approval(self) -> None:
        """Pending activation requires explicit approval to become active."""
        # Without approval -> raises ApprovalRequiredError
        with pytest.raises(ApprovalRequiredError):
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.PENDING_ACTIVATION,
                OrganizationLifecycleState.ACTIVE,
                context=TransitionContext(is_approved=False),
            )

        # With approval -> succeeds
        OrganizationStateMachine.validate_transition(
            OrganizationLifecycleState.PENDING_ACTIVATION,
            OrganizationLifecycleState.ACTIVE,
            context=TransitionContext(is_approved=True),
        )

    def test_inactive_requires_reverification_and_approval(self) -> None:
        """Reactivation of inactive organization requires explicit approval."""
        with pytest.raises(ApprovalRequiredError):
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.INACTIVE,
                OrganizationLifecycleState.ACTIVE,
                context=TransitionContext(is_approved=False),
            )

        OrganizationStateMachine.validate_transition(
            OrganizationLifecycleState.INACTIVE,
            OrganizationLifecycleState.ACTIVE,
            context=TransitionContext(is_approved=True),
        )

    def test_suspended_requires_approval_to_activate(self) -> None:
        """Lifting suspension requires authorized review and approval."""
        with pytest.raises(ApprovalRequiredError):
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.SUSPENDED,
                OrganizationLifecycleState.ACTIVE,
                context=TransitionContext(is_approved=False),
            )

        OrganizationStateMachine.validate_transition(
            OrganizationLifecycleState.SUSPENDED,
            OrganizationLifecycleState.ACTIVE,
            context=TransitionContext(is_approved=True),
        )

    def test_closure_requires_closure_readiness(self) -> None:
        """Organization closure requires verified closure readiness."""
        with pytest.raises(InvalidLifecycleTransitionError):
            OrganizationStateMachine.validate_transition(
                OrganizationLifecycleState.ACTIVE,
                OrganizationLifecycleState.CLOSED,
                context=TransitionContext(is_closure_ready=False),
            )

        OrganizationStateMachine.validate_transition(
            OrganizationLifecycleState.ACTIVE,
            OrganizationLifecycleState.CLOSED,
            context=TransitionContext(is_closure_ready=True),
        )


# ==============================================================================
# Branch State Machine Tests
# ==============================================================================


class TestBranchStateMachine:
    """Test suite verifying branch transition policies."""

    @pytest.mark.parametrize(
        ("from_state", "to_state"),
        [
            (BranchLifecycleState.ACTIVE, BranchLifecycleState.STANDBY),
            (BranchLifecycleState.ACTIVE, BranchLifecycleState.INACTIVE),
            (BranchLifecycleState.ACTIVE, BranchLifecycleState.SUSPENDED),
            (BranchLifecycleState.ACTIVE, BranchLifecycleState.CLOSURE_PENDING),
            (BranchLifecycleState.STANDBY, BranchLifecycleState.ACTIVE),
            (BranchLifecycleState.STANDBY, BranchLifecycleState.SUSPENDED),
            (BranchLifecycleState.STANDBY, BranchLifecycleState.CLOSURE_PENDING),
            (BranchLifecycleState.INACTIVE, BranchLifecycleState.ACTIVE),
            (BranchLifecycleState.INACTIVE, BranchLifecycleState.SUSPENDED),
            (BranchLifecycleState.INACTIVE, BranchLifecycleState.CLOSURE_PENDING),
            (BranchLifecycleState.SUSPENDED, BranchLifecycleState.ACTIVE),
            (BranchLifecycleState.SUSPENDED, BranchLifecycleState.CLOSURE_PENDING),
            (BranchLifecycleState.CLOSURE_PENDING, BranchLifecycleState.ACTIVE),
            (BranchLifecycleState.CLOSURE_PENDING, BranchLifecycleState.CLOSED),
        ],
    )
    def test_valid_branch_transitions_reachability(
        self,
        from_state: BranchLifecycleState,
        to_state: BranchLifecycleState,
    ) -> None:
        """Verify structural reachability of valid branch transitions."""
        assert BranchStateMachine.can_transition(from_state, to_state) is True

    @pytest.mark.parametrize(
        ("from_state", "to_state"),
        [
            # A branch cannot jump directly to CLOSED from active/standby/inactive/suspended
            (BranchLifecycleState.ACTIVE, BranchLifecycleState.CLOSED),
            (BranchLifecycleState.STANDBY, BranchLifecycleState.CLOSED),
            (BranchLifecycleState.INACTIVE, BranchLifecycleState.CLOSED),
            (BranchLifecycleState.SUSPENDED, BranchLifecycleState.CLOSED),
            # Cannot jump from standby to inactive directly
            (BranchLifecycleState.STANDBY, BranchLifecycleState.INACTIVE),
            # Cannot jump from inactive to standby directly
            (BranchLifecycleState.INACTIVE, BranchLifecycleState.STANDBY),
            # Cannot jump from closure_pending to standby, inactive, or suspended
            (BranchLifecycleState.CLOSURE_PENDING, BranchLifecycleState.STANDBY),
            (BranchLifecycleState.CLOSURE_PENDING, BranchLifecycleState.INACTIVE),
            (BranchLifecycleState.CLOSURE_PENDING, BranchLifecycleState.SUSPENDED),
        ],
    )
    def test_invalid_branch_transitions_rejection(
        self,
        from_state: BranchLifecycleState,
        to_state: BranchLifecycleState,
    ) -> None:
        """Verify rejection of invalid branch transitions."""
        assert BranchStateMachine.can_transition(from_state, to_state) is False
        with pytest.raises(InvalidLifecycleTransitionError):
            BranchStateMachine.validate_transition(from_state, to_state)

    @pytest.mark.parametrize("target_state", list(BranchLifecycleState))
    def test_terminal_closed_branch_rejects_all_transitions(
        self, target_state: BranchLifecycleState
    ) -> None:
        """Verify CLOSED is strictly terminal for branches."""
        assert (
            BranchStateMachine.can_transition(BranchLifecycleState.CLOSED, target_state)
            is False
        )
        with pytest.raises(TerminalLifecycleStateError):
            BranchStateMachine.validate_transition(
                BranchLifecycleState.CLOSED, target_state
            )

    def test_branch_must_enter_closure_pending_before_closed(self) -> None:
        """Branch must enter closure_pending before reaching closed."""
        with pytest.raises(InvalidLifecycleTransitionError) as exc_info:
            BranchStateMachine.validate_transition(
                BranchLifecycleState.ACTIVE,
                BranchLifecycleState.CLOSED,
            )
        assert "closure_pending" in str(exc_info.value)

    def test_branch_closure_requires_readiness(self) -> None:
        """Branch closure from closure_pending requires verified readiness."""
        with pytest.raises(InvalidLifecycleTransitionError) as exc_info:
            BranchStateMachine.validate_transition(
                BranchLifecycleState.CLOSURE_PENDING,
                BranchLifecycleState.CLOSED,
                context=TransitionContext(is_closure_ready=False),
            )
        assert "obligation checks" in str(exc_info.value)

        # When readiness is satisfied -> allowed
        BranchStateMachine.validate_transition(
            BranchLifecycleState.CLOSURE_PENDING,
            BranchLifecycleState.CLOSED,
            context=TransitionContext(is_closure_ready=True),
        )

    def test_branch_closure_cancellation(self) -> None:
        """A branch in closure_pending can return to active if closure is cancelled."""
        BranchStateMachine.validate_transition(
            BranchLifecycleState.CLOSURE_PENDING,
            BranchLifecycleState.ACTIVE,
        )

    def test_inactive_branch_requires_approval(self) -> None:
        """Inactive branch reactivation requires approved reactivation."""
        with pytest.raises(ApprovalRequiredError):
            BranchStateMachine.validate_transition(
                BranchLifecycleState.INACTIVE,
                BranchLifecycleState.ACTIVE,
                context=TransitionContext(is_approved=False),
            )

        BranchStateMachine.validate_transition(
            BranchLifecycleState.INACTIVE,
            BranchLifecycleState.ACTIVE,
            context=TransitionContext(is_approved=True),
        )

    def test_suspended_branch_requires_approval(self) -> None:
        """Restoration of suspended branch requires approved restoration."""
        with pytest.raises(ApprovalRequiredError):
            BranchStateMachine.validate_transition(
                BranchLifecycleState.SUSPENDED,
                BranchLifecycleState.ACTIVE,
                context=TransitionContext(is_approved=False),
            )

        BranchStateMachine.validate_transition(
            BranchLifecycleState.SUSPENDED,
            BranchLifecycleState.ACTIVE,
            context=TransitionContext(is_approved=True),
        )
