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
  | 'needs_officer'
  | 'field_coordinator'
  | 'platform_admin'
  | 'volunteer'
  | 'field_reporter'
  | 'independent_social_worker'
  | 'donor';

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
  enrollment_token?: string | null;
  totp_uri?: string | null;
  message?: string;
}

export type OTPPurpose = 'login' | 'registration' | 'phone_change' | 'recovery';

export interface OTPRequestPayload {
  phone: string;
  purpose?: OTPPurpose;
  request_source_fingerprint?: string | null;
}

export interface OTPRequestResponse {
  status: string;
  message: string;
  challenge_id: string | null;
  resend_cooldown_seconds: number;
  expires_in_seconds: number;
}

export interface OTPLoginRequest {
  challenge_id: string;
  otp_code: string;
  active_scope_type?: ScopeType | null;
  active_scope_id?: string | null;
  active_jurisdiction_code?: string | null;
  client_type?: 'android' | 'web';
}

export interface OTPLoginResponse {
  status: string;
  user_id: string;
  auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  is_restricted: boolean;
  roles: string[];
  session: Record<string, any> | null;
  access_token?: string | null;
}

export type OTPSelfRegistrationRole =
  | 'volunteer'
  | 'field_reporter'
  | 'independent_social_worker'
  | 'donor';

export interface OTPRegisterRequest {
  challenge_id: string;
  otp_code: string;
  role_code: OTPSelfRegistrationRole;
  scope_type?: ScopeType;
  scope_id?: string | null;
  jurisdiction_code?: string | null;
}

export interface OTPRegisterResponse {
  status: string;
  user_id: string;
  identifier_id: string;
  phone: string;
  role_code: string;
  scope_type: string;
  session: Record<string, any> | null;
  access_token: string;
}

export interface PhoneChangeRequestPayload {
  new_phone: string;
}

export interface PhoneChangeVerifyPayload {
  challenge_id: string;
  otp_code: string;
}

export interface PhoneChangeResponse {
  status: string;
  identifier_id: string;
  phone: string;
  is_primary: boolean;
}

export interface LogoutAllResponse {
  status: string;
  message: string;
  revoked_count: number;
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
  standby_branches_count?: number;
  need_pool_count?: number;
  active_needs_count?: number;
  pending_collaboration_requests_count?: number;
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
  service_revision?: string | null;
  reachable: boolean;
  bucket_exists?: boolean | null;
  bucket_is_private?: boolean | null;
  access_verified?: boolean | null;
  encrypted_upload_compatible?: boolean | null;
  recommended_action?: string | null;
  file_size_limit?: number | null;
  allowed_mime_types?: string[] | null;
  status: string;
  diagnostic_code: string;
  diagnostic_message: string;
}

export interface BootstrapStatusResponse {
  bootstrap_available: boolean;
  reason?: string | null;
}

export interface BootstrapAdminRequest {
  bootstrap_secret: string;
  full_name: string;
  email: string;
  password: string;
}

export interface BootstrapAdminResponse {
  status: string;
  message: string;
  user_id: string;
  email: string;
  mfa_required: boolean;
  enrollment_token: string;
  totp_uri: string;
}

export interface MfaEnrollConfirmResponse {
  success: boolean;
  session?: any | null;
  recovery_codes?: string[];
  message: string;
}

// ==============================================================================
// 4. Governance, Ownership & Invitations Types (WP6-C)
// ==============================================================================

export type InvitationStatus = 'pending' | 'accepted' | 'rejected' | 'expired' | 'revoked';

export type MembershipRequestStatus = 'pending' | 'approved' | 'rejected' | 'revoked';

export interface MembershipRequestDTO {
  id: string;
  organization_id: string;
  organization_name?: string | null;
  organization_display_name?: string | null;
  applicant_user_id: string;
  applicant_full_name: string;
  applicant_email: string;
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
  status?: string;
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
// 5. Community Needs, Need Pool & Multi-NGO Collaboration Types
// ==============================================================================

export type NeedCategory =
  | 'disaster_relief'
  | 'healthcare'
  | 'education'
  | 'child_welfare'
  | 'community_development'
  | 'food_and_nutrition'
  | 'housing_and_shelter'
  | 'environment'
  | 'other';

export type NeedUrgency = 'low' | 'medium' | 'high' | 'critical';

export type NeedStatus =
  | 'open'
  | 'partially_committed'
  | 'in_progress'
  | 'fulfilled'
  | 'closed'
  | 'cancelled';

export type NeedSourceType =
  | 'ngo'
  | 'volunteer'
  | 'independent_social_worker'
  | 'field_reporter'
  | 'platform_admin';

export type CollaborationStatus =
  | 'requested'
  | 'accepted'
  | 'in_progress'
  | 'completed'
  | 'declined'
  | 'withdrawn'
  | 'cancelled';

export interface NeedResourceRequirement {
  name: string;
  quantity: number;
  unit: string;
}

export interface NeedCollaboratorSummary {
  organization_id: string;
  organization_name: string;
  status: CollaborationStatus;
  committed_at?: string | null;
}

export interface NeedCollaborationDTO {
  id: string;
  need_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  status: CollaborationStatus;
  proposed_contribution: string;
  contributed_resources: NeedResourceRequirement[];
  progress_percent?: number | null;
  progress_notes?: string | null;
  decision_reason?: string | null;
  reviewed_at?: string | null;
  committed_at?: string | null;
  completed_at?: string | null;
  cancelled_at?: string | null;
  cancellation_reason?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResourceCoverageSummaryItem {
  name: string;
  unit: string;
  required_quantity?: number | null;
  committed_quantity: number;
  completed_quantity: number;
  pending_requested_quantity: number;
  remaining_quantity?: number | null;
}

export interface ContributionSummaryResponse {
  requested_count: number;
  accepted_count: number;
  in_progress_count: number;
  completed_count: number;
  cancelled_or_declined_count: number;
  resource_coverage: ResourceCoverageSummaryItem[];
}

export interface NeedsCapabilities {
  can_view_needs: boolean;
  can_create_need: boolean;
  can_request_collaboration: boolean;
  can_update_collaboration: boolean;
  organization_id?: string | null;
  organization_name?: string | null;
}

export type NeedDistributionMode =
  | 'ngo_direct'
  | 'specific_ngo'
  | 'all_eligible_ngos';

export type NeedVerificationStatus =
  | 'unverified'
  | 'under_verification'
  | 'inquiry_requested'
  | 'verified'
  | 'rejected';

export type ReporterInvalidCategory =
  | 'fraudulent'
  | 'spam'
  | 'duplicate'
  | 'fabricated'
  | 'insufficient_info'
  | 'outside_scope'
  | 'other';

export interface NeedInquiryResponseInput {
  response_message: string;
  additional_context?: string | null;
}

export type NeedOccupancyStatus =
  | 'unclaimed'
  | 'claimed'
  | 'in_progress'
  | 'released_to_pool'
  | 'completed';

export interface NeedEvidenceAttachmentSummary {
  id: string;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  attachment_kind: string;
  caption?: string | null;
  uploaded_at: string;
}

export interface NeedEvidenceUploadInput {
  file_name: string;
  mime_type: string;
  content_base64: string;
  attachment_kind?:
    | 'photograph'
    | 'geo_tagged_photograph'
    | 'form_document'
    | 'supporting_document';
  caption?: string | null;
}

export interface NeedReviewFlagItem {
  code: string;
  severity: 'info' | 'warning';
  label: string;
  detail: string;
}

export interface NeedVerificationInput {
  decision: 'start_review' | 'verify' | 'reject';
  notes?: string | null;
  reason?: string | null;
}

export interface NeedAcceptInput {
  branch_id?: string | null;
  notes?: string | null;
}

export interface NeedReleaseInput {
  reason: string;
}

export interface NeedAuditLogEntry {
  id: string;
  need_id: string;
  organization_id?: string | null;
  organization_name?: string | null;
  actor_user_id: string;
  actor_role: string;
  action: string;
  from_state?: string | null;
  to_state?: string | null;
  reason?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface NeedAuditLogListResponse {
  items: NeedAuditLogEntry[];
  total: number;
}

export interface NeedPoolItem {
  id: string;
  title: string;
  description: string;
  category: NeedCategory;
  additional_categories?: NeedCategory[];
  urgency: NeedUrgency;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  country_code: string;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  required_resources: NeedResourceRequirement[];
  required_skills?: Array<Record<string, unknown>>;
  manpower_required?: boolean;
  min_manpower_required?: number | null;
  status: NeedStatus;
  source_disclosed: boolean;
  source_type?: NeedSourceType | null;
  source_label?: string | null;
  submitting_organization_name?: string | null;
  target_date?: string | null;
  timeframe_label?: string | null;
  distribution_mode?: NeedDistributionMode;
  target_organization_id?: string | null;
  target_organization_name?: string | null;
  verification_status?: NeedVerificationStatus;
  verified_at?: string | null;
  verified_by_organization_name?: string | null;
  verification_notes?: string | null;
  rejection_reason?: string | null;
  inquiry_message?: string | null;
  inquiry_requested_at?: string | null;
  inquiry_requested_by_organization_name?: string | null;
  inquiry_response?: string | null;
  inquiry_responded_at?: string | null;
  invalid_category?: string | null;
  accepted_field_submission_id?: string | null;
  occupancy_status?: NeedOccupancyStatus;
  occupancy_label?: string;
  claimed_by_my_organization?: boolean;
  is_occupied_by_other_ngo?: boolean;
  claimed_at?: string | null;
  released_to_pool_at?: string | null;
  release_reason?: string | null;
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_accuracy_meters?: number | null;
  geo_captured_at?: string | null;
  observed_at?: string | null;
  ai_assisted?: boolean;
  evidence_count?: number;
  evidence_attachments?: NeedEvidenceAttachmentSummary[];
  review_flags?: NeedReviewFlagItem[];
  can_verify?: boolean;
  can_accept_responsibility?: boolean;
  can_release_to_pool?: boolean;
  active_collaborators_count: number;
  active_collaborators: NeedCollaboratorSummary[];
  my_collaboration?: NeedCollaborationDTO | null;
  can_request_collaboration: boolean;
  created_at: string;
  updated_at: string;
}

export interface NeedDetailResponse extends NeedPoolItem {
  can_review_collaborations: boolean;
  incoming_collaboration_requests: NeedCollaborationDTO[];
  contribution_summary?: ContributionSummaryResponse | null;
}

export interface NeedPoolListResponse {
  items: NeedPoolItem[];
  total: number;
  skip: number;
  limit: number;
  capabilities: NeedsCapabilities;
}

export interface ReporterSubmissionQueueResponse {
  items: NeedPoolItem[];
  total: number;
  pending_verification_count: number;
  verified_unclaimed_count: number;
  skip: number;
  limit: number;
  capabilities: NeedsCapabilities;
}

export interface MyReporterNeedsListResponse {
  items: NeedPoolItem[];
  total: number;
}

export interface ActiveNeedItem {
  need: NeedPoolItem;
  collaboration: NeedCollaborationDTO;
  is_shared_need: boolean;
  can_update_collaboration: boolean;
  allowed_next_statuses: CollaborationStatus[];
}

export interface ActiveNeedsListResponse {
  items: ActiveNeedItem[];
  total: number;
  skip: number;
  limit: number;
  counts_by_status: Record<string, number>;
  capabilities: NeedsCapabilities;
}

export interface NeedCreateInput {
  title: string;
  description: string;
  category?: NeedCategory;
  additional_categories?: NeedCategory[];
  urgency?: NeedUrgency;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  country_code?: string;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  required_resources?: NeedResourceRequirement[];
  required_skills?: Array<Record<string, unknown>>;
  manpower_required?: boolean;
  min_manpower_required?: number | null;
  disclose_source?: boolean;
  target_date?: string | null;
  timeframe_label?: string | null;
  distribution_mode?: NeedDistributionMode | null;
  target_organization_id?: string | null;
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_accuracy_meters?: number | null;
  geo_captured_at?: string | null;
  observed_at?: string | null;
  ai_provenance?: Record<string, unknown> | null;
}

export interface CollaborationRequestInput {
  proposed_contribution: string;
  contributed_resources?: NeedResourceRequirement[];
  branch_id?: string | null;
}

export interface CollaborationUpdateInput {
  status?: CollaborationStatus | null;
  progress_percent?: number | null;
  progress_notes?: string | null;
  proposed_contribution?: string | null;
  contributed_resources?: NeedResourceRequirement[];
  reason?: string | null;
}

export interface CollaborationReviewInput {
  decision: 'approve' | 'decline';
  decision_reason?: string | null;
}

// ==============================================================================
// 6. WP7 Needs Officer Workspace Types
// ==============================================================================

export type NeedWorkflowStatus =
  | 'draft'
  | 'pending_approval'
  | 'awaiting_additional_approval'
  | 'returned_for_correction'
  | 'approved'
  | 'rejected';

export type FieldSubmissionStatus =
  | 'submitted'
  | 'under_review'
  | 'clarification_required'
  | 'processed'
  | 'rejected'
  | 'duplicate_linked';

export type AttachmentKind =
  | 'form_document'
  | 'photograph'
  | 'geo_tagged_photograph'
  | 'supporting_document';

export type AssessmentGroupStatus =
  | 'suggested'
  | 'open'
  | 'in_review'
  | 'finalized'
  | 'draft_created'
  | 'closed';

export type GroupOrigin = 'system_suggested' | 'officer_reviewed' | 'officer_created';

export type MatchingStatus = 'pending' | 'processing' | 'completed' | 'failed' | 'stale';

export type SimilarityConfidenceBand =
  | 'high_similarity'
  | 'possible_relationship'
  | 'low_similarity';

export type SimilarityDecisionState =
  | 'suggested'
  | 'confirmed_same_need'
  | 'related_but_separate'
  | 'rejected'
  | 'confirmed_duplicate';

export type GroupSubmissionRelation =
  | 'primary'
  | 'supporting'
  | 'follow_up'
  | 'duplicate'
  | 'kept_separate';

export type NeedSourceLinkType = 'source_evidence' | 'follow_up' | 'duplicate_reference';

export type NeedApprovalDecision = 'approved' | 'returned_for_correction' | 'rejected';

export type OfficerCollaborationRequestStatus =
  | 'draft'
  | 'published'
  | 'responded'
  | 'accepted'
  | 'in_progress'
  | 'completed'
  | 'issue_raised'
  | 'cancelled';

export type AssistanceType = 'resource' | 'skill' | 'manpower' | 'mixed';

export type SubmissionVerificationState =
  | 'unverified'
  | 'in_progress'
  | 'clarification_requested'
  | 'verified'
  | 'rejected';

export type DuplicateReviewState = 'pending_review' | 'cleared' | 'merged' | 'kept_separate';

export type ClinicalReviewStatus = 'not_required' | 'requested' | 'in_review' | 'completed';

export type ContactTargetRole =
  | 'beneficiary_representative'
  | 'reporter_volunteer'
  | 'local_clinic_hospital'
  | 'community_leader'
  | 'other';

export type ContactChannel = 'phone_call' | 'in_person' | 'whatsapp_or_sms' | 'email' | 'other';

export type ContactOutcome =
  | 'verified'
  | 'unanswered'
  | 'callback_scheduled'
  | 'discrepancy_found'
  | 'unreachable';

export type WorkflowStage = 'incoming_triage' | 'duplicate_review' | 'verification' | 'work_order';

export interface OfficerBranchOption {
  id: string;
  name: string;
  branch_code: string;
  is_headquarters: boolean;
  city: string;
  state_province: string;
  contact_email?: string | null;
  contact_phone?: string | null;
}

export interface OfficerContextResponse {
  user_id: string;
  user_full_name: string;
  user_email?: string | null;
  user_phone?: string | null;
  primary_actor_role: string;
  roles: string[];
  organization_id?: string | null;
  organization_name?: string | null;
  organization_contact_email?: string | null;
  organization_contact_phone?: string | null;
  organization_city?: string | null;
  organization_state?: string | null;
  is_org_wide_scope: boolean;
  accessible_branches: OfficerBranchOption[];
  can_access_workspace: boolean;
  can_review_submissions: boolean;
  can_manage_groups: boolean;
  can_manage_drafts: boolean;
  can_approve_ordinary_needs: boolean;
  can_additional_approve: boolean;
  can_access_approval_queue: boolean;
  can_manage_collaborations: boolean;
  can_manage_approval_policy: boolean;
  can_submit_field_report: boolean;
}

export interface SkillReferenceItem {
  code: string;
  label: string;
  description?: string;
}

export interface CategorySkillsReferenceItem {
  category: NeedCategory;
  label: string;
  skills: SkillReferenceItem[];
}

export interface SkillCatalogCategoryItem {
  code: string;
  label: string;
  description: string;
  need_category?: NeedCategory | null;
  is_primary: boolean;
  is_cross_cutting: boolean;
  skills: SkillReferenceItem[];
}

export interface CategorySkillsCatalogResponse {
  categories: CategorySkillsReferenceItem[];
  skill_catalog?: SkillCatalogCategoryItem[];
}

export interface OfficerAuditLogItem {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  from_status?: string | null;
  to_status?: string | null;
  actor_user_id: string;
  actor_name: string;
  actor_role?: string | null;
  reason?: string | null;
  details?: Record<string, unknown> | null;
  created_at: string;
}

export interface OfficerOverviewCounts {
  new_submissions_awaiting_review: number;
  drafts_in_progress: number;
  needs_awaiting_approval: number;
  submissions_requiring_clarification: number;
  total_open_queue?: number;
  food_nutrition_count?: number;
  healthcare_medical_count?: number;
  critical_high_count?: number;
  duplicate_review_pending_count?: number;
  clinical_review_requested_count?: number;
  work_order_ready_count?: number;
  approved_work_orders_count?: number;
  need_requests_pending_count?: number;
  need_requests_inquiry_count?: number;
}

export interface OfficerOverviewPriorityItem {
  item_type: 'need_request' | 'field_submission' | 'need_draft' | 'approval_pending';
  id: string;
  title: string;
  locality_or_branch?: string | null;
  urgency: NeedUrgency;
  status: string;
  occurred_at: string;
  source_submissions_count?: number | null;
  target_route: string;
}

export interface OfficerOverviewResponse {
  counts: OfficerOverviewCounts;
  priority_items: OfficerOverviewPriorityItem[];
  recent_activity: OfficerAuditLogItem[];
}

export interface SubmissionAttachmentMetadata {
  id: string;
  submission_id: string;
  attachment_kind: AttachmentKind;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  checksum_sha256: string;
  caption?: string | null;
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_captured_at?: string | null;
  geo_location_label?: string | null;
  is_private: boolean;
  download_url: string;
  preview_url: string;
  created_at: string;
}

export interface FoodVerificationDetails {
  nutrition_type?: string | null;
  beneficiaries_count?: number | null;
  family_count?: number | null;
  household_composition?: string | null;
  urgency_window?: string | null;
  food_items_needed: NeedResourceRequirement[];
  dietary_restrictions?: string | null;
  distribution_mode?: string | null;
  storage_availability?: string | null;
  distribution_notes?: string | null;
}

export interface MedicalVerificationDetails {
  care_category?: string | null;
  patient_group_summary?: string | null;
  symptoms_or_condition_summary?: string | null;
  prescriptions_verified: boolean;
  specialist_needed?: string | null;
  clinical_severity_band?: string | null;
  clinic_or_hospital_preference?: string | null;
  transport_needed: boolean;
  estimated_cost_band?: string | null;
  medical_items_needed: NeedResourceRequirement[];
}

export interface VerificationChecklistState {
  admin_verified: boolean;
  admin_verified_by?: string | null;
  admin_verified_at?: string | null;
  evidence_verified: boolean;
  evidence_verified_by?: string | null;
  evidence_verified_at?: string | null;
  clinical_verified: boolean;
  clinical_verified_by?: string | null;
  clinical_verified_at?: string | null;
  contact_verified: boolean;
}

export interface AiFieldDecision {
  status: 'suggested' | 'accepted' | 'edited' | 'rejected';
  human_value?: unknown;
  decided_by_name?: string | null;
  decided_at?: string | null;
}

export interface DomainVerificationData {
  food_details?: FoodVerificationDetails | null;
  medical_details?: MedicalVerificationDetails | null;
  verification_gates: VerificationChecklistState;
  ai_field_decisions: Record<string, AiFieldDecision>;
}

export interface ContactVerificationLogItem {
  id: string;
  submission_id: string;
  contact_target_role: ContactTargetRole;
  contact_channel: ContactChannel;
  contact_outcome: ContactOutcome;
  contacted_person_label?: string | null;
  summary_notes: string;
  actor_user_id: string;
  actor_name: string;
  actor_role?: string | null;
  created_at: string;
}

export interface DuplicateCandidateItem {
  id: string;
  title: string;
  status: FieldSubmissionStatus;
  category: NeedCategory;
  urgency: NeedUrgency;
  locality?: string | null;
  city: string;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  submitter_name: string;
  submitter_role: string;
  submitted_at: string;
  match_reasons: string[];
}

export interface WorkOrderCheckItem {
  code: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface WorkOrderReadinessResponse {
  is_unlocked: boolean;
  blocking_reasons: string[];
  checks: WorkOrderCheckItem[];
}

export interface WorkOrderSummaryResponse {
  need_id: string;
  title: string;
  category: NeedCategory;
  urgency: NeedUrgency;
  workflow_status: NeedWorkflowStatus;
  operational_status: NeedStatus;
  required_resources: NeedResourceRequirement[];
  contributed_resources: NeedResourceRequirement[];
  unmet_resources: NeedResourceRequirement[];
  clinical_reference?: string | null;
  dispatch_readiness_notes?: string | null;
  allocation_plan?: string | null;
  work_order_approved_at?: string | null;
  work_order_approved_by_name?: string | null;
  collaborations_count: number;
}

export interface FieldSubmissionListItem {
  id: string;
  title: string;
  short_description: string;
  submitter_user_id: string;
  submitter_name: string;
  submitter_role: string;
  submitter_membership_ref?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  beneficiary_family_info?: string | null;
  urgency: NeedUrgency;
  status: FieldSubmissionStatus;
  category?: NeedCategory;
  matching_status?: MatchingStatus;
  matching_updated_at?: string | null;
  suggested_match_count?: number;
  verification_state?: SubmissionVerificationState;
  duplicate_review_state?: DuplicateReviewState;
  clinical_review_status?: ClinicalReviewStatus;
  workflow_stage?: WorkflowStage;
  triage_priority_score?: number;
  triage_priority_label?: string;
  triage_reasons?: string[];
  attachment_count: number;
  geo_attachment_count?: number;
  contact_log_count?: number;
  potential_duplicate_count?: number;
  beneficiary_alias?: string;
  is_follow_up: boolean;
  linked_need_id?: string | null;
  source_community_need_id?: string | null;
  duplicate_of_submission_id?: string | null;
  assessment_groups?: Array<{
    id: string;
    title: string;
    group_origin?: GroupOrigin;
    is_finalized?: boolean;
  }>;
  submitted_at: string;
  updated_at: string;
}

export interface FieldSubmissionListResponse {
  items: FieldSubmissionListItem[];
  total: number;
  skip: number;
  limit: number;
}

export type DocumentUnderstandingState =
  | 'understood_for_human_review'
  | 'needs_clarification'
  | 'conflicting_information'
  | 'insufficient_or_unreadable'
  | 'ocr_unavailable'
  | 'privacy_blocked'
  | 'ai_unavailable'
  | 'stale_extraction'
  | 'human_reviewed';

export interface SubmissionUnderstandInput {
  attachment_id?: string | null;
  document_kind?: 'field_report' | 'ngo_document';
  language_hint?: string;
}

export interface FieldSubmissionDetail extends FieldSubmissionListItem {
  description: string;
  address_line?: string | null;
  country_code: string;
  organization_id: string;
  organization_name: string;
  source_of_information?: string | null;
  additional_notes?: string | null;
  additional_feedback?: string | null;
  review_notes?: string | null;
  clarification_request_notes?: string | null;
  clarification_response_notes?: string | null;
  clarification_responded_at?: string | null;
  duplicate_reason?: string | null;
  duplicate_of_title?: string | null;
  linked_need_title?: string | null;
  rejection_reason?: string | null;
  reviewed_by_name?: string | null;
  reviewed_at?: string | null;
  ai_extraction_result?: Record<string, unknown> | null;
  ai_understanding_state?: DocumentUnderstandingState | string | null;
  ai_understanding_stale?: boolean;
  ai_understanding_stale_reason?: string | null;
  ai_understanding_provenance?: Record<string, unknown> | null;
  translation_stale?: boolean;
  translation_stale_reason?: string | null;
  translation_provenance?: Record<string, unknown> | null;
  beneficiary_contact_name?: string | null;
  beneficiary_contact_phone?: string | null;
  beneficiary_contact_email?: string | null;
  clinical_review_requested_at?: string | null;
  clinical_review_notes?: string | null;
  clinical_reviewer_name?: string | null;
  domain_verification_data?: DomainVerificationData | null;
  contact_verification_logs?: ContactVerificationLogItem[];
  duplicate_candidates?: DuplicateCandidateItem[];
  similarity_matches?: SimilarityMatchItem[];
  intake_provenance?: Record<string, unknown> | null;
  additional_categories?: string[];
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_accuracy_meters?: number | null;
  geo_captured_at?: string | null;
  observed_at?: string | null;
  original_submission_snapshot?: Record<string, unknown> | null;
  merged_duplicates?: FieldSubmissionListItem[];
  linked_work_order?: WorkOrderSummaryResponse | null;
  work_order_readiness?: WorkOrderReadinessResponse | null;
  attachments: SubmissionAttachmentMetadata[];
  assessment_group_ids: string[];
  audit_history: OfficerAuditLogItem[];
}

export interface SubmissionVerificationUpdateInput {
  category?: NeedCategory | null;
  urgency?: NeedUrgency | null;
  verification_state?: SubmissionVerificationState | null;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  beneficiary_contact_name?: string | null;
  beneficiary_contact_phone?: string | null;
  beneficiary_contact_email?: string | null;
  admin_verified?: boolean | null;
  evidence_verified?: boolean | null;
  contact_verified?: boolean | null;
  food_details?: FoodVerificationDetails | null;
  medical_details?: MedicalVerificationDetails | null;
  ai_field_decisions?: Record<string, AiFieldDecision> | null;
  verification_notes?: string | null;
}

export interface SubmissionContactLogCreateInput {
  contact_target_role: ContactTargetRole;
  contact_channel: ContactChannel;
  contact_outcome: ContactOutcome;
  contacted_person_label?: string | null;
  summary_notes: string;
}

export interface SubmissionClinicalReviewInput {
  action: 'request' | 'start_review' | 'complete';
  notes?: string | null;
  reviewer_name?: string | null;
  clinical_verified?: boolean | null;
}

export interface SubmissionDuplicateReviewInput {
  action: 'confirm_unique' | 'merge_into_primary' | 'keep_separate';
  secondary_submission_ids?: string[];
  primary_submission_id?: string | null;
  reason: string;
  reconcile_affected_people?: number | null;
  reconcile_affected_families?: number | null;
}

export interface SubmissionWorkOrderApproveInput {
  title?: string | null;
  description?: string | null;
  urgency?: NeedUrgency | null;
  required_resources?: NeedResourceRequirement[];
  contributed_resources?: NeedResourceRequirement[];
  required_skills?: SkillRequirementInput[];
  manpower_required?: boolean;
  min_manpower_required?: number | null;
  clinical_reference?: string | null;
  allocation_plan?: string | null;
  dispatch_readiness_notes?: string | null;
  approval_reason?: string | null;
}

export interface FieldSubmissionCreateInput {
  title: string;
  description: string;
  branch_id?: string | null;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  country_code?: string;
  address_line?: string | null;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  beneficiary_family_info?: string | null;
  urgency?: NeedUrgency;
  source_of_information?: string | null;
  additional_notes?: string | null;
  additional_feedback?: string | null;
  submitter_membership_ref?: string | null;
  is_follow_up?: boolean;
  linked_need_id?: string | null;
  category?: NeedCategory | null;
  additional_categories?: NeedCategory[];
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_accuracy_meters?: number | null;
  geo_captured_at?: string | null;
  observed_at?: string | null;
  beneficiary_contact_name?: string | null;
  beneficiary_contact_phone?: string | null;
  beneficiary_contact_email?: string | null;
  intake_provenance?: Record<string, unknown> | null;
}

export interface SimilarityMatchItem {
  id: string;
  source_submission_id: string;
  target_submission_id: string;
  other_submission_id: string;
  other_submission_title: string;
  other_submission_locality?: string | null;
  other_submission_pin_code?: string | null;
  other_submission_landmark?: string | null;
  other_submission_category: NeedCategory;
  other_submission_urgency: NeedUrgency;
  other_submission_status: FieldSubmissionStatus;
  other_submitted_at?: string | null;
  target_group_id?: string | null;
  similarity_score: number;
  confidence_band: SimilarityConfidenceBand;
  layer_scores: Record<string, number>;
  explanations: string[];
  conflicts: string[];
  decision_state: SimilarityDecisionState;
  decided_at?: string | null;
  decision_notes?: string | null;
  match_eligibility_state?: string;
  is_ai_supported_match?: boolean;
  presentation_label?: string;
  human_review_required?: boolean;
  ai_verification_status?: string | null;
  ai_verification_stale?: boolean;
  ai_verified_at?: string | null;
  ai_verification_explanation?: string | null;
  ai_supporting_factors?: string[];
  ai_conflicting_signals?: string[];
  ai_limitations?: string[];
  ai_missing_context?: string[];
  ai_evidence_strength?: string | null;
  ai_verification_provenance?: Record<string, unknown> | null;
}

export interface MatchingEngineStatusResponse {
  queued_jobs: number;
  running_jobs: number;
  failed_jobs: number;
  completed_jobs: number;
  pending_submissions: number;
  suggested_clusters_count: number;
  finalized_group_alerts_count: number;
  last_completed_at?: string | null;
  semantic_matching_enabled: boolean;
  ai_matching_verification_enabled?: boolean;
  ai_cluster_verification_enabled?: boolean;
  ai_provider: string;
}

export interface MatchingReconcileResponse {
  enqueued: number;
  stale_reset: number;
  processed: number;
  succeeded: number;
  failed: number;
}

export interface SubmissionIntakeExtractInput {
  raw_text?: string | null;
  file_name?: string | null;
  mime_type?: string | null;
  file_content_base64?: string | null;
}

export interface SubmissionIntakeExtractResponse {
  extracted_text: string;
  suggested_fields: Record<string, unknown>;
  field_confidence: Record<string, string>;
  uncertain_fields: string[];
  missing_fields: string[];
  warnings: string[];
  intake_provenance: Record<string, unknown>;
}

export interface SubmissionCorrectionInput {
  title?: string | null;
  description?: string | null;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city?: string | null;
  district?: string | null;
  state_province?: string | null;
  category?: NeedCategory | null;
  urgency?: NeedUrgency | null;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  beneficiary_family_info?: string | null;
  additional_feedback?: string | null;
  address_line?: string | null;
  source_of_information?: string | null;
  additional_notes?: string | null;
  correction_reason: string;
}

export interface SubmissionAttachmentUploadInput {
  file_name: string;
  mime_type?: string | null;
  file_content_base64: string;
  attachment_kind?: AttachmentKind;
  caption?: string | null;
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_captured_at?: string | null;
  geo_location_label?: string | null;
}

export interface GroupConflictValueItem {
  submission_id: string;
  submission_title: string;
  value: string;
}

export interface GroupConflictItem {
  field_name: string;
  label: string;
  values: GroupConflictValueItem[];
}

export interface AssessmentGroupMemberSubmission {
  link_id: string;
  relation_type: GroupSubmissionRelation;
  notes?: string | null;
  added_at: string;
  submission: FieldSubmissionListItem;
}

export type ClusterEligibilityState =
  | 'candidate_cluster'
  | 'verification_pending'
  | 'verification_supported'
  | 'verification_unsupported'
  | 'verification_insufficient'
  | 'verification_conflicting'
  | 'verification_unavailable'
  | 'human_review_required'
  | 'human_confirmed'
  | 'human_rejected'
  | 'stale';

export type ClusterHumanReviewDecision = 'confirmed' | 'rejected';

export interface AssessmentGroupListItem {
  id: string;
  title: string;
  locality?: string | null;
  primary_pin_code?: string | null;
  primary_landmark?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  status: AssessmentGroupStatus;
  group_origin?: GroupOrigin;
  is_finalized?: boolean;
  finalized_at?: string | null;
  cluster_version?: number;
  submission_count: number;
  distinct_volunteer_count?: number;
  primary_category?: NeedCategory;
  categories?: NeedCategory[];
  highest_urgency?: NeedUrgency;
  priority_score?: number;
  confirmed_duplicate_count?: number;
  pending_duplicate_count?: number;
  new_submissions_count?: number;
  earliest_submission_at?: string | null;
  latest_submission_at?: string | null;
  has_conflicts: boolean;
  similarity_summary?: Record<string, unknown> | null;
  finalized_alerts_count?: number;
  linked_need_id?: string | null;
  linked_need_title?: string | null;
  linked_need_workflow_status?: NeedWorkflowStatus | null;
  cluster_eligibility_state?: ClusterEligibilityState | string;
  is_ai_supported_cluster?: boolean;
  cluster_presentation_label?: string;
  human_review_required?: boolean;
  ai_verification_status?: string | null;
  ai_verification_stale?: boolean;
  ai_verified_at?: string | null;
  ai_verification_explanation?: string | null;
  ai_supporting_factors?: string[];
  ai_conflicting_signals?: string[];
  ai_limitations?: string[];
  ai_missing_context?: string[];
  ai_group_cohesion_assessment?: string | null;
  ai_recommended_action?: string | null;
  ai_evidence_strength?: string | null;
  ai_verification_provenance?: Record<string, unknown> | null;
  human_review_decision?: ClusterHumanReviewDecision | null;
  human_reviewed_at?: string | null;
  human_review_notes?: string | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface AssessmentGroupListResponse {
  items: AssessmentGroupListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface AssessmentGroupDetail extends AssessmentGroupListItem {
  notes?: string | null;
  submissions: AssessmentGroupMemberSubmission[];
  conflicts: GroupConflictItem[];
  finalized_group_alerts?: SimilarityMatchItem[];
  audit_history: OfficerAuditLogItem[];
}

export interface AssessmentGroupDeleteResponse {
  deleted_group_id: string;
  title: string;
  detached_submission_ids: string[];
  detached_need_ids: string[];
  message: string;
}

export type SubmissionQueueScope = 'active' | 'progressed' | 'all';

export interface SkillRequirementInput {
  category_code?: string | null;
  category_label?: string | null;
  skill_code: string;
  skill_label?: string | null;
  min_people: number;
}

export interface SourceSubmissionSummary {
  id: string;
  title: string;
  submitter_name: string;
  submitter_role: string;
  locality?: string | null;
  city: string;
  urgency: NeedUrgency;
  status: FieldSubmissionStatus;
  link_type: NeedSourceLinkType;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  attachment_count: number;
  submitted_at: string;
}

export interface NeedApprovalRecordDTO {
  id: string;
  step_number: number;
  approver_user_id: string;
  approver_name: string;
  approver_role: string;
  decision: NeedApprovalDecision;
  policy_applied: string;
  reason?: string | null;
  decided_at: string;
}

export interface NeedDraftListItem {
  id: string;
  title: string;
  category: NeedCategory;
  urgency: NeedUrgency;
  workflow_status: NeedWorkflowStatus;
  branch_id?: string | null;
  branch_name?: string | null;
  locality?: string | null;
  city: string;
  state_province: string;
  assessment_group_id?: string | null;
  assessment_group_title?: string | null;
  source_submissions_count: number;
  created_by_name: string;
  missing_required_fields: string[];
  rejection_or_return_reason?: string | null;
  updated_at: string;
  created_at: string;
}

export interface NeedDraftListResponse {
  items: NeedDraftListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface NeedDraftDetail extends NeedDraftListItem {
  description: string;
  address_line?: string | null;
  district?: string | null;
  pin_code?: string | null;
  country_code: string;
  required_skills: SkillRequirementInput[];
  manpower_required: boolean;
  min_manpower_required?: number | null;
  required_resources: NeedResourceRequirement[];
  target_date?: string | null;
  timeframe_label?: string | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  contact_email?: string | null;
  is_sensitive_or_high_impact: boolean;
  required_approvals_count: number;
  policy_label: string;
  fields_requiring_confirmation: string[];
  ai_provenance?: Record<string, unknown> | null;
  draft_readiness_state?: NeedDraftReadinessState | string | null;
  ai_context_stale?: boolean;
  ai_context_stale_reason?: string | null;
  inventory_assistance_stale?: boolean;
  inventory_assistance_stale_reason?: string | null;
  inventory_assistance_provenance?: Record<string, unknown> | null;
  translation_stale?: boolean;
  translation_stale_reason?: string | null;
  translation_provenance?: Record<string, unknown> | null;
  submitted_for_approval_at?: string | null;
  approved_at?: string | null;
  approved_by_name?: string | null;
  source_submissions: SourceSubmissionSummary[];
  approval_history: NeedApprovalRecordDTO[];
  audit_history: OfficerAuditLogItem[];
}

export interface NeedDraftCreateInput {
  title: string;
  description?: string;
  branch_id?: string | null;
  assessment_group_id?: string | null;
  source_submission_ids?: string[];
  address_line?: string | null;
  locality?: string | null;
  city?: string;
  district?: string | null;
  state_province?: string;
  pin_code?: string | null;
  country_code?: string;
  urgency?: NeedUrgency;
  category?: NeedCategory;
  required_skills?: SkillRequirementInput[];
  manpower_required?: boolean;
  min_manpower_required?: number | null;
  required_resources?: NeedResourceRequirement[];
  target_date?: string | null;
  timeframe_label?: string | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  contact_email?: string | null;
  is_sensitive_or_high_impact?: boolean;
  ai_provenance?: Record<string, unknown> | null;
}

export interface NeedDraftUpdateInput extends Partial<NeedDraftCreateInput> {}

export type NeedDraftReadinessState =
  | 'ready_for_human_review'
  | 'needs_clarification'
  | 'conflicting_source_information'
  | 'insufficient_evidence'
  | 'ai_unavailable'
  | 'stale_draft'
  | 'human_edited'
  | 'human_submitted';

export type NeedDraftAiAvailabilityState =
  | 'ai_disabled'
  | 'ai_unavailable'
  | 'quota_exhausted'
  | 'cooldown_active'
  | 'user_preference_disabled'
  | 'privacy_blocked'
  | 'ai_generated';

export interface NeedDraftAiAssistRequest {
  assessment_group_id?: string | null;
  source_submission_ids?: string[];
  draft_id?: string | null;
}

export interface AiSourceReportReference {
  submission_id: string;
  title: string;
  status: FieldSubmissionStatus;
  verification_state: SubmissionVerificationState;
  duplicate_review_state: DuplicateReviewState;
  urgency: NeedUrgency;
  category: NeedCategory;
  submitted_at: string;
}

export interface NeedDraftAiAssistResponse {
  suggested_title: string;
  problem_summary: string;
  category: NeedCategory;
  urgency: NeedUrgency;
  locality?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  pin_code?: string | null;
  country_code: string;
  recommended_resources: NeedResourceRequirement[];
  evidence_summary: string;
  source_report_references: AiSourceReportReference[];
  uncertain_fields: string[];
  verification_warnings: string[];
  ai_provenance: Record<string, unknown>;
  readiness_state?: NeedDraftReadinessState | string;
  readiness_label?: string;
  ai_availability_state?: NeedDraftAiAvailabilityState | string;
  external_ai_used?: boolean;
  human_review_required?: boolean;
  missing_information?: string[];
  ambiguities?: string[];
  conflicting_evidence?: string[];
  relevant_time_window?: string | null;
  evidence_strength?: string | null;
  source_context_fingerprint?: string | null;
  deterministic_baseline?: Record<string, unknown>;
}

export interface NeedIntakeAiExtractRequest {
  requirement_text: string;
  branch_id?: string | null;
  language_hint?: string;
}

export interface NeedIntakeAiExtractResponse {
  success: boolean;
  ai_availability_state: string;
  external_ai_used: boolean;
  human_review_required: boolean;
  provider_id?: string | null;
  model_id?: string | null;
  gateway_request_id?: string | null;
  error_category?: string | null;
  error_message?: string | null;
  title?: string | null;
  category?: NeedCategory | null;
  subcategory?: string | null;
  description?: string | null;
  required_resources: NeedResourceRequirement[];
  address_line?: string | null;
  locality?: string | null;
  city?: string | null;
  district?: string | null;
  state_province?: string | null;
  pin_code?: string | null;
  country_code?: string | null;
  urgency?: NeedUrgency | null;
  requested_deadline_text?: string | null;
  target_date?: string | null;
  beneficiary_description?: string | null;
  supporting_information?: string | null;
  missing_information: string[];
  ambiguities: string[];
  validation_warnings: string[];
  suggested_fields: string[];
  redacted_fields: string[];
  ai_provenance: Record<string, unknown>;
}

export interface ApprovalQueueItem extends NeedDraftListItem {
  required_approvals_count: number;
  completed_approvals_count: number;
  policy_label: string;
  is_sensitive_or_high_impact: boolean;
  submitted_for_approval_at?: string | null;
  can_caller_approve_now: boolean;
  cannot_approve_reason?: string | null;
}

export interface ApprovalQueueListResponse {
  items: ApprovalQueueItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface ApprovalDetailResponse extends NeedDraftDetail {
  completed_approvals_count: number;
  can_caller_approve_now: boolean;
  cannot_approve_reason?: string | null;
}

export interface NgoNeedApprovalPolicyDTO {
  organization_id: string;
  ordinary_required_approvers: number;
  sensitive_required_approvers: number;
  require_additional_approval_for_critical: boolean;
  high_manpower_threshold?: number | null;
  allow_ngo_admin_additional_approval: boolean;
  allow_self_approval_ordinary: boolean;
  updated_at?: string | null;
}

export interface NgoNeedApprovalPolicyUpdateInput {
  ordinary_required_approvers: number;
  sensitive_required_approvers: number;
  require_additional_approval_for_critical: boolean;
  high_manpower_threshold?: number | null;
  allow_ngo_admin_additional_approval: boolean;
  allow_self_approval_ordinary: boolean;
}

export interface ApprovedNeedLinkedCollaborationSummary {
  id: string;
  title: string;
  status: OfficerCollaborationRequestStatus;
  pool_need_id?: string | null;
}

export interface ApprovedNeedListItem {
  id: string;
  title: string;
  category: NeedCategory;
  urgency: NeedUrgency;
  branch_id?: string | null;
  branch_name?: string | null;
  locality?: string | null;
  city: string;
  state_province: string;
  approved_at?: string | null;
  approved_by_name?: string | null;
  operational_need_status: NeedStatus;
  my_active_contribution_status?: CollaborationStatus | null;
  my_active_progress_percent?: number | null;
  linked_collaboration_request?: ApprovedNeedLinkedCollaborationSummary | null;
  follow_up_submissions_count: number;
  need_detail_route: string;
}

export interface ApprovedNeedsListResponse {
  items: ApprovedNeedListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface OfficerCollaborationRequestCreateInput {
  source_need_id: string;
  title: string;
  assistance_sought: string;
  assistance_type?: AssistanceType;
  requested_resources?: NeedResourceRequirement[];
  requested_skills?: SkillRequirementInput[];
  manpower_needed?: number | null;
  urgency?: NeedUrgency;
  publish_immediately?: boolean;
}

export interface OfficerCollaborationRequestListItem {
  id: string;
  source_need_id: string;
  source_need_title: string;
  pool_need_id?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  title: string;
  assistance_sought: string;
  assistance_type: AssistanceType;
  requested_resources: NeedResourceRequirement[];
  requested_skills: SkillRequirementInput[];
  manpower_needed?: number | null;
  urgency: NeedUrgency;
  status: OfficerCollaborationRequestStatus;
  published_at?: string | null;
  response_count: number;
  pending_response_count: number;
  accepted_ngo_names: string[];
  completed_at?: string | null;
  issue_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface OfficerCollaborationRequestListResponse {
  items: OfficerCollaborationRequestListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface OfficerCollaborationRequestDetail
  extends OfficerCollaborationRequestListItem {
  source_need_category: NeedCategory;
  source_need_city: string;
  source_need_state: string;
  responses: NeedCollaborationDTO[];
  audit_history: OfficerAuditLogItem[];
}


// ==============================================================================
// Mobile OTP Members, Volunteer Invitations, Government ID KYC & Independent Field Reports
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
  email?: string | null;
  invitee_name?: string | null;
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
  invitee_email?: string | null;
  invitee_name?: string | null;
  existing_user_id?: string | null;
  is_existing_user: boolean;
  intended_role: string;
  invite_code: string;
  message?: string | null;
  delivery_channel: string;
  delivery_status: string;
  resend_count?: number;
  last_resent_at?: string | null;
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

// ============================================================================
// Complete Volunteer Onboarding, Applications, Direct Registration & Consents
// ============================================================================

export type VolunteerApplicationStatus =
  | 'draft'
  | 'submitted'
  | 'under_review'
  | 'additional_info_requested'
  | 'resubmitted'
  | 'approved'
  | 'rejected'
  | 'withdrawn';

export type BackgroundCheckStatus =
  | 'not_required'
  | 'not_started'
  | 'pending'
  | 'submitted'
  | 'under_review'
  | 'verified'
  | 'rejected'
  | 'expired';

export type VolunteerOccupation =
  | 'student'
  | 'employed'
  | 'self_employed'
  | 'unemployed'
  | 'retired'
  | 'other';

export type VolunteerDocumentCategory =
  | 'qualification'
  | 'background_check'
  | 'guardian_consent'
  | 'other';

export type VolunteerConsentType =
  | 'volunteer_declaration'
  | 'accuracy_declaration'
  | 'privacy_data_consent'
  | 'document_processing_consent'
  | 'ngo_volunteer_terms'
  | 'guardian_consent';

export interface UserProfileDTO {
  user_id: string;
  full_name?: string | null;
  phone?: string | null;
  email?: string | null;
  contact_email?: string | null;
  profile_photo_url?: string | null;
  address_line?: string | null;
  location_locality?: string | null;
  location_district?: string | null;
  account_status: string;
  member_code?: string | null;
  account_category?: 'volunteer' | 'independent_worker' | 'donor' | null;
  roles: string[];
  skills: string[];
  qualifications?: string[];
  languages: string[];
  availability?: string | null;
  is_available?: boolean;
  availability_locked?: boolean;
  availability_lock_reason?: string | null;
  manual_unavailable_reason?: string | null;
  ai_assist_enabled?: boolean;
  active_assignments_count?: number;
  experience_summary?: string | null;
  role_specific_notes?: string | null;
  location_city?: string | null;
  location_state?: string | null;
  location_postal_code?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  government_id?: GovernmentIDMetadataDTO | null;
  memberships: MemberSummaryDTO[];
}

export interface WorkerProfileUpdateInput {
  full_name?: string | null;
  contact_email?: string | null;
  profile_photo_url?: string | null;
  address_line?: string | null;
  location_locality?: string | null;
  location_city?: string | null;
  location_district?: string | null;
  location_state?: string | null;
  location_postal_code?: string | null;
  skills?: string[] | null;
  qualifications?: string[] | null;
  languages?: string[] | null;
  availability?: string | null;
  experience_summary?: string | null;
  role_specific_notes?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  ai_assist_enabled?: boolean | null;
}

export interface AvailabilityStatusResponse {
  is_available: boolean;
  is_locked: boolean;
  lock_reason?: string | null;
  manual_unavailable_reason?: string | null;
  active_assignments_count: number;
  availability_preference?: string | null;
}

export interface AvailabilityUpdateInput {
  is_available: boolean;
  unavailable_reason?: string | null;
  availability_preference?: string | null;
}

export type VolunteerAssignmentStatus =
  | 'pending_acceptance'
  | 'accepted'
  | 'in_progress'
  | 'completed'
  | 'declined'
  | 'cancelled';

export interface AssignmentCompletionEvidenceItem {
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  caption?: string | null;
  uploaded_at?: string | null;
}

export interface VolunteerTaskAssignmentDTO {
  id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  need_id?: string | null;
  need_title?: string | null;
  collaboration_id?: string | null;
  assigned_user_id: string;
  assigned_user_name?: string | null;
  assigned_member_code?: string | null;
  assigned_by_user_id?: string | null;
  title: string;
  description: string;
  instructions?: string | null;
  location_text?: string | null;
  city?: string | null;
  state_province?: string | null;
  required_skills: string[];
  urgency: NeedUrgency;
  status: VolunteerAssignmentStatus;
  scheduled_date?: string | null;
  due_at?: string | null;
  coordinator_name?: string | null;
  coordinator_phone?: string | null;
  coordinator_email?: string | null;
  progress_percent: number;
  progress_notes?: string | null;
  completion_notes?: string | null;
  completion_evidence: AssignmentCompletionEvidenceItem[];
  accepted_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  declined_at?: string | null;
  decline_reason?: string | null;
  cancelled_at?: string | null;
  cancelled_by_user_id?: string | null;
  cancellation_reason?: string | null;
  reassigned_from_assignment_id?: string | null;
  reassignment_reason?: string | null;
  created_at: string;
  updated_at: string;
}

export interface OrganizationAssignmentListResponse {
  items: VolunteerTaskAssignmentDTO[];
  total: number;
  counts_by_status: Record<string, number>;
  can_manage_assignments: boolean;
}

export interface OrganizationAssignmentDetailResponse {
  assignment: VolunteerTaskAssignmentDTO;
  audit_history: MemberAuditLogDTO[];
}

export interface VolunteerTaskAssignmentActionResponse {
  assignment: VolunteerTaskAssignmentDTO;
  availability: AvailabilityStatusResponse;
}

export interface VolunteerTaskAssignmentListResponse {
  items: VolunteerTaskAssignmentDTO[];
  total: number;
  availability: AvailabilityStatusResponse;
}

export interface VolunteerTaskAssignmentCreateInput {
  assigned_user_id: string;
  branch_id?: string | null;
  need_id?: string | null;
  collaboration_id?: string | null;
  title: string;
  description: string;
  instructions?: string | null;
  location_text?: string | null;
  city?: string | null;
  state_province?: string | null;
  required_skills?: string[];
  urgency?: NeedUrgency;
  scheduled_date?: string | null;
  due_at?: string | null;
  coordinator_name?: string | null;
  coordinator_phone?: string | null;
  coordinator_email?: string | null;
}

export interface AssignmentProgressUpdateInput {
  status?: VolunteerAssignmentStatus | null;
  progress_percent?: number | null;
  progress_notes?: string | null;
}

export interface AssignmentCompleteInput {
  completion_notes?: string | null;
  completion_evidence?: AssignmentCompletionEvidenceItem[];
}

export interface AssignmentCancelInput {
  reason: string;
}

export interface AssignmentReassignInput {
  new_assigned_user_id: string;
  branch_id?: string | null;
  reason: string;
  instructions?: string | null;
}

export interface EligibleVolunteerBranchDTO {
  id: string;
  name: string;
  city?: string | null;
  state_province?: string | null;
  is_headquarters: boolean;
}

export interface EligibleVolunteerNgoDTO {
  id: string;
  name: string;
  display_name?: string | null;
  description?: string | null;
  category: string;
  city?: string | null;
  state_province?: string | null;
  operating_areas?: string | null;
  branches: EligibleVolunteerBranchDTO[];
}

export interface VolunteerOnboardingConfigDTO {
  default_state: string;
  default_country: string;
  west_bengal_districts: string[];
  areas_of_interest: string[];
  skills: string[];
  occupations: VolunteerOccupation[];
  availability_days: string[];
  availability_time_slots: string[];
  consent_version: string;
  safeguarding_policy: {
    adult_minimum_age: number;
    minor_minimum_age: number;
    guardian_consent_required_under_18: boolean;
    note: string;
  };
}

export interface VolunteerQualificationEntry {
  title: string;
  institution?: string | null;
  year?: string | null;
  details?: string | null;
}

export interface VolunteerExperienceEntry {
  organization_name?: string | null;
  duration?: string | null;
  role?: string | null;
  responsibilities?: string | null;
  description?: string | null;
}

export interface VolunteerConsentInput {
  consent_type: VolunteerConsentType;
  agreement_version: string;
  accepted: boolean;
}

export interface InlineGovIDInput {
  document_type: GovernmentIDType;
  document_number?: string | null;
  front_file_name: string;
  front_mime_type?: string | null;
  front_content_base64: string;
  back_file_name?: string | null;
  back_mime_type?: string | null;
  back_content_base64?: string | null;
}

export interface InlineSupportingDocumentInput {
  category: VolunteerDocumentCategory;
  title?: string | null;
  file_name: string;
  mime_type?: string | null;
  content_base64: string;
}

export interface VolunteerApplicationCreateRequest {
  organization_id: string;
  branch_id?: string | null;
  full_name: string;
  date_of_birth: string;
  gender?: string | null;
  primary_phone: string;
  whatsapp_same_as_primary: boolean;
  whatsapp_phone?: string | null;
  email: string;
  address_line: string;
  city_locality: string;
  district: string;
  state: string;
  pin_code: string;
  country: string;
  emergency_contact_name: string;
  emergency_contact_relationship: string;
  emergency_contact_phone: string;
  emergency_contact_alternate?: string | null;
  availability_days: string[];
  availability_time_slots: string[];
  preferred_hours_per_week?: number | null;
  availability_notes?: string | null;
  areas_of_interest: string[];
  skills: string[];
  qualifications: VolunteerQualificationEntry[];
  occupation: VolunteerOccupation;
  occupation_details?: string | null;
  has_prior_experience: boolean;
  experience_entries: VolunteerExperienceEntry[];
  government_id?: InlineGovIDInput | null;
  supporting_documents?: InlineSupportingDocumentInput[];
  medical_safety_notes?: string | null;
  medical_info_consent_given?: boolean;
  guardian_name?: string | null;
  guardian_relationship?: string | null;
  guardian_phone?: string | null;
  guardian_email?: string | null;
  consents: VolunteerConsentInput[];
  save_as_draft?: boolean;
}

export interface VolunteerApplicationUpdateRequest {
  branch_id?: string | null;
  full_name?: string;
  gender?: string | null;
  whatsapp_same_as_primary?: boolean;
  whatsapp_phone?: string | null;
  email?: string;
  address_line?: string;
  city_locality?: string;
  district?: string;
  state?: string;
  pin_code?: string;
  country?: string;
  emergency_contact_name?: string;
  emergency_contact_relationship?: string;
  emergency_contact_phone?: string;
  emergency_contact_alternate?: string | null;
  availability_days?: string[];
  availability_time_slots?: string[];
  preferred_hours_per_week?: number | null;
  availability_notes?: string | null;
  areas_of_interest?: string[];
  skills?: string[];
  qualifications?: VolunteerQualificationEntry[];
  occupation?: VolunteerOccupation;
  occupation_details?: string | null;
  has_prior_experience?: boolean;
  experience_entries?: VolunteerExperienceEntry[];
  medical_safety_notes?: string | null;
  medical_info_consent_given?: boolean;
  guardian_name?: string | null;
  guardian_relationship?: string | null;
  guardian_phone?: string | null;
  guardian_email?: string | null;
  government_id?: InlineGovIDInput | null;
  resubmit?: boolean;
  resubmission_note?: string | null;
}

export interface VolunteerApplicationDocumentDTO {
  id: string;
  application_id: string;
  category: VolunteerDocumentCategory;
  title?: string | null;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  is_encrypted: boolean;
  verification_status: string;
  created_at: string;
}

export interface VolunteerConsentDTO {
  id: string;
  consent_type: VolunteerConsentType;
  agreement_version: string;
  accepted: boolean;
  accepted_at: string;
}

export interface VolunteerApplicationEventDTO {
  id: string;
  event_type: string;
  from_status?: string | null;
  to_status?: string | null;
  reason?: string | null;
  actor_user_id?: string | null;
  created_at: string;
}

export interface VolunteerApplicationSummaryDTO {
  id: string;
  application_code: string;
  user_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  full_name: string;
  calculated_age: number;
  is_minor: boolean;
  primary_phone: string;
  email: string;
  city_locality: string;
  district: string;
  state: string;
  occupation: VolunteerOccupation;
  areas_of_interest: string[];
  skills: string[];
  status: VolunteerApplicationStatus;
  background_check_status: BackgroundCheckStatus;
  gov_id_status?: GovernmentIDVerificationStatus | null;
  additional_info_request_reason?: string | null;
  rejection_reason?: string | null;
  approved_membership_id?: string | null;
  member_code?: string | null;
  membership_status?: MembershipStatus | null;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface VolunteerApplicationDetailDTO extends VolunteerApplicationSummaryDTO {
  date_of_birth: string;
  gender?: string | null;
  whatsapp_same_as_primary: boolean;
  whatsapp_phone: string;
  address_line: string;
  pin_code: string;
  country: string;
  emergency_contact_name: string;
  emergency_contact_relationship: string;
  emergency_contact_phone: string;
  emergency_contact_alternate?: string | null;
  availability_days: string[];
  availability_time_slots: string[];
  preferred_hours_per_week?: number | null;
  availability_notes?: string | null;
  qualifications: VolunteerQualificationEntry[];
  occupation_details?: string | null;
  has_prior_experience: boolean;
  experience_entries: VolunteerExperienceEntry[];
  government_id_document_id?: string | null;
  government_id_metadata?: GovernmentIDMetadataDTO | null;
  background_check_notes?: string | null;
  background_check_updated_at?: string | null;
  medical_safety_notes?: string | null;
  medical_info_consent_given: boolean;
  guardian_name?: string | null;
  guardian_relationship?: string | null;
  guardian_phone?: string | null;
  guardian_email?: string | null;
  internal_review_notes?: string | null;
  documents: VolunteerApplicationDocumentDTO[];
  consents: VolunteerConsentDTO[];
  events: VolunteerApplicationEventDTO[];
}

export interface VolunteerApplicationCreateResponse {
  application: VolunteerApplicationSummaryDTO;
  tracking_token: string;
  existing_account_reused: boolean;
}

export interface VolunteerApplicationTrackResponse {
  id: string;
  application_code: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  full_name: string;
  status: VolunteerApplicationStatus;
  background_check_status: BackgroundCheckStatus;
  additional_info_request_reason?: string | null;
  rejection_reason?: string | null;
  member_code?: string | null;
  membership_status?: MembershipStatus | null;
  submitted_at?: string | null;
  reviewed_at?: string | null;
  can_edit_and_resubmit: boolean;
  can_withdraw: boolean;
  tracking_token?: string | null;
  events: VolunteerApplicationEventDTO[];
}

export interface VolunteerApplicationListResponse {
  items: VolunteerApplicationSummaryDTO[];
  total: number;
  page: number;
  page_size: number;
}

export interface VolunteerDashboardSummaryDTO {
  organization_id: string;
  active_volunteers: number;
  pending_applications: number;
  under_review_applications: number;
  additional_info_requested: number;
  pending_invitations: number;
  volunteers_requiring_verification: number;
  recent_activity: Array<{
    id: string;
    action: string;
    target_user_id: string;
    branch_id?: string | null;
    details?: Record<string, unknown> | null;
    created_at: string;
  }>;
}

export interface DirectRegisterVolunteerRequest {
  full_name: string;
  phone: string;
  email?: string | null;
  branch_id?: string | null;
  skills?: string[];
  areas_of_interest?: string[];
  availability?: string | null;
  location_city?: string | null;
  location_state?: string | null;
  location_postal_code?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  notes?: string | null;
}

export interface DirectRegisterVolunteerResponse {
  membership_id: string;
  member_code: string;
  user_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  full_name: string;
  phone: string;
  status: MembershipStatus;
  phone_verified: boolean;
  existing_account_reused: boolean;
  notification_sent: boolean;
  message: string;
}

export interface VolunteerInvitationPublicLookupDTO {
  invite_code: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  intended_role: string;
  status: VolunteerInvitationStatus;
  invitee_phone_masked: string;
  invitee_name?: string | null;
  is_existing_user: boolean;
  expires_at: string;
  is_valid: boolean;
  message?: string | null;
}

export interface VolunteerInvitationAcceptResponse {
  membership_id: string;
  member_code: string;
  user_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  status: MembershipStatus;
  existing_account_reused: boolean;
  message: string;
}

export type NeedRequestStatusFilter =
  | 'all'
  | 'pending_review'
  | 'inquiry_requested'
  | 'accepted'
  | 'invalid';

export interface OfficerNeedRequestListItem {
  id: string;
  title: string;
  short_description: string;
  description: string;
  category: NeedCategory;
  additional_categories: NeedCategory[];
  urgency: NeedUrgency;
  locality?: string | null;
  pin_code?: string | null;
  ward_or_gp?: string | null;
  landmark?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
  country_code: string;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
  required_resources: NeedResourceRequirement[];
  source_type: NeedSourceType;
  source_label: string;
  reporter_reference: string;
  distribution_mode: NeedDistributionMode;
  target_organization_id?: string | null;
  target_organization_name?: string | null;
  verification_status: NeedVerificationStatus;
  occupancy_status: NeedOccupancyStatus;
  occupancy_label: string;
  claimed_by_my_organization: boolean;
  is_occupied_by_other_ngo: boolean;
  claimed_by_organization_name?: string | null;
  claimed_at?: string | null;
  accepted_field_submission_id?: string | null;
  inquiry_message?: string | null;
  inquiry_requested_at?: string | null;
  inquiry_requested_by_organization_name?: string | null;
  inquiry_response?: string | null;
  inquiry_responded_at?: string | null;
  invalid_category?: string | null;
  rejection_reason?: string | null;
  evidence_count: number;
  has_gps: boolean;
  geo_latitude?: number | null;
  geo_longitude?: number | null;
  geo_accuracy_meters?: number | null;
  geo_captured_at?: string | null;
  observed_at?: string | null;
  ai_assisted: boolean;
  review_flags: NeedReviewFlagItem[];
  can_accept: boolean;
  can_inquire: boolean;
  can_mark_invalid: boolean;
  created_at: string;
  updated_at: string;
}

export interface OfficerNeedRequestDetail extends OfficerNeedRequestListItem {
  evidence_attachments: NeedEvidenceAttachmentSummary[];
  ai_provenance?: Record<string, unknown> | null;
  audit_history: NeedAuditLogEntry[];
}

export interface OfficerNeedRequestListResponse {
  items: OfficerNeedRequestListItem[];
  total: number;
  skip: number;
  limit: number;
  pending_review_count: number;
  inquiry_requested_count: number;
  accepted_count: number;
  invalid_count: number;
}

export interface NeedRequestAcceptInput {
  branch_id?: string | null;
  notes?: string | null;
}

export interface NeedRequestInquiryInput {
  message: string;
}

export interface NeedRequestInvalidInput {
  invalid_category: ReporterInvalidCategory;
  reason: string;
}

export interface NeedRequestAcceptResponse {
  request: OfficerNeedRequestDetail;
  field_submission_id: string;
  field_submission: FieldSubmissionDetail;
}

export interface AIGatewayProviderStatusDTO {
  provider_id: string;
  enabled: boolean;
  configured: boolean;
  is_mock: boolean;
  operational_available: boolean;
  cooldown_state: 'closed' | 'open' | 'half_open';
  cooldown_remaining_seconds: number;
  last_cooldown_reason?: string | null;
  requests_today: number;
  daily_limit: number;
  quota_exhausted: boolean;
}

export interface AIGatewayTaskAvailabilityDTO {
  task_id: string;
  purpose: string;
  enabled: boolean;
  available: boolean;
  unavailable_reason?: string | null;
  required_input_modalities: string[];
  required_output_modalities: string[];
  primary_model: string;
  allowed_providers: string[];
  requires_context_verification: boolean;
  requires_human_review: boolean;
  data_classification: string;
  requests_today: number;
  daily_limit: number;
  quota_exhausted: boolean;
  in_cooldown: boolean;
}

export interface AIGatewayStatusDTO {
  ai_enabled: boolean;
  user_ai_assist_enabled: boolean;
  effective_ai_available: boolean;
  external_ai_available: boolean;
  zero_billing_enforced: boolean;
  allow_paid_models: boolean;
  allow_billing_upgrade: boolean;
  allow_automatic_credit_purchase: boolean;
  environment: string;
  multi_instance_accounting_scope: string;
  configured_provider_categories: string[];
  providers: AIGatewayProviderStatusDTO[];
  tasks: AIGatewayTaskAvailabilityDTO[];
}

export type InventoryAssistanceState =
  | 'recommended_for_human_review'
  | 'partial_recommendation'
  | 'insufficient_context'
  | 'no_suitable_catalog_items'
  | 'incompatibility_warning'
  | 'privacy_blocked'
  | 'ai_unavailable'
  | 'stale_context'
  | 'human_reviewed';

export interface InventoryCatalogItem {
  code: string;
  label: string;
  category: NeedCategory;
  default_unit: string;
  allowed_units: string[];
  description: string;
  requires_cold_chain: boolean;
  requires_clinical_oversight: boolean;
  incompatible_with: string[];
  compatibility_notes: string;
}

export interface InventoryCatalogKitComponent {
  item_code: string;
  label: string;
  quantity_per_kit: number;
  unit: string;
}

export interface InventoryCatalogKit {
  code: string;
  label: string;
  category: NeedCategory;
  default_unit: string;
  description: string;
  components: InventoryCatalogKitComponent[];
  compatibility_notes: string;
}

export interface InventoryCatalogResponse {
  catalog_version: string;
  catalog_fingerprint: string;
  items: InventoryCatalogItem[];
  kits: InventoryCatalogKit[];
}

export interface InventoryRecommendRequest {
  need_id?: string | null;
  submission_id?: string | null;
  branch_id?: string | null;
  category?: NeedCategory | null;
  urgency?: NeedUrgency | null;
  operational_summary?: string | null;
  affected_people_count?: number | null;
  affected_families_count?: number | null;
}

export interface InventoryRecommendedEntry {
  catalog_code: string;
  kind: 'item' | 'kit' | string;
  label: string;
  recommended_quantity?: number | null;
  unit: string;
  reason: string;
  confidence_level: 'high' | 'medium' | 'low' | string;
  kit_components: Array<Record<string, unknown>>;
  requires_cold_chain: boolean;
  requires_clinical_oversight: boolean;
  requires_human_confirmation: boolean;
  catalog_verified: boolean;
  stock_verified: boolean;
}

export interface InventoryIncompatibleEntry {
  catalog_code: string;
  label: string;
  reason: string;
}

export interface InventoryCommitmentSnapshotItem {
  name: string;
  required_quantity: number;
  committed_quantity: number;
  unmet_quantity: number;
  unit: string;
  snapshot_note: string;
}

export interface InventoryAssistanceResponse {
  assistance_state: InventoryAssistanceState | string;
  state_label: string;
  ai_availability_state: string;
  external_ai_used: boolean;
  catalog_verified: boolean;
  stock_verified: boolean;
  stock_verification_note: string;
  human_review_required: boolean;
  catalog_version: string;
  catalog_fingerprint: string;
  source_context_fingerprint: string;
  recommendations: InventoryRecommendedEntry[];
  incompatible_items: InventoryIncompatibleEntry[];
  commitment_snapshot: InventoryCommitmentSnapshotItem[];
  missing_context: string[];
  warnings: string[];
  rationale: string;
  stale: boolean;
  stale_reason?: string | null;
  provenance: Record<string, unknown>;
}

export type MultilingualTranslationState =
  | 'translated_for_human_review'
  | 'unsupported_language'
  | 'ambiguous_input'
  | 'insufficient_context'
  | 'privacy_blocked'
  | 'ai_unavailable'
  | 'stale_translation'
  | 'human_reviewed';

export interface TranslationLanguageInfo {
  code: string;
  label: string;
  native_label: string;
}

export interface TranslationCapabilitiesResponse {
  schema_version: string;
  translation_task_id: string;
  translation_feature_enabled: boolean;
  supported_languages: TranslationLanguageInfo[];
  max_source_chars: number;
  audio_task_id: string;
  audio_speech_enabled: boolean;
  audio_speech_status: string;
  audio_speech_blocker: string;
}

export interface MultilingualTranslateRequest {
  need_id?: string | null;
  submission_id?: string | null;
  branch_id?: string | null;
  source_text?: string | null;
  source_language?: string;
  target_language: string;
  content_kind?:
    | 'operational_description'
    | 'field_report_excerpt'
    | 'need_draft_description'
    | 'additional_notes';
}

export interface MultilingualTranslateResponse {
  translation_state: MultilingualTranslationState | string;
  state_label: string;
  ai_availability_state: string;
  external_ai_used: boolean;
  human_review_required: boolean;
  auto_applied: boolean;
  original_text: string;
  minimized_source_text: string;
  translated_text?: string | null;
  requested_source_language: string;
  detected_source_language: string;
  target_language: string;
  confidence_level: 'high' | 'medium' | 'low' | string;
  preserved_tokens: string[];
  redacted_fields: string[];
  warnings: string[];
  missing_context: string[];
  source_context_fingerprint: string;
  stale: boolean;
  stale_reason?: string | null;
  provenance: Record<string, unknown>;
}

// ============================================================================
// MT-07 Increment 3: Stages F & G — Assistance Delivery, Verification & Impact
// ============================================================================

export type DeliveryStatus =
  | 'draft'
  | 'dispatched'
  | 'delivered_awaiting_verification'
  | 'partially_delivered'
  | 'verified'
  | 'failed'
  | 'disputed'
  | 'cancelled';

export type DeliveryReportedOutcome = 'full' | 'partial' | 'failed';

export type DeliveryEvidenceKind =
  | 'confirmation_document'
  | 'photograph'
  | 'receipt_acknowledgement'
  | 'other';

export type DeliveryEvidenceReviewStatus = 'pending' | 'accepted' | 'rejected';

export type DeliveryVerificationDecision =
  | 'approve_full'
  | 'approve_partial'
  | 'reject'
  | 'mark_disputed'
  | 'request_evidence'
  | 'reversed'
  | 'corrected';

export interface DeliveryCreateInput {
  need_id: string;
  collaboration_id: string;
  volunteer_assignment_id?: string | null;
  branch_id?: string | null;
  resource_name: string;
  unit: string;
  expected_quantity: number;
  dispatch_immediately?: boolean;
  dispatched_quantity?: number | null;
  delivery_notes?: string | null;
}

export interface DeliveryDispatchInput {
  dispatched_quantity: number;
  dispatch_notes?: string | null;
  expected_version?: number | null;
}

export interface DeliveryReportInput {
  outcome: DeliveryReportedOutcome;
  reported_delivered_quantity: number;
  report_notes?: string | null;
  expected_version?: number | null;
}

export interface DeliveryEvidenceUploadInput {
  evidence_kind?: DeliveryEvidenceKind;
  file_name: string;
  mime_type: string;
  content_base64: string;
  caption?: string | null;
}

export interface DeliveryEvidenceReviewInput {
  decision: 'accept' | 'reject';
  reason?: string | null;
}

export interface DeliveryVerifyInput {
  decision:
    | 'approve_full'
    | 'approve_partial'
    | 'reject'
    | 'mark_disputed'
    | 'request_evidence';
  verified_quantity?: number | null;
  notes?: string | null;
  reviewed_evidence_ids?: string[];
  expected_version?: number | null;
}

export interface DeliveryCancelInput {
  reason: string;
  expected_version?: number | null;
}

export interface DeliveryReversalInput {
  reason: string;
  resulting_status?:
    | 'disputed'
    | 'failed'
    | 'delivered_awaiting_verification'
    | 'verified'
    | 'partially_delivered';
  corrected_verified_quantity?: number | null;
  expected_version?: number | null;
}

export interface DeliveryEvidenceSummaryDTO {
  id: string;
  delivery_id: string;
  uploaded_by_user_id: string;
  uploaded_by_name?: string | null;
  evidence_kind: DeliveryEvidenceKind;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  checksum_sha256: string;
  caption?: string | null;
  review_status: DeliveryEvidenceReviewStatus;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  rejection_reason?: string | null;
  created_at: string;
}

export interface DeliveryVerificationDTO {
  id: string;
  delivery_id: string;
  verifier_user_id: string;
  verifier_name?: string | null;
  verifier_role: string;
  decision: DeliveryVerificationDecision;
  previous_status: DeliveryStatus;
  resulting_status: DeliveryStatus;
  verified_quantity: number;
  notes?: string | null;
  reviewed_evidence_ids: string[];
  created_at: string;
}

export interface DeliveryAuditLogDTO {
  id: string;
  delivery_id: string;
  need_id: string;
  collaboration_id: string;
  organization_id: string;
  branch_id?: string | null;
  actor_user_id: string;
  actor_name?: string | null;
  actor_role: string;
  action: string;
  from_state?: string | null;
  to_state?: string | null;
  reason?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface NeedImpactRecordDTO {
  id: string;
  need_id: string;
  need_title?: string | null;
  collaboration_id: string;
  delivery_id: string;
  delivery_code?: string | null;
  verification_id: string;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  category: string;
  resource_name: string;
  unit: string;
  verified_quantity: number;
  is_partial: boolean;
  delivered_at: string;
  verified_at: string;
  verified_by_user_id: string;
  verified_by_name?: string | null;
  is_reversed: boolean;
  reversed_at?: string | null;
  reversed_by_user_id?: string | null;
  reversal_reason?: string | null;
  supersedes_record_id?: string | null;
  created_at: string;
}

export interface AssistanceDeliveryDTO {
  id: string;
  delivery_code: string;
  need_id: string;
  need_title?: string | null;
  collaboration_id: string;
  volunteer_assignment_id?: string | null;
  volunteer_assignment_title?: string | null;
  assigned_volunteer_name?: string | null;
  organization_id: string;
  organization_name?: string | null;
  branch_id?: string | null;
  branch_name?: string | null;
  category: string;
  resource_name: string;
  unit: string;
  expected_quantity: number;
  dispatched_quantity: number;
  reported_delivered_quantity?: number | null;
  verified_delivered_quantity: number;
  reported_outcome?: DeliveryReportedOutcome | null;
  status: DeliveryStatus;
  additional_evidence_requested: boolean;
  evidence_request_note?: string | null;
  delivery_notes?: string | null;
  dispatch_notes?: string | null;
  report_notes?: string | null;
  cancellation_reason?: string | null;
  dispute_reason?: string | null;
  created_by_user_id: string;
  dispatched_by_user_id?: string | null;
  reported_by_user_id?: string | null;
  verified_by_user_id?: string | null;
  cancelled_by_user_id?: string | null;
  dispatch_timestamp?: string | null;
  delivery_report_timestamp?: string | null;
  verification_timestamp?: string | null;
  cancelled_at?: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  evidence_count: number;
  evidence_items: DeliveryEvidenceSummaryDTO[];
  can_dispatch: boolean;
  can_report: boolean;
  can_verify: boolean;
  can_reverse: boolean;
  can_cancel: boolean;
  can_upload_evidence: boolean;
}

export interface AssistanceDeliveryDetailDTO extends AssistanceDeliveryDTO {
  verifications: DeliveryVerificationDTO[];
  audit_logs: DeliveryAuditLogDTO[];
  impact_records: NeedImpactRecordDTO[];
}

export interface DeliveryListResponse {
  items: AssistanceDeliveryDTO[];
  total: number;
  counts_by_status: Record<string, number>;
}

export interface ImpactAggregateByNeed {
  need_id: string;
  need_title: string;
  category: string;
  verified_deliveries_count: number;
  total_verified_quantity: number;
  reported_affected_people_estimate?: number | null;
  reported_affected_families_estimate?: number | null;
}

export interface ImpactAggregateByOrg {
  organization_id: string;
  organization_name: string;
  verified_deliveries_count: number;
  total_verified_quantity: number;
}

export interface ImpactAggregateByBranch {
  branch_id?: string | null;
  branch_name: string;
  organization_id: string;
  verified_deliveries_count: number;
  total_verified_quantity: number;
}

export interface ImpactAggregateByContribution {
  collaboration_id: string;
  need_id: string;
  organization_id: string;
  organization_name: string;
  committed_quantities: Record<string, number>;
  verified_quantities: Record<string, number>;
  verified_deliveries_count: number;
}

export interface ImpactAggregateByCategory {
  category: string;
  resource_name: string;
  unit: string;
  verified_deliveries_count: number;
  total_verified_quantity: number;
}

export interface ImpactAggregateByPeriod {
  period: string;
  verified_deliveries_count: number;
  total_verified_quantity: number;
}

export interface NeedImpactSummaryResponse {
  total_verified_deliveries_count: number;
  partial_verified_deliveries_count: number;
  total_verified_quantity: number;
  excluded_counts: Record<string, number>;
  need_affected_counts_note: string;
  by_need: ImpactAggregateByNeed[];
  by_organization: ImpactAggregateByOrg[];
  by_branch: ImpactAggregateByBranch[];
  by_contribution: ImpactAggregateByContribution[];
  by_category: ImpactAggregateByCategory[];
  by_period: ImpactAggregateByPeriod[];
  records: NeedImpactRecordDTO[];
}

export interface ImpactAISummaryRequest {
  need_id?: string | null;
  organization_id?: string | null;
  branch_id?: string | null;
  collaboration_id?: string | null;
  category?: string | null;
  date_from?: string | null;
  date_to?: string | null;
  max_highlights?: number;
}

export interface ImpactAISummaryResponse {
  ai_generated: boolean;
  fallback_used: boolean;
  ai_enabled: boolean;
  provider_id: string;
  model_id?: string | null;
  state: string;
  human_review_required: boolean;
  publishable_without_review: boolean;
  summary: string;
  key_points: string[];
  source_impact_record_ids: string[];
  verified_deliveries_count: number;
  excluded_unverified_count: number;
  privacy_redactions_applied: string[];
  warnings: string[];
}
