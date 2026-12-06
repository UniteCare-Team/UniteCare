"""Domain exceptions for NGO Governance, Ownership, and Invitations (WP6-C)."""


class GovernanceError(Exception):
    """Base domain exception for governance and invitation operations."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class OrganizationNotFoundError(GovernanceError):
    """Raised when an organization does not exist."""


class BranchNotFoundError(GovernanceError):
    """Raised when a branch does not exist or does not belong to the organization."""


class OrganizationNotActiveError(GovernanceError):
    """Raised when an administrative operation is attempted on an inactive/suspended organization."""


class OrganizationServiceUnavailableError(GovernanceError):
    """Raised when authoritative WP6-A organization/branch service is unconfigured or unreachable."""


class OwnerNotFoundError(GovernanceError):
    """Raised when an organization owner record is not found."""


class OwnerAlreadyExistsError(GovernanceError):
    """Raised when a user is already an active owner of the organization."""


class SoleOwnerRemovalError(GovernanceError):
    """Raised when attempting to remove the last active owner of an organization."""


CannotRemoveSoleOwnerError = SoleOwnerRemovalError


class InvalidOwnershipTransferError(GovernanceError):
    """Raised when an ownership transfer request violates domain rules or state machine."""


class OwnershipTransferNotFoundError(GovernanceError):
    """Raised when an ownership transfer request is not found."""


class UnauthorizedGovernanceActionError(GovernanceError):
    """Raised when the actor lacks sufficient privilege or scope for an operation."""


class InvalidInvitationError(GovernanceError):
    """Raised when an invitation is invalid for the requested operation."""


class InvitationNotFoundError(GovernanceError):
    """Raised when an invitation token or record is not found."""


class InvitationExpiredError(GovernanceError):
    """Raised when an invitation token has expired."""


class InvitationAlreadyConsumedError(GovernanceError):
    """Raised when an invitation has already been accepted."""


class InvitationRevokedError(GovernanceError):
    """Raised when an invitation has been revoked."""


class DuplicateInvitationError(GovernanceError):
    """Raised when an active pending invitation already exists for this email and organization."""


class InvalidRoleScopeError(GovernanceError):
    """Raised when the requested role and scope are incompatible."""


class RoleEscalationError(GovernanceError):
    """Raised when an actor attempts to grant a role higher than permitted."""


class GovernancePolicyError(GovernanceError):
    """Raised when a governance policy configuration or transition rule is invalid."""


class NotificationDeliveryError(GovernanceError):
    """Raised when invitation notification dispatch fails."""


class MembershipRequestNotFoundError(GovernanceError):
    """Raised when an organization membership request is not found."""


class DuplicateMembershipRequestError(GovernanceError):
    """Raised when an active pending membership request or membership already exists."""

    def __init__(self, message: str, *, error_code: str | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code


class InvalidMembershipRequestStateError(GovernanceError):
    """Raised when a membership request is not in a state allowing review decisions."""
