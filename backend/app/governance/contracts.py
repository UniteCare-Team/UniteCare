"""Typed contracts and data transfer objects for NGO Governance, Ownership, and Invitations."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
    ApprovalType,
    InvitationStatus,
    OwnerStatus,
    TransferStatus,
)


@runtime_checkable
class OrganizationValidator(Protocol):
    """Consumer interface for validating organization and branch existence/status."""

    def validate_organization(self, organization_id: UUID) -> bool:
        """Return True if the organization exists and is recognized."""
        ...

    def validate_branch(self, branch_id: UUID, organization_id: UUID) -> bool:
        """Return True if the branch exists and belongs to the specified organization."""
        ...

    def is_organization_active(self, organization_id: UUID) -> bool:
        """Return True if the organization is active and in good standing."""
        ...


@runtime_checkable
class NotificationDispatcher(Protocol):
    """Interface for dispatching invitation notifications to invitees."""

    def send_invitation_email(
        self,
        *,
        recipient_email: str,
        raw_token: str,
        organization_id: UUID,
        role_code: str,
        branch_id: UUID | None = None,
        personal_message: str | None = None,
        expires_at: datetime,
    ) -> bool:
        """Deliver invitation notification containing secure redemption instructions."""
        ...


@dataclass(frozen=True, slots=True)
class GovernanceEvent:
    """Audit and outbox domain event for governance and invitation operations."""

    event_id: UUID
    event_name: str
    schema_version: str
    timestamp: datetime
    actor_user_id: UUID | None
    organization_id: UUID
    branch_id: UUID | None
    entity_id: UUID
    correlation_id: str | None
    payload: dict[str, object]


@dataclass(frozen=True, slots=True)
class AdministratorDTO:
    """Summary of an administrator and their active capabilities."""

    user_id: UUID
    email: str
    role_code: str
    scope_type: str
    scope_id: UUID | None
    branch_id: UUID | None
    appointed_at: datetime
    is_owner: bool
    is_primary_representative: bool
    status: str = "active"
    full_name: str | None = None


@dataclass(frozen=True, slots=True)
class MembershipRequestDTO:
    """Representation of a self-service NGO membership request (Path A)."""

    id: UUID
    organization_id: UUID
    organization_name: str | None
    organization_display_name: str | None
    applicant_user_id: UUID
    branch_id: UUID | None
    branch_name: str | None
    applicant_full_name: str
    applicant_email: str | None
    applicant_phone: str | None
    requested_role: str
    assigned_role: str | None
    scope_type: str
    scope_id: UUID | None
    message: str | None
    status: str
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None
    decision_reason: str | None
    created_at: datetime
    updated_at: datetime
    correction_notes: str | None = None


@dataclass(frozen=True, slots=True)
class InvitationDTO:
    """Safe, immutable representation of an administrator invitation."""

    id: UUID
    organization_id: UUID
    branch_id: UUID | None
    recipient_email: str
    intended_user_id: UUID | None
    intended_role: str
    scope_type: str
    scope_id: UUID | None
    invited_by_user_id: UUID
    status: InvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    personal_message: str | None
    resend_count: int = 0
    last_resent_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ApprovalDTO:
    """Individual decision within an ownership transfer workflow."""

    id: UUID
    transfer_request_id: UUID
    approval_type: ApprovalType
    approver_user_id: UUID
    decision: ApprovalDecision
    comments: str | None
    decided_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OwnershipTransferDTO:
    """Status and details of an ownership transfer request."""

    id: UUID
    organization_id: UUID
    current_owner_id: UUID
    proposed_owner_id: UUID
    reason: str
    status: TransferStatus
    policy_version: int
    approval_mode: ApprovalMode
    required_approvals: int
    current_approval_count: int
    submitted_at: datetime
    completed_at: datetime | None
    rejected_at: datetime | None
    rejection_reason: str | None
    approvals: tuple[ApprovalDTO, ...] = ()


@dataclass(frozen=True, slots=True)
class OrganizationOwnerDTO:
    """Representation of an active or historical organization owner."""

    id: UUID
    organization_id: UUID
    user_id: UUID
    email: str | None
    is_primary_representative: bool
    status: OwnerStatus
    appointed_at: datetime
    appointed_by_user_id: UUID | None
    removed_at: datetime | None
    removed_by_user_id: UUID | None
    removal_reason: str | None
