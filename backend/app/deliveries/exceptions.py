"""Domain exceptions for Assistance Delivery and Impact workflows."""


class DeliveryDomainError(Exception):
    """Base error for Stage F/G delivery operations."""


class DeliveryNotFoundError(DeliveryDomainError):
    """Raised when a delivery or evidence item does not exist."""


class DeliveryAuthorizationError(DeliveryDomainError):
    """Raised when the caller lacks organization, branch, role, or independent-reviewer permissions."""


class RestrictedDeliveryMutationError(DeliveryAuthorizationError):
    """Raised when a restricted, suspended, or deactivated account attempts a mutation."""


class DeliveryValidationError(DeliveryDomainError):
    """Raised on invalid input, quantity mismatch, or invalid file payload."""


class InvalidDeliveryTransitionError(DeliveryDomainError):
    """Raised on invalid lifecycle transitions or optimistic version mismatch."""


class DeliveryConflictError(DeliveryDomainError):
    """Raised on duplicate verification, over-allocation against committed contribution, or concurrency conflicts."""
