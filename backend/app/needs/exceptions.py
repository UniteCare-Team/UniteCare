"""Domain exceptions for Community Needs and Collaboration workflows."""


class NeedsError(Exception):
    """Base exception for community needs domain errors."""


class NeedNotFoundError(NeedsError):
    """Raised when a community need does not exist."""


class CollaborationNotFoundError(NeedsError):
    """Raised when a need collaboration record does not exist."""


class NeedsAuthorizationError(NeedsError):
    """Raised when the caller lacks organization, branch, or role authorization."""


class RestrictedNeedsMutationError(NeedsAuthorizationError):
    """Raised when a restricted account attempts a mutating needs operation."""


class DuplicateCollaborationRequestError(NeedsError):
    """Raised when an NGO already has an open/active collaboration on the need."""


class NeedNotEligibleError(NeedsError):
    """Raised when a need is no longer accepting collaboration requests."""


class InvalidCollaborationTransitionError(NeedsError):
    """Raised when an invalid collaboration state transition is attempted."""


class NeedsValidationError(NeedsError):
    """Raised when domain input validation fails."""


class NeedAlreadyClaimedError(NeedsError):
    """Raised when an NGO attempts to accept a need already claimed by another NGO."""


class NeedsRateLimitError(NeedsError):
    """Raised when a caller exceeds controlled submission rate limits."""
