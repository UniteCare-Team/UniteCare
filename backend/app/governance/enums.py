"""Enumerations for NGO Governance, Ownership, and Invitations (WP6-C).

Defines lifecycle states, approval modes, and role capabilities for organizations.
"""

from enum import StrEnum


class InvitationStatus(StrEnum):
    """Lifecycle states of an administrator invitation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    REVOKED = "revoked"
    EXPIRED = "expired"


class MembershipRequestStatus(StrEnum):
    """Lifecycle states of a self-service NGO membership request (Path A)."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"
    CORRECTION_REQUESTED = "correction_requested"


class TransferStatus(StrEnum):
    """Lifecycle states for organization ownership transfer requests."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    ORGANIZATION_APPROVAL_PENDING = "organization_approval_pending"
    PLATFORM_APPROVAL_PENDING = "platform_approval_pending"
    APPROVED = "approved"
    COMPLETED = "completed"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        """Return True if the transfer request has reached a terminal state."""
        return self in (
            TransferStatus.COMPLETED,
            TransferStatus.REJECTED,
            TransferStatus.WITHDRAWN,
            TransferStatus.CANCELLED,
        )

    @property
    def is_pending_approval(self) -> bool:
        """Return True if the transfer request is waiting on approvals."""
        return self in (
            TransferStatus.ORGANIZATION_APPROVAL_PENDING,
            TransferStatus.PLATFORM_APPROVAL_PENDING,
        )


class ApprovalMode(StrEnum):
    """Governance approval policy modes for ownership changes."""

    SINGLE_APPROVER = "single_approver"
    PARALLEL = "parallel"
    QUORUM = "quorum"
    SEQUENTIAL = "sequential"


class ApprovalType(StrEnum):
    """Source authority for governance approval."""

    ORGANIZATION_OWNER = "organization_owner"
    PLATFORM_ADMIN = "platform_admin"


class ApprovalDecision(StrEnum):
    """Decision recorded by a governance approver."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class OwnerStatus(StrEnum):
    """Status of an organization owner association."""

    ACTIVE = "active"
    REMOVED = "removed"
    TRANSFERRED = "transferred"
