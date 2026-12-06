/**
 * UniteCare API Client - Consolidated Typed Domain Models & DTOs
 * Integrates WP6-A (Organizations & Branches), WP6-B (Onboarding & Verification),
 * and WP6-C (Governance, Ownership & Invitations).
 */

// ==============================================================================
// 1. Core Identity & Authentication Enums and Models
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

export interface ClientSessionResponse {
  session_id: string;
  user_id: string;
  client_type: string;
  original_auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  created_at: string;
  expires_at: string;
}

export interface LoginRequest {
  identifier?: string;
  email?: string;
  phone?: string;
  password?: string;
  totp_code?: string;
  recovery_code?: string;
}

export interface PasswordResetRequest {
  email: string;
}

export interface PasswordResetConfirmRequest {
  token: string;
  new_password: string;
}

export interface InvitationSetupRequest {
  token: string;
  password: string;
}

export interface PasswordLoginResponse {
  mfa_required?: boolean;
  status?: string;
  session?: any;
  challenge_token?: string | null;
  message?: string;
}

// ==============================================================================
// 2. Organization Core & Branch Types (WP6-A)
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

export type OrganizationStatus =
  | 'pending_activation'
  | 'pending'
  | 'active'
  | 'standby'
  | 'inactive'
  | 'suspended'
  | 'closed';

export type VerificationStatus =
  | 'not_submitted'
  | 'unverified'
  | 'pending'
  | 'verified'
  | 'reverification_required'
  | 'rejected'
  | 'revoked';

export type BranchOperationalStatus =
  | 'active'
  | 'standby'
  | 'inactive'
  | 'suspended'
  | 'closure_pending'
  | 'closed'
  | 'temporarily_closed';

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
  category: OrganizationCategory | string;
  description: string | null;
  mission_statement: string | null;
  registration_number: string | null;
  tax_identifier: string | null;
  registration_date: string | null;
  status: OrganizationStatus | string;
  verification_status: VerificationStatus | string;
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
  operational_status: BranchOperationalStatus | string;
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
  category?: OrganizationCategory | string;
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
  operational_status?: BranchOperationalStatus | string;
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
  operational_status: BranchOperationalStatus | string;
}

// ==============================================================================
// 3. Applicant Provisioning & NGO Onboarding Types (WP6-B)
// ==============================================================================

export type ApplicationStatus =
  | 'draft'
  | 'submitted'
  | 'under_review'
  | 'correction_requested'
  | 'approved'
  | 'rejected'
  | 'withdrawn';

export type DocumentType =
  | 'registration_certificate'
  | 'pan_card'
  | 'bylaws_trust_deed'
  | 'address_proof'
  | 'section_12a_80g'
  | 'trust_deed'
  | 'bylaws'
  | 'tax_exemption_12a_80g'
  | 'fcra_certificate'
  | 'annual_report'
  | 'financial_statement'
  | 'representative_id'
  | 'board_resolution'
  | 'other';

export interface ApplicantRegistrationRequest {
  email: string;
  password: string;
  full_name: string;
  phone?: string | null;
}

export interface ApplicantRegistrationResponse {
  success: boolean;
  email: string;
  message: string;
  email_verified?: boolean;
  debug_raw_token?: string | null;
}

export interface ApplicantEmailVerifyRequest {
  token: string;
}

export interface ApplicantEmailVerifyResponse {
  success: boolean;
  user_id: string;
  email: string;
  message: string;
}

export interface ApplicationDraftCreateRequest {
  legal_name: string;
  display_name: string;
  ngo_category?: string;
  registration_number: string;
  registration_date?: string | null;
  official_email: string;
  official_phone: string;
  website_url?: string | null;
  address_line1: string;
  address_line2?: string | null;
  city?: string;
  district?: string;
  state?: string;
  postal_code: string;
  country?: string;
  mission_statement?: string | null;
  assistance_categories?: string[];
  areas_of_operation?: string[];
  primary_representative_name: string;
  primary_representative_designation: string;
  primary_representative_email: string;
  primary_representative_phone: string;
}

export interface ApplicationDraftUpdateRequest {
  legal_name?: string;
  display_name?: string;
  ngo_category?: string;
  registration_number?: string;
  registration_date?: string | null;
  official_email?: string;
  official_phone?: string;
  website_url?: string | null;
  address_line1?: string;
  address_line2?: string | null;
  city?: string;
  district?: string;
  state?: string;
  postal_code?: string;
  country?: string;
  mission_statement?: string | null;
  assistance_categories?: string[];
  areas_of_operation?: string[];
  primary_representative_name?: string;
  primary_representative_designation?: string;
  primary_representative_email?: string;
  primary_representative_phone?: string;
}

export interface DocumentUploadRequest {
  document_type: string;
  file_name: string;
  file_content_base64: string;
  mime_type?: string | null;
  replace_existing?: boolean;
}

export interface DocumentReplaceRequest {
  file_name: string;
  file_content_base64: string;
  mime_type?: string | null;
}

export interface DocumentResponse {
  id: string;
  application_id: string;
  document_type: DocumentType | string;
  file_name: string;
  file_size_bytes: number;
  mime_type: string;
  checksum_sha256: string;
  uploaded_by_user_id?: string | null;
  scan_status: 'pending' | 'clean' | 'flagged';
  verification_status: 'pending' | 'verified' | 'rejected';
  reviewer_notes?: string | null;
  storage_provider?: string | null;
  storage_bucket?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface DocumentSignedUrlResponse {
  document_id: string;
  file_name: string;
  download_url: string;
  expires_in_seconds: number;
  is_direct_signed_url: boolean;
}

export interface ApplicationRevision {
  id: string;
  revision_number: number;
  snapshot_data: Record<string, unknown>;
  submitted_by_user_id: string;
  submission_notes?: string | null;
  created_at: string;
}

export interface CorrectionItem {
  field_or_doc: string;
  instructions: string;
}

export interface CorrectionRequest {
  id: string;
  reviewer_user_id: string;
  requested_changes: CorrectionItem[];
  general_comments: string;
  status: 'pending' | 'resolved';
  created_at: string;
  resolved_at?: string | null;
}

export interface VerificationReview {
  id: string;
  reviewer_user_id: string;
  decision: 'approve' | 'reject' | 'request_correction';
  decision_reason: string;
  review_checklist?: Record<string, unknown> | null;
  created_at: string;
}

export interface DuplicateCandidate {
  id: string;
  matched_application_id?: string | null;
  matched_organization_id?: string | null;
  match_signals: Array<{
    signal: string;
    target_value: string;
    matched_value: string;
    weight: number;
    description: string;
  }>;
  confidence_score: number;
  is_reviewed: boolean;
  resolution_notes?: string | null;
  created_at: string;
}

export interface OnboardingApplicationSummary {
  id: string;
  applicant_user_id: string;
  organization_id?: string | null;
  status: ApplicationStatus;
  verification_status: VerificationStatus;
  current_revision_number: number;
  legal_name: string;
  display_name: string;
  ngo_category: string;
  registration_number: string;
  official_email: string;
  official_phone: string;
  city: string;
  district: string;
  state: string;
  created_at: string;
  updated_at: string;
  submitted_at?: string | null;
  reviewed_at?: string | null;
}

export type ApplicationSummary = OnboardingApplicationSummary;

export interface ApplicationDetail extends OnboardingApplicationSummary {
  registration_date?: string | null;
  website_url?: string | null;
  address_line1: string;
  address_line2?: string | null;
  postal_code: string;
  country: string;
  mission_statement?: string | null;
  assistance_categories: string[];
  areas_of_operation: string[];
  primary_representative_name: string;
  primary_representative_designation: string;
  primary_representative_email: string;
  primary_representative_phone: string;
  rejection_reason?: string | null;
  previous_application_id?: string | null;
  documents: DocumentResponse[];
  revisions: ApplicationRevision[];
  reviews: VerificationReview[];
  correction_requests: CorrectionRequest[];
  duplicate_candidates: DuplicateCandidate[];
}

export interface PaginatedApplications {
  items: OnboardingApplicationSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReviewApproveRequest {
  decision_reason: string;
  review_checklist?: Record<string, unknown> | null;
}

export interface ReviewRejectRequest {
  rejection_reason: string;
}

export interface CorrectionRequestPayload {
  general_comments: string;
  requested_changes: CorrectionItem[];
}

export interface EligibleOrganizationItem {
  id: string;
  name: string;
  display_name: string | null;
  category: string;
  city: string;
  district?: string | null;
  state_province: string;
}

export interface EligibleOrganizationListResponse {
  items: EligibleOrganizationItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface IntegratedMembershipRequestCreate {
  organization_id: string;
  applicant_full_name: string;
  applicant_email?: string | null;
  applicant_phone?: string | null;
  password?: string | null;
  requested_role?: string;
  branch_id?: string | null;
  message?: string | null;
}

export interface FirstTimeNgoRegistrationRequest extends ApplicationDraftCreateRequest {
  password?: string | null;
  documents?: DocumentUploadRequest[];
  submit_immediately?: boolean;
  submission_notes?: string | null;
  previous_application_id?: string | null;
}

// ==============================================================================
// 3B. Individual NGO Dashboard, Progress Timeline & Factual Achievements Types
// ==============================================================================

export type DashboardMode =
  | 'pending_onboarding'
  | 'verified_operational'
  | 'suspended'
  | 'applicant_only';

export interface DashboardUserSummary {
  user_id: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  account_status: string;
  roles: string[];
}

export interface DashboardOrganizationSummary {
  id: string;
  name: string;
  display_name?: string | null;
  slug: string;
  category: string;
  registration_number?: string | null;
  registration_date?: string | null;
  official_reference: string;
  status: string;
  verification_status: string;
  verified_at?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  website_url?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  mission_statement?: string | null;
  operating_areas?: string | null;
  jurisdiction?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardSectionProgress {
  key: string;
  label: string;
  status: 'complete' | 'in_progress' | 'action_required' | 'pending' | string;
  detail: string;
}

export interface DashboardProgressSummary {
  profile_completed_fields: number;
  profile_total_fields: number;
  profile_completion_percent: number;
  required_documents_uploaded: number;
  required_documents_total: number;
  total_documents_uploaded: number;
  sections: DashboardSectionProgress[];
}

export interface DashboardTimelineEvent {
  id: string;
  event_type: string;
  title: string;
  description: string;
  status: 'completed' | 'current' | 'action_required' | 'rejected' | string;
  occurred_at?: string | null;
  actor_label?: string | null;
}

export interface DashboardBranchSummary {
  id: string;
  name: string;
  branch_code: string;
  is_headquarters: boolean;
  operational_status: string;
  city?: string | null;
  state_province?: string | null;
}

export interface DashboardModulePermission {
  key: string;
  label: string;
  description: string;
  route: string;
  enabled: boolean;
  locked_reason?: string | null;
}

export interface DashboardOperationalSummary {
  is_operational_active: boolean;
  active_administrators_count: number;
  active_owners_count: number;
  active_members_count: number;
  pending_invitations_count: number;
  pending_membership_requests_count: number;
  approved_membership_requests_count: number;
  total_branches_count: number;
  active_branches_count: number;
  has_headquarters: boolean;
  headquarters_city?: string | null;
  branches: DashboardBranchSummary[];
  permitted_modules: DashboardModulePermission[];
}

export interface DashboardAchievementItem {
  key: string;
  title: string;
  description: string;
  category: string;
  achieved_at: string;
  source_record_type: string;
  source_record_id: string;
  metric_value?: string | null;
}

export interface DashboardActivityItem {
  id: string;
  event_type: string;
  title: string;
  description: string;
  occurred_at: string;
}

export interface DashboardNotificationItem {
  id: string;
  severity: 'info' | 'warning' | 'success' | 'error' | string;
  title: string;
  message: string;
  created_at?: string | null;
  action_label?: string | null;
  action_route?: string | null;
}

export interface NgoDashboardResponse {
  dashboard_mode: DashboardMode;
  display_status: string;
  status_explanation: string;
  user: DashboardUserSummary;
  organization?: DashboardOrganizationSummary | null;
  application?: ApplicationDetail | null;
  progress?: DashboardProgressSummary | null;
  timeline: DashboardTimelineEvent[];
  operational_summary: DashboardOperationalSummary;
  achievements: DashboardAchievementItem[];
  achievements_empty_message?: string | null;
  recent_activity: DashboardActivityItem[];
  notifications: DashboardNotificationItem[];
}

export interface StorageHealthResponse {
  provider: string;
  bucket?: string | null;
  configured: boolean;
  key_format?: string | null;
  supabase_host?: string | null;
  reachable: boolean;
  bucket_exists?: boolean | null;
  bucket_is_private?: boolean | null;
  file_size_limit?: number | null;
  allowed_mime_types?: string[] | null;
  status: string;
  diagnostic_code: string;
  diagnostic_message: string;
}

// ==============================================================================
// 4. Governance, Ownership & Invitations Types (WP6-C)
// ==============================================================================

export type InvitationStatus = 'pending' | 'accepted' | 'rejected' | 'expired' | 'revoked';

export type MembershipRequestStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'revoked'
  | 'correction_requested';

export interface MembershipRequestDTO {
  id: string;
  organization_id: string;
  organization_name?: string | null;
  applicant_user_id: string;
  applicant_full_name: string;
  applicant_email?: string | null;
  applicant_phone?: string | null;
  requested_role: string;
  assigned_role?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  scope_type: string;
  status: MembershipRequestStatus | string;
  message?: string | null;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  decision_reason?: string | null;
  correction_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MembershipRequestListResponse {
  items: MembershipRequestDTO[];
  total: number;
}

export interface ApproveMembershipRequestPayload {
  assigned_role?: string | null;
  branch_id?: string | null;
  scope_type?: 'organization' | 'branch' | null;
  decision_reason?: string | null;
}

export interface RejectMembershipRequestPayload {
  decision_reason: string;
}

export interface RejectInvitationRequest {
  token: string;
}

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
  fullName?: string | null;
  full_name?: string | null;
}

export interface InvitationDTO {
  id: string;
  organizationId: string;
  branchId: string | null;
  recipientName?: string | null;
  recipient_name?: string | null;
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
  rejectedAt?: string | null;
  rejected_at?: string | null;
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
  recipient_name?: string;
  recipient_email?: string;
  email?: string;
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

// ==============================================================================
// 5. Mobile OTP Members, Volunteer Invitations, Government ID KYC & Submissions
// ==============================================================================

export type MembershipStatus =
  | 'invited'
  | 'registration_pending'
  | 'membership_requested'
  | 'pending_approval'
  | 'active'
  | 'restricted'
  | 'suspended'
  | 'deactivated'
  | 'removed';

export type VolunteerInvitationStatus =
  | 'pending'
  | 'accepted'
  | 'redeemed'
  | 'revoked'
  | 'expired';

export type GovernmentIDType =
  | 'masked_aadhaar'
  | 'pan_card'
  | 'voter_id'
  | 'driving_license'
  | 'passport'
  | 'other_govt_id';

export type GovernmentIDVerificationStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'correction_requested';

export type SubmissionStatus =
  | 'submitted'
  | 'under_review'
  | 'verified'
  | 'rejected'
  | 'resolved';

export type SubmissionUrgency = 'low' | 'medium' | 'high' | 'critical';

export interface MemberSummaryDTO {
  id: string;
  member_code: string;
  user_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  full_name?: string | null;
  phone?: string | null;
  role_code: string;
  status: MembershipStatus;
  is_primary_ngo: boolean;
  gov_id_status?: GovernmentIDVerificationStatus | null;
  joined_at?: string | null;
  last_activity_at?: string | null;
  status_reason?: string | null;
  created_at: string;
}

export interface MemberListResponse {
  items: MemberSummaryDTO[];
  total: number;
  page: number;
  page_size: number;
}

export interface MemberUpdateRequest {
  branch_id?: string | null;
  clear_branch?: boolean;
  role_code?: string;
  status?: MembershipStatus;
  reason?: string;
}

export interface MemberAuditLogDTO {
  id: string;
  membership_id?: string | null;
  organization_id: string;
  branch_id?: string | null;
  target_user_id: string;
  actor_user_id?: string | null;
  action: string;
  details?: Record<string, unknown> | null;
  created_at: string;
}

export interface VolunteerInvitationCreateRequest {
  phone: string;
  branch_id?: string | null;
  intended_role?: string;
  message?: string | null;
  expires_in_days?: number;
  locale?: string;
}

export interface VolunteerInvitationDTO {
  id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  invitee_phone: string;
  existing_user_id?: string | null;
  is_existing_user: boolean;
  intended_role: string;
  invite_code: string;
  message?: string | null;
  delivery_channel: string;
  delivery_status: string;
  status: VolunteerInvitationStatus;
  invited_by_user_id: string;
  expires_at: string;
  redeemed_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
}

export interface GovernmentIDMetadataDTO {
  id: string;
  user_id: string;
  document_type: GovernmentIDType;
  document_number_masked?: string | null;
  front_mime_type: string;
  front_file_size: number;
  has_back_side: boolean;
  back_mime_type?: string | null;
  back_file_size?: number | null;
  is_encrypted: boolean;
  verification_status: GovernmentIDVerificationStatus;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  review_notes?: string | null;
  retention_expires_at?: string | null;
  created_at: string;
}

export interface GovernmentIDReviewRequest {
  decision: GovernmentIDVerificationStatus;
  notes?: string;
}

export interface FieldSubmissionDTO {
  id: string;
  reporter_user_id: string;
  reporter_display_name?: string | null;
  title: string;
  category: string;
  description: string;
  location_text?: string | null;
  urgency: SubmissionUrgency;
  selected_organization_ids: string[];
  status: SubmissionStatus;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  review_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface RecoveryAuthorizeRequest {
  user_id: string;
  organization_id?: string | null;
  new_phone_hint?: string | null;
  reason: string;
  expires_in_minutes?: number;
}

export interface RecoveryAuthorizeResponse {
  authorization_id: string;
  user_id: string;
  recovery_token: string;
  expires_at: string;
}
