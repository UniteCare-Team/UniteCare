/**
 * Backend-Authoritative Capability & Membership Resolution
 *
 * Security & product invariants:
 * - Never trusts client-side role or branch selection for authorization.
 * - Volunteers require verified, active NGO membership approved by an NGO administrator.
 * - Preserves the one-active-primary-NGO and home-branch membership model.
 * - Independent social workers and field reporters are not permanent NGO members by default.
 * - Never invents a generic Public/General account capability.
 * - Supports switching between approved capabilities on a single canonical account identity.
 */

import type {
  MemberSummaryDTO,
  MembershipRequestDTO,
  NgoDashboardResponse,
  OfficerBranchOption,
  OfficerContextResponse,
  SessionMetadata,
  UserProfileDTO,
  VolunteerInvitationDTO,
} from '@unitecare/api-client';

export type MobileCapability = 'volunteer' | 'independent' | 'donor';

export type AccountStanding =
  | 'active'
  | 'restricted'
  | 'pending_ngo_approval'
  | 'no_mobile_capability';

const NGO_FIELD_ROLES = new Set<string>([
  'volunteer',
  'field_coordinator',
  'needs_officer',
  'branch_admin',
  'department_operations_manager',
  'ngo_hq_admin',
  'ngo_owner',
]);

const INDEPENDENT_ROLES = new Set<string>([
  'independent_social_worker',
  'field_reporter',
]);

const NEEDS_POOL_READ_ROLES = new Set<string>([
  'platform_admin',
  'ngo_owner',
  'ngo_hq_admin',
  'branch_admin',
  'department_operations_manager',
  'finance_manager',
  'needs_officer',
]);

export interface ResolvedMembershipInfo {
  organizationId: string | null;
  organizationName: string | null;
  organizationOfficialReference: string | null;
  organizationStatus: string | null;
  organizationVerificationStatus: string | null;
  organizationCity: string | null;
  organizationState: string | null;
  isOrgWideScope: boolean;
  homeBranch: OfficerBranchOption | null;
  accessibleBranches: OfficerBranchOption[];
  primaryActorRole: string;
  membershipRequests: MembershipRequestDTO[];
  latestPendingRequest: MembershipRequestDTO | null;
  latestApprovedRequest: MembershipRequestDTO | null;
  latestRejectedRequest: MembershipRequestDTO | null;
  /** Authoritative backend-generated NGO Member ID (e.g. UC-MEM-XXXXXXXX) */
  backendMemberId: string | null;
  activeMembershipId: string | null;
  membershipStatus: string | null;
  memberships: MemberSummaryDTO[];
  pendingInvitations: VolunteerInvitationDTO[];
  volunteerSkills: string[];
  volunteerAvailability: string | null;
}

export interface ResolvedEditableProfile {
  contactEmail: string | null;
  profilePhotoUrl: string | null;
  addressLine: string | null;
  locationLocality: string | null;
  locationCity: string | null;
  locationDistrict: string | null;
  locationState: string | null;
  locationPostalCode: string | null;
  skills: string[];
  qualifications: string[];
  languages: string[];
  availability: string | null;
  isAvailable: boolean;
  availabilityLocked: boolean;
  availabilityLockReason: string | null;
  manualUnavailableReason: string | null;
  aiAssistEnabled: boolean;
  activeAssignmentsCount: number;
  experienceSummary: string | null;
  roleSpecificNotes: string | null;
  emergencyContactName: string | null;
  emergencyContactPhone: string | null;
}

export interface ResolvedUserCapabilities {
  userId: string;
  fullName: string;
  email: string | null;
  phone: string | null;
  accountStatus: string;
  isRestricted: boolean;
  standing: AccountStanding;
  roles: string[];
  /** Roles safe to display in the volunteer-facing mobile UI (excludes NGO Owner). */
  mobileDisplayRoles: string[];
  availableCapabilities: MobileCapability[];
  defaultCapability: MobileCapability | null;
  canSwitchCapabilities: boolean;
  canSubmitVolunteerFieldReport: boolean;
  canSubmitIndependentNeed: boolean;
  canViewNeedsPool: boolean;
  canAccessOfficerSubmissionsList: boolean;
  membership: ResolvedMembershipInfo;
  profile: ResolvedEditableProfile;
  session: SessionMetadata;
  dashboard: NgoDashboardResponse | null;
}

export interface CapabilityResolutionInput {
  session: SessionMetadata;
  officerContext: OfficerContextResponse;
  dashboard: NgoDashboardResponse | null;
  membershipRequests: MembershipRequestDTO[];
  userProfile?: UserProfileDTO | null;
  pendingInvitations?: VolunteerInvitationDTO[];
  loginHintRestricted?: boolean;
  loginHintRoles?: string[];
}

function resolveHomeBranch(
  branches: OfficerBranchOption[],
  isOrgWideScope: boolean
): OfficerBranchOption | null {
  if (!branches.length) return null;
  if (!isOrgWideScope) {
    return branches[0] ?? null;
  }
  return branches.find((b) => b.is_headquarters) ?? branches[0] ?? null;
}

export function resolveUserCapabilities(
  input: CapabilityResolutionInput
): ResolvedUserCapabilities {
  const {
    session,
    officerContext,
    dashboard,
    membershipRequests,
    userProfile = null,
    pendingInvitations = [],
    loginHintRestricted = false,
    loginHintRoles = [],
  } = input;

  const roleSet = new Set<string>([
    ...(officerContext.roles ?? []),
    ...(dashboard?.user?.roles ?? []),
    ...(userProfile?.roles ?? []),
    ...loginHintRoles,
  ]);
  const roles = Array.from(roleSet).sort();

  const profileMemberships = userProfile?.memberships ?? [];
  const activeMembership =
    profileMemberships.find((m) => m.status === 'active') ?? null;
  const pendingMembership =
    profileMemberships.find((m) =>
      ['pending_approval', 'membership_requested', 'registration_pending', 'invited'].includes(
        m.status
      )
    ) ?? null;
  const endedMembership =
    profileMemberships.find((m) =>
      ['deactivated', 'removed', 'suspended'].includes(m.status)
    ) ?? null;

  const rawAccountStatus =
    userProfile?.account_status ??
    dashboard?.user?.account_status ??
    (loginHintRestricted ? 'restricted' : 'active');
  const isRestricted =
    loginHintRestricted ||
    rawAccountStatus === 'restricted' ||
    (dashboard === null &&
      officerContext.organization_id !== null &&
      !officerContext.can_submit_field_report &&
      roles.some((r) => NGO_FIELD_ROLES.has(r)));

  const resolvedOrgId =
    activeMembership?.organization_id ??
    officerContext.organization_id ??
    dashboard?.organization?.id ??
    null;

  const hasActiveVerifiedNgo =
    Boolean(activeMembership) ||
    (Boolean(officerContext.organization_id) &&
      roles.some((r) => NGO_FIELD_ROLES.has(r)));

  const hasIndependentRole = roles.some((r) => INDEPENDENT_ROLES.has(r));
  const hasDonorRole = roles.includes('donor');

  const availableCapabilities: MobileCapability[] = [];
  if (hasActiveVerifiedNgo) {
    availableCapabilities.push('volunteer');
  }
  if (hasIndependentRole) {
    availableCapabilities.push('independent');
  }
  if (hasDonorRole) {
    availableCapabilities.push('donor');
  }

  const sortedRequests = [...membershipRequests].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  );
  const latestPendingRequest =
    sortedRequests.find((r) => r.status === 'pending') ?? null;
  const latestApprovedRequest =
    sortedRequests.find((r) => r.status === 'approved') ?? null;
  const latestRejectedRequest =
    sortedRequests.find((r) => r.status === 'rejected') ?? null;

  let standing: AccountStanding;
  if (isRestricted) {
    standing = 'restricted';
  } else if (availableCapabilities.length > 0) {
    standing = 'active';
  } else if (latestPendingRequest || pendingMembership || pendingInvitations.length > 0) {
    standing = 'pending_ngo_approval';
  } else {
    standing = 'no_mobile_capability';
  }

  const accessibleBranches = officerContext.accessible_branches ?? [];
  const homeBranch = resolveHomeBranch(
    accessibleBranches,
    officerContext.is_org_wide_scope
  );

  const canSubmitVolunteerFieldReport =
    hasActiveVerifiedNgo &&
    !isRestricted &&
    Boolean(officerContext.can_submit_field_report);

  const canSubmitIndependentNeed = hasIndependentRole && !isRestricted;

  const canViewNeedsPool =
    roles.includes('platform_admin') ||
    (hasActiveVerifiedNgo && roles.some((r) => NEEDS_POOL_READ_ROLES.has(r)));

  const canAccessOfficerSubmissionsList = Boolean(
    officerContext.can_access_workspace && officerContext.can_review_submissions
  );

  const defaultCapability: MobileCapability | null =
    availableCapabilities.length > 0 ? availableCapabilities[0] : null;

  const fullName =
    (userProfile?.full_name && userProfile.full_name.trim() ? userProfile.full_name : null) ??
    (dashboard?.user?.full_name && dashboard.user.full_name !== 'NGO Account'
      ? dashboard.user.full_name
      : null) ??
    (officerContext.user_full_name && officerContext.user_full_name !== 'NGO Staff'
      ? officerContext.user_full_name
      : null) ??
    officerContext.user_full_name ??
    'UniteCare Member';

  const resolvedBranch: OfficerBranchOption | null =
    homeBranch ??
    (activeMembership?.branch_id
      ? {
          id: activeMembership.branch_id,
          name: activeMembership.branch_name || 'Assigned Branch',
          branch_code: '',
          city: '',
          state_province: '',
          is_headquarters: false,
        }
      : null);

  return {
    userId: session.user_id || officerContext.user_id,
    fullName,
    email:
      userProfile?.contact_email ??
      userProfile?.email ??
      officerContext.user_email ??
      dashboard?.user?.email ??
      null,
    phone: userProfile?.phone ?? officerContext.user_phone ?? dashboard?.user?.phone ?? null,
    accountStatus: isRestricted ? 'restricted' : rawAccountStatus,
    isRestricted,
    standing,
    roles,
    mobileDisplayRoles: getMobileDisplayRoles(roles),
    availableCapabilities,
    defaultCapability,
    canSwitchCapabilities: availableCapabilities.length > 1,
    canSubmitVolunteerFieldReport,
    canSubmitIndependentNeed,
    canViewNeedsPool,
    canAccessOfficerSubmissionsList,
    profile: {
      contactEmail: userProfile?.contact_email ?? userProfile?.email ?? null,
      profilePhotoUrl: userProfile?.profile_photo_url ?? null,
      addressLine: userProfile?.address_line ?? null,
      locationLocality: userProfile?.location_locality ?? null,
      locationCity: userProfile?.location_city ?? null,
      locationDistrict: userProfile?.location_district ?? null,
      locationState: userProfile?.location_state ?? null,
      locationPostalCode: userProfile?.location_postal_code ?? null,
      skills: userProfile?.skills ?? [],
      qualifications: userProfile?.qualifications ?? [],
      languages: userProfile?.languages ?? [],
      availability: userProfile?.availability ?? null,
      isAvailable: userProfile?.is_available ?? true,
      availabilityLocked: userProfile?.availability_locked ?? false,
      availabilityLockReason: userProfile?.availability_lock_reason ?? null,
      manualUnavailableReason: userProfile?.manual_unavailable_reason ?? null,
      aiAssistEnabled: userProfile?.ai_assist_enabled ?? true,
      activeAssignmentsCount: userProfile?.active_assignments_count ?? 0,
      experienceSummary: userProfile?.experience_summary ?? null,
      roleSpecificNotes: userProfile?.role_specific_notes ?? null,
      emergencyContactName: userProfile?.emergency_contact_name ?? null,
      emergencyContactPhone: userProfile?.emergency_contact_phone ?? null,
    },
    membership: {
      organizationId: resolvedOrgId,
      organizationName:
        activeMembership?.organization_name ??
        officerContext.organization_name ??
        dashboard?.organization?.display_name ??
        dashboard?.organization?.name ??
        null,
      organizationOfficialReference: dashboard?.organization?.official_reference ?? null,
      organizationStatus: dashboard?.organization?.status ?? null,
      organizationVerificationStatus: dashboard?.organization?.verification_status ?? null,
      organizationCity:
        officerContext.organization_city ?? dashboard?.organization?.city ?? null,
      organizationState:
        officerContext.organization_state ?? dashboard?.organization?.state_province ?? null,
      isOrgWideScope: officerContext.is_org_wide_scope,
      homeBranch: resolvedBranch,
      accessibleBranches,
      primaryActorRole: activeMembership?.role_code ?? officerContext.primary_actor_role,
      membershipRequests: sortedRequests,
      latestPendingRequest,
      latestApprovedRequest,
      latestRejectedRequest,
      backendMemberId:
        activeMembership?.member_code ??
        pendingMembership?.member_code ??
        userProfile?.member_code ??
        null,
      activeMembershipId: activeMembership?.id ?? null,
      membershipStatus:
        activeMembership?.status ??
        pendingMembership?.status ??
        endedMembership?.status ??
        null,
      memberships: profileMemberships,
      pendingInvitations,
      volunteerSkills: userProfile?.skills ?? [],
      volunteerAvailability: userProfile?.availability ?? null,
    },
    session,
    dashboard,
  };
}

/**
 * Resolve the active capability safely against the backend-authorized list.
 * Client preference can only select among capabilities confirmed by the backend.
 */
export function selectAuthorizedCapability(
  capabilities: ResolvedUserCapabilities,
  preferred: MobileCapability | null | undefined
): MobileCapability | null {
  if (preferred && capabilities.availableCapabilities.includes(preferred)) {
    return preferred;
  }
  return capabilities.defaultCapability;
}

/**
 * Filter backend roles for display in the volunteer-facing mobile application.
 * Removes `ngo_owner` from volunteer-facing mobile presentation without altering
 * backend organizational ownership or NGO Portal governance permissions.
 */
export function getMobileDisplayRoles(roles: string[]): string[] {
  return roles.filter((role) => role !== 'ngo_owner');
}

export function formatRoleLabel(roleCode: string): string {
  const map: Record<string, string> = {
    volunteer: 'NGO Volunteer',
    field_coordinator: 'NGO Field Worker / Coordinator',
    needs_officer: 'Needs Officer',
    independent_social_worker: 'Independent Social Worker',
    field_reporter: 'Independent Field Reporter',
    branch_admin: 'Branch Admin',
    ngo_hq_admin: 'NGO HQ Admin',
    department_operations_manager: 'Operations Manager',
    finance_manager: 'Finance Manager',
    donor: 'Donor',
    platform_admin: 'Platform Admin',
  };
  return map[roleCode] ?? roleCode.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}
