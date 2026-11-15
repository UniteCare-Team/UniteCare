"""Domain exceptions for the UniteCare lifecycle system.

These exceptions represent business rule violations and are framework-agnostic.
"""


class LifecycleError(Exception):
    """Base exception for all lifecycle domain errors."""

    code: str = "lifecycle_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class InvalidLifecycleTransitionError(LifecycleError):
    """Raised when an invalid state transition is attempted."""

    code = "invalid_lifecycle_transition"

    def __init__(
        self,
        entity_type: str,
        current_state: str,
        target_state: str,
        reason: str | None = None,
    ) -> None:
        msg = f"Cannot transition {entity_type} from '{current_state}' to '{target_state}'."
        if reason:
            msg = f"{msg} Reason: {reason}"
        super().__init__(msg)
        self.entity_type = entity_type
        self.current_state = current_state
        self.target_state = target_state
        self.reason = reason


class TerminalLifecycleStateError(LifecycleError):
    """Raised when attempting any state transition from a terminal (closed) state."""

    code = "terminal_lifecycle_state"

    def __init__(self, entity_type: str, entity_id: str) -> None:
        super().__init__(
            f"{entity_type} '{entity_id}' is in terminal CLOSED state and cannot be transitioned."
        )
        self.entity_type = entity_type
        self.entity_id = entity_id


class ApprovalRequiredError(LifecycleError):
    """Raised when a lifecycle transition requires approval that has not been granted."""

    code = "approval_required"


class StandbyDurationExceededError(LifecycleError):
    """Raised when requested standby duration exceeds allowed limits."""

    code = "standby_duration_exceeded"


class StandbyExtensionNotAllowedError(LifecycleError):
    """Raised when a standby extension cannot be granted."""

    code = "standby_extension_not_allowed"


class ReactivationNotAllowedError(LifecycleError):
    """Raised when an entity cannot request or receive reactivation."""

    code = "reactivation_not_allowed"


class ClosureReadinessBlockedError(LifecycleError):
    """Raised when branch or organization closure is blocked due to unfulfilled obligations or errors."""

    code = "closure_readiness_blocked"

    def __init__(
        self, entity_type: str, entity_id: str, blocking_reasons: list[str]
    ) -> None:
        reasons_str = "; ".join(blocking_reasons)
        super().__init__(
            f"Cannot close {entity_type} '{entity_id}'. Outstanding obligations or errors: {reasons_str}"
        )
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.blocking_reasons = blocking_reasons


class DuplicateActivityEventError(LifecycleError):
    """Raised when an activity event has already been processed (idempotency check)."""

    code = "duplicate_activity_event"


class UnauthorizedLifecycleActionError(LifecycleError):
    """Raised when an actor lacks the required role or scope for a lifecycle operation."""

    code = "unauthorized_lifecycle_action"
