"""Domain exceptions for organizations and branches (WP6-A)."""


class OrganizationError(Exception):
    """Base exception for all organization domain errors."""


class OrganizationNotFoundError(OrganizationError):
    """Raised when an organization cannot be found by ID or slug."""


class DuplicateOrganizationSlugError(OrganizationError):
    """Raised when attempting to create or update an organization with an existing slug."""


class DuplicateOrganizationRegistrationError(OrganizationError):
    """Raised when an organization with the same registration number already exists."""


class BranchNotFoundError(OrganizationError):
    """Raised when a branch cannot be found by ID or code within an organization."""


class DuplicateBranchCodeError(OrganizationError):
    """Raised when a branch code already exists within the same organization."""


class HeadquartersAlreadyExistsError(OrganizationError):
    """Raised when setting a branch as headquarters if an HQ branch already exists."""


class InvalidBranchOperationalStatusError(OrganizationError):
    """Raised when an invalid operational status transition is attempted."""


class OrganizationAccessDeniedError(OrganizationError):
    """Raised when a principal attempts an unauthorized organization operation."""


class BranchAccessDeniedError(OrganizationError):
    """Raised when a principal attempts an unauthorized branch operation."""


class RestrictedAccountMutationError(OrganizationError):
    """Raised when an account in restricted standing attempts a mutation."""
