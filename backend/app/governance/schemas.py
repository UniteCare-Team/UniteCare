"""Pydantic v2 schemas for NGO Governance, Ownership, and Invitations API (WP6-C)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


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
    full_name: str | None = None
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
    role_code: str | None = None
    scope_type: str | None = None
    scope_id: UUID | None = None


class ActionSuccessResponse(BaseSchema):
    """Generic operation success response."""

    success: bool = True
    message: str


# =============================================================================
# Invitation Schemas
# =============================================================================


class InviteAdministratorRequest(BaseSchema):
    """Request payload to invite an administrator."""

    email: str | None = Field(
        default=None, max_length=320, description="Invitee's email address."
    )
    recipient_email: str | None = Field(
        default=None, max_length=320, description="Invitee's email address (alias)."
    )
    recipient_name: str | None = Field(
        default=None, max_length=255, description="Invitee's full personal name."
    )
    full_name: str | None = Field(
        default=None,
        max_length=255,
        description="Invitee's full personal name (alias).",
    )
    role_code: str
    scope_type: str = "organization"
    scope_id: UUID | None = None
    branch_id: UUID | None = None
    personal_message: str | None = Field(default=None, max_length=1000)
    expiration_hours: int | None = Field(default=48, ge=1, le=168)

    @model_validator(mode="after")
    def _ensure_email_and_branch(self) -> InviteAdministratorRequest:
        resolved = self.email or self.recipient_email
        if not resolved or not resolved.strip():
            raise ValueError("Either 'email' or 'recipient_email' is required.")
        self.email = resolved.strip()
        resolved_name = self.recipient_name or self.full_name
        self.recipient_name = (
            resolved_name.strip() if resolved_name and resolved_name.strip() else None
        )
        if (
            self.scope_type == "branch"
            and self.branch_id is None
            and self.scope_id is not None
        ):
            self.branch_id = self.scope_id
        return self


class InvitationResponse(BaseSchema):
    """Public safe representation of an invitation."""

    id: UUID
    organization_id: UUID
    branch_id: UUID | None = None
    recipient_name: str | None = None
    recipient_email: str
    intended_role: str
    scope_type: str
    scope_id: UUID | None = None
    invited_by_user_id: UUID
    status: str
    expires_at: datetime
    accepted_at: datetime | None = None
    rejected_at: datetime | None = None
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
    delivery_successful: bool = True
    message: str
    debug_raw_token: str | None = None

    @model_validator(mode="after")
    def _sync_delivery_flags(self) -> InvitationCreationResponse:
        self.delivery_successful = self.delivery_success
        return self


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
    organization_name: str | None = None
    branch_id: str | None = None
    branch_name: str | None = None
    recipient_name: str | None = None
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


class RejectInvitationRequest(BaseSchema):
    """Request payload for declining/rejecting an invitation token."""

    token: str = Field(..., min_length=16, max_length=128)


class MembershipRequestResponse(BaseSchema):
    """Public representation of an NGO membership request (Path A)."""

    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    organization_display_name: str | None = None
    applicant_user_id: UUID
    branch_id: UUID | None = None
    branch_name: str | None = None
    applicant_full_name: str
    applicant_email: str | None = None
    applicant_phone: str | None = None
    requested_role: str
    assigned_role: str | None = None
    scope_type: str
    scope_id: UUID | None = None
    message: str | None = None
    status: str
    reviewed_by_user_id: UUID | None = None
    reviewed_at: datetime | None = None
    decision_reason: str | None = None
    correction_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class MembershipRequestListResponse(BaseSchema):
    """List of NGO membership requests."""

    items: list[MembershipRequestResponse]
    total: int


class ApproveMembershipRequestPayload(BaseSchema):
    """NGO administrator payload to approve a membership request and assign role/branch."""

    assigned_role: str | None = Field(
        default=None,
        description="Final assigned role confirmed by the NGO administrator (defaults to requested_role).",
    )
    branch_id: UUID | None = Field(
        default=None,
        description="Optional branch assignment when branch-scoped.",
    )
    scope_type: str | None = Field(
        default=None,
        description="Optional scope_type override ('organization' or 'branch').",
    )
    decision_reason: str | None = Field(
        default="Approved by NGO Administrator.",
        max_length=1000,
    )


class RejectMembershipRequestPayload(BaseSchema):
    """NGO administrator payload to reject a membership request with a reason."""

    decision_reason: str = Field(..., min_length=3, max_length=1000)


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

    user_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=255)


# =============================================================================
# Ownership Transfer Schemas
# =============================================================================


class InitiateTransferRequest(BaseSchema):
    """Request payload to initiate ownership transfer."""

    proposed_owner_id: UUID | None = None
    proposed_owner_user_id: UUID | None = None
    reason: str = Field(..., min_length=5, max_length=1000)

    @model_validator(mode="after")
    def _ensure_proposed_owner(self) -> InitiateTransferRequest:
        resolved = self.proposed_owner_id or self.proposed_owner_user_id
        if resolved is None:
            raise ValueError(
                "Either 'proposed_owner_id' or 'proposed_owner_user_id' is required."
            )
        self.proposed_owner_id = resolved
        return self


class TransferApprovalRequest(BaseSchema):
    """Payload to record approval decision."""

    decision: str = Field(..., pattern="^(approved|rejected)$")
    comments: str | None = Field(default=None, max_length=1000)
    decision_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _sync_comments(self) -> TransferApprovalRequest:
        if self.comments is None and self.decision_reason is not None:
            self.comments = self.decision_reason
        return self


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
        ..., pattern="^(single|single_approver|parallel|quorum|sequential)$"
    )
    quorum_percentage: int | None = Field(default=None, ge=1, le=100)
    min_approvers: int = Field(default=1, ge=1, le=20)
    required_quorum: int | None = Field(default=None, ge=1, le=20)
    require_platform_admin_approval: bool = True

    @model_validator(mode="after")
    def _normalize_policy_fields(self) -> UpdateGovernancePolicyRequest:
        if self.approval_mode == "single":
            self.approval_mode = "single_approver"
        if self.required_quorum is not None:
            self.min_approvers = self.required_quorum
            if self.approval_mode == "quorum" and self.quorum_percentage is None:
                self.quorum_percentage = min(100, max(50, self.required_quorum * 10))
        return self
