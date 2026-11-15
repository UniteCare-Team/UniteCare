"""Pydantic v2 schemas for NGO Governance, Ownership, and Invitations API (WP6-C)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BaseSchema(BaseModel):
    """Base schema with strict extra forbidding."""

    model_config = ConfigDict(extra="forbid")


# =============================================================================
# Administrator Schemas
# =============================================================================


class AdministratorResponse(BaseSchema):
    """Administrator summary model."""

    user_id: UUID
    email: str
    role_code: str
    scope_type: str
    scope_id: UUID | None = None
    branch_id: UUID | None = None
    appointed_at: datetime
    is_owner: bool
    is_primary_representative: bool
    status: str = "active"


class AdministratorListResponse(BaseSchema):
    """List of active administrators."""

    administrators: list[AdministratorResponse]
    total: int


class RevokeAdministratorRequest(BaseSchema):
    """Optional payload for administrator revocation."""

    branch_id: UUID | None = None
    reason: str | None = None


class ActionSuccessResponse(BaseSchema):
    """Generic operation success response."""

    success: bool = True
    message: str


# =============================================================================
# Invitation Schemas
# =============================================================================


class InviteAdministratorRequest(BaseSchema):
    """Request payload to invite an administrator."""

    email: str = Field(..., max_length=320, description="Invitee's email address.")
    role_code: str
    scope_type: str
    branch_id: UUID | None = None
    personal_message: str | None = Field(default=None, max_length=1000)
    expiration_hours: int | None = Field(default=48, ge=1, le=168)


class InvitationResponse(BaseSchema):
    """Public safe representation of an invitation."""

    id: UUID
    organization_id: UUID
    branch_id: UUID | None = None
    recipient_email: str
    intended_role: str
    scope_type: str
    scope_id: UUID | None = None
    invited_by_user_id: UUID
    status: str
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    resend_count: int = 0
    personal_message: str | None = None


class InvitationCreationResponse(BaseSchema):
    """Response returned upon issuing or resending an invitation.

    Safe metadata only; raw cryptographic tokens are never disclosed in standard API responses.
    """

    invitation: InvitationResponse
    delivery_success: bool
    message: str
    debug_raw_token: str | None = None


class InspectInvitationDetailsRequest(BaseSchema):
    """Request payload to safely inspect invitation details in request body rather than query string."""

    token: str = Field(..., min_length=16, max_length=128)


class InvitationListResponse(BaseSchema):
    """Paginated or filtered list of invitations."""

    invitations: list[InvitationResponse]
    total: int


class InvitationDetailsResponse(BaseSchema):
    """Public metadata view of an invitation for accept screen."""

    is_valid: bool
    reason: str | None = None
    message: str | None = None
    invitation_id: str | None = None
    organization_id: str | None = None
    branch_id: str | None = None
    recipient_email: str | None = None
    intended_role: str | None = None
    scope_type: str | None = None
    scope_id: str | None = None
    expires_at: str | None = None
    has_existing_account: bool = False
    personal_message: str | None = None


class AcceptInvitationRequest(BaseSchema):
    """Request payload for authenticated existing account invitation acceptance."""

    token: str = Field(..., min_length=16, max_length=128)


class RevokeInvitationRequest(BaseSchema):
    """Payload for invitation revocation."""

    reason: str | None = Field(default=None, max_length=255)


# =============================================================================
# Ownership Schemas
# =============================================================================


class OrganizationOwnerResponse(BaseSchema):
    """Detailed view of an organization owner."""

    id: UUID
    organization_id: UUID
    user_id: UUID
    email: str | None = None
    is_primary_representative: bool
    status: str
    appointed_at: datetime
    appointed_by_user_id: UUID | None = None
    removed_at: datetime | None = None
    removal_reason: str | None = None


class OwnerListResponse(BaseSchema):
    """List of organization owners."""

    owners: list[OrganizationOwnerResponse]
    total: int


class AppointOwnerRequest(BaseSchema):
    """Request payload to appoint an owner."""

    user_id: UUID
    is_primary_representative: bool = False


class SetPrimaryRepresentativeRequest(BaseSchema):
    """Request payload to set the primary representative."""

    user_id: UUID


class RemoveOwnerRequest(BaseSchema):
    """Request payload to remove an owner."""

    reason: str | None = Field(default=None, max_length=255)


# =============================================================================
# Ownership Transfer Schemas
# =============================================================================


class InitiateTransferRequest(BaseSchema):
    """Request payload to initiate ownership transfer."""

    proposed_owner_id: UUID
    reason: str = Field(..., min_length=5, max_length=1000)


class TransferApprovalRequest(BaseSchema):
    """Payload to record approval decision."""

    decision: str = Field(..., pattern="^(approved|rejected)$")
    comments: str | None = Field(default=None, max_length=1000)


class ApprovalResponse(BaseSchema):
    """Decision record within transfer workflow."""

    id: UUID
    transfer_request_id: UUID
    approval_type: str
    approver_user_id: UUID
    decision: str
    comments: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class OwnershipTransferResponse(BaseSchema):
    """Ownership transfer request status and approvals."""

    id: UUID
    organization_id: UUID
    current_owner_id: UUID
    proposed_owner_id: UUID
    reason: str
    status: str
    policy_version: int
    approval_mode: str
    required_approvals: int
    current_approval_count: int
    submitted_at: datetime
    completed_at: datetime | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    approvals: list[ApprovalResponse] = []


class OwnershipTransferListResponse(BaseSchema):
    """List of transfer requests."""

    transfers: list[OwnershipTransferResponse]
    total: int


# =============================================================================
# Governance Policy Schemas
# =============================================================================


class GovernancePolicyResponse(BaseSchema):
    """Active governance policy configuration."""

    id: UUID
    organization_id: UUID
    policy_version: int
    approval_mode: str
    quorum_percentage: int | None = None
    min_approvers: int = 1
    require_platform_admin_approval: bool = True
    is_active: bool = True


class UpdateGovernancePolicyRequest(BaseSchema):
    """Payload to configure governance policy."""

    approval_mode: str = Field(
        ..., pattern="^(single_approver|parallel|quorum|sequential)$"
    )
    quorum_percentage: int | None = Field(default=None, ge=1, le=100)
    min_approvers: int = Field(default=1, ge=1, le=20)
    require_platform_admin_approval: bool = True
