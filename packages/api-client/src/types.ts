/**
 * UniteCare API Client Types
 * Aggregates Organization, Branch, Capability, Governance, Identity & Auth Types.
 */

// ==============================================================================
// Organization & Branch Core (WP6-A)
// ==============================================================================

export type OrganizationCategory =
  | 'disaster_relief'
  | 'healthcare'
  | 'education'
  | 'child_welfare'
  | 'community_development'
  | 'food_and_nutrition'
  | 'housing_and_shelter'
  | 'environment'
  | 'other';

export type OrganizationStatus = 'active' | 'pending' | 'suspended' | 'inactive';

export type VerificationStatus = 'unverified' | 'pending' | 'verified' | 'rejected';

export type BranchOperationalStatus = 'active' | 'standby' | 'temporarily_closed' | 'inactive';

export interface OrganizationCapabilities {
  can_view_branches: boolean;
  can_create_branches: boolean;
  can_update_profile: boolean;
  can_view_full_summary: boolean;
}

export interface BranchCapabilities {
  can_update: boolean;
  can_manage_structural_fields: boolean;
  allowed_status_transitions: BranchOperationalStatus[];
}

export interface Organization {
  id: string;
  name: string;
  display_name: string | null;
  slug: string;
  category: OrganizationCategory;
  description: string | null;
  mission_statement: string | null;
  registration_number: string | null;
  tax_identifier: string | null;
  registration_date: string | null;
  status: OrganizationStatus;
  verification_status: VerificationStatus;
  verified_at: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state_province: string | null;
  postal_code: string | null;
  country_code: string | null;
  operating_areas: string | null;
  jurisdiction: string | null;
  created_at: string;
  updated_at: string;
  capabilities?: OrganizationCapabilities;
}

export interface BranchStatusBreakdown {
  active: number;
  standby: number;
  temporarily_closed: number;
  inactive: number;
  total: number;
}

export interface OrganizationSummary {
  organization: Organization;
  branch_counts: BranchStatusBreakdown;
  has_headquarters: boolean;
  headquarters_city: string | null;
}

export interface OrganizationListResponse {
  items: Organization[];
  total: number;
  skip: number;
  limit: number;
}

export interface Branch {
  id: string;
  organization_id: string;
  name: string;
  branch_code: string;
  is_headquarters: boolean;
  operational_status: BranchOperationalStatus;
  contact_email: string | null;
  contact_phone: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state_province: string | null;
  postal_code: string | null;
  country_code: string | null;
  latitude: number | null;
  longitude: number | null;
  coverage_area: string | null;
  created_at: string;
  updated_at: string;
  capabilities?: BranchCapabilities;
}

export interface BranchListResponse {
  items: Branch[];
  total: number;
  skip: number;
  limit: number;
}

export interface OrganizationUpdateInput {
  display_name?: string | null;
  category?: OrganizationCategory;
  description?: string | null;
  mission_statement?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  website_url?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  operating_areas?: string | null;
  jurisdiction?: string | null;
}

export interface BranchCreateInput {
  name: string;
  branch_code: string;
  is_headquarters?: boolean;
  operational_status?: BranchOperationalStatus;
  contact_email?: string | null;
  contact_phone?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  coverage_area?: string | null;
}

export interface BranchUpdateInput {
  name?: string;
  branch_code?: string;
  is_headquarters?: boolean;
  contact_email?: string | null;
  contact_phone?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  coverage_area?: string | null;
}

export interface BranchStatusUpdateInput {
  operational_status: BranchOperationalStatus;
}

export interface SessionMetadata {
  session_id: string;
  user_id: string;
  client_type: string;
  original_auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  created_at: string;
  expires_at: string;
}

// ==============================================================================
// Governance, Identity & Auth Types (WP6-C)
// ==============================================================================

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
