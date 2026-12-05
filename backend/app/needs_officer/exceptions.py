"""Domain exceptions for the WP7 Needs Officer Workspace."""


class NeedsOfficerError(Exception):
    """Base domain exception for the Needs Officer Workspace."""


class NeedsOfficerAuthorizationError(NeedsOfficerError):
    """Raised when the caller lacks NGO/branch or officer workspace permissions."""


class NeedsOfficerRestrictedAccountError(NeedsOfficerAuthorizationError):
    """Raised when a restricted account attempts a mutating officer operation."""


class NeedsOfficerNotFoundError(NeedsOfficerError):
    """Raised when a requested submission, group, draft, or collaboration request does not exist."""


class NeedsOfficerValidationError(NeedsOfficerError):
    """Raised on invalid form inputs, category/skill mismatches, or missing required fields."""


class NeedsOfficerConflictError(NeedsOfficerError):
    """Raised on conflicting state transitions or duplicate linkages."""
