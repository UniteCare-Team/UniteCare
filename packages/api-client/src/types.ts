/**
 * UniteCare API Client - Governance, Identity & Auth Types
 * Generated & typed to match UniteCare backend schemas.
 */

export type RoleCode =
  | 'ngo_owner'
  | 'ngo_hq_admin'
  | 'branch_admin'
  | 'department_operations_manager'
  | 'finance_manager'
  | 'platform_admin'
  | 'volunteer'
  | 'field_reporter';

export type ScopeType = 'platform' | 'organization' | 'branch';

export type AccountStatus = 'active' | 'suspended' | 'deactivated';

export type IdentifierType = 'email' | 'phone';

export type InvitationStatus = 'pending' | 'accepted' | 'expired' | 'revoked';

export type TransferStatus =
  | 'draft'
  | 'submitted'
  | 'organization_approval_pending'
  | 'platform_approval_pending'
  | 'approved'
  | 'completed'
  | 'rejected'
  | 'withdrawn'
  | 'cancelled';

export type ApprovalMode = 'single' | 'parallel' | 'quorum' | 'sequential';

export type ApprovalType = 'organization' | 'platform';

export type ApprovalDecision = 'approved' | 'rejected';

export type OwnerStatus = 'active' | 'removed' | 'transferred';

// ==============================================================================
// Governance DTOs
// ==============================================================================

export interface OrganizationOwnerDTO {
  id: string;
  organizationId: string;
  userId: string;
  status: OwnerStatus;
  isPrimaryRepresentative: boolean;
  appointedByUserId: string | null;
  appointedAt: string;
  removedAt: string | null;
}

export interface AdministratorDTO {
  grantId: string;
  userId: string;
  roleCode: string;
  scopeType: string;
  scopeId: string;
  organizationId: string;
  branchId: string | null;
  grantedAt: string;
  grantedByUserId: string | null;
  isOwner: boolean;
  email?: string;
  name?: string;
}

export interface InvitationDTO {
  id: string;
  organizationId: string;
  branchId: string | null;
  recipientEmail: string;
  intendedRole: string;
  scopeType: string;
  scopeId: string;
  status: InvitationStatus;
  expiresAt: string;
  createdAt: string;
  invitedByUserId: string;
  personalMessage: string | null;
  acceptedAt: string | null;
  acceptedByUserId: string | null;
  revokedAt: string | null;
  revokedByUserId: string | null;
}

export interface ApprovalDTO {
  id: string;
  transferRequestId: string;
  approverUserId: string;
  approvalType: ApprovalType;
  decision: ApprovalDecision;
  decisionReason: string | null;
  decidedAt: string;
}

export interface OwnershipTransferDTO {
  id: string;
  organizationId: string;
  currentOwnerUserId: string;
  proposedOwnerUserId: string;
  status: TransferStatus;
  reason: string;
  approvalMode: ApprovalMode;
  governancePolicyVersion: number;
  initiatedAt: string;
  completedAt: string | null;
  approvals: ApprovalDTO[];
}

export interface GovernancePolicyDTO {
  id: string;
  organizationId: string;
  approvalMode: ApprovalMode;
  requiredQuorum: number;
  allowTransferWithoutPlatformApproval: boolean;
  version: number;
  createdAt: string;
  updatedAt: string;
}

export interface GovernanceHistoryDTO {
  id: string;
  organizationId: string;
  action: string;
  actorUserId: string | null;
  entityType: string;
  entityId: string | null;
  payload: Record<string, unknown> | null;
  recordedAt: string;
}

// ==============================================================================
// Request Payloads
// ==============================================================================

export interface InviteAdministratorRequest {
  recipient_email: string;
  role_code: string;
  scope_type?: string;
  scope_id?: string;
  branch_id?: string;
  personal_message?: string;
}

export interface ResendInvitationRequest {
  personal_message?: string;
}

export interface RevokeInvitationRequest {
  reason?: string;
}

export interface AppointOwnerRequest {
  user_id: string;
  is_primary_representative?: boolean;
}

export interface RemoveOwnerRequest {
  user_id: string;
  reason?: string;
}

export interface SetPrimaryRepresentativeRequest {
  user_id: string;
}

export interface InitiateTransferRequest {
  proposed_owner_user_id: string;
  reason: string;
}

export interface ReviewTransferRequest {
  decision: ApprovalDecision;
  decision_reason?: string;
}

export interface UpdatePolicyRequest {
  approval_mode: ApprovalMode;
  required_quorum?: number;
}

export interface AcceptInvitationRequest {
  token: string;
}

export interface SetupInvitedPasswordRequest {
  token: string;
  password: string;
}

// ==============================================================================
// Response Payloads
// ==============================================================================

export interface IssueInvitationResponse {
  invitation: InvitationDTO;
  delivery_successful: boolean;
  message: string;
}

export interface ResendInvitationResponse {
  invitation: InvitationDTO;
  delivery_successful: boolean;
  message: string;
}

export interface InvitationDetailsResponse {
  invitation: InvitationDTO;
  is_expired: boolean;
  is_valid: boolean;
}

export interface AcceptInvitationResponse {
  success: boolean;
  organization_id: string;
  role_code: string;
  scope_type: string;
  scope_id: string;
  message: string;
}

export interface SetupInvitedPasswordResponse {
  success: boolean;
  message: string;
  user_id: string;
}

