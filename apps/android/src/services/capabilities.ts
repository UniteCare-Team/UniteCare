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
  MembershipRequestDTO,
  NgoDashboardResponse,
  OfficerBranchOption,
  OfficerContextResponse,
  SessionMetadata,
} from '@unitecare/api-client';

export type MobileCapability = 'volunteer' | 'independent';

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
  /** Backend does not yet issue a separate NGO Member ID field; expose honest status */
  backendMemberId: string | null;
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
  availableCapabilities: MobileCapability[];
  defaultCapability: MobileCapability | null;
  canSwitchCapabilities: boolean;
  canSubmitVolunteerFieldReport: boolean;
  canSubmitIndependentNeed: boolean;
  canViewNeedsPool: boolean;
  canAccessOfficerSubmissionsList: boolean;
  membership: ResolvedMembershipInfo;
  session: SessionMetadata;
  dashboard: NgoDashboardResponse | null;
}

export interface CapabilityResolutionInput {
  session: SessionMetadata;
  officerContext: OfficerContextResponse;
  dashboard: NgoDashboardResponse | null;
  membershipRequests: MembershipRequestDTO[];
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
    loginHintRestricted = false,
    loginHintRoles = [],
  } = input;

  const roleSet = new Set<string>([
    ...(officerContext.roles ?? []),
    ...(dashboard?.user?.roles ?? []),
    ...loginHintRoles,
  ]);
  const roles = Array.from(roleSet).sort();

  const rawAccountStatus = dashboard?.user?.account_status ?? (loginHintRestricted ? 'restricted' : 'active');
  const isRestricted =
    loginHintRestricted ||
    rawAccountStatus === 'restricted' ||
    (dashboard === null &&
      officerContext.organization_id !== null &&
      !officerContext.can_submit_field_report &&
      roles.some((r) => NGO_FIELD_ROLES.has(r)));

  const hasActiveVerifiedNgo =
    Boolean(officerContext.organization_id) &&
    roles.some((r) => NGO_FIELD_ROLES.has(r));

  const hasIndependentRole = roles.some((r) => INDEPENDENT_ROLES.has(r));

  const availableCapabilities: MobileCapability[] = [];
  if (hasActiveVerifiedNgo) {
    availableCapabilities.push('volunteer');
  }
  if (hasIndependentRole) {
    availableCapabilities.push('independent');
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
  } else if (latestPendingRequest) {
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
    (dashboard?.user?.full_name && dashboard.user.full_name !== 'NGO Account'
      ? dashboard.user.full_name
      : null) ??
    (officerContext.user_full_name && officerContext.user_full_name !== 'NGO Staff'
      ? officerContext.user_full_name
      : null) ??
    officerContext.user_full_name ??
    'UniteCare Member';

  return {
    userId: session.user_id || officerContext.user_id,
    fullName,
    email: officerContext.user_email ?? dashboard?.user?.email ?? null,
    phone: officerContext.user_phone ?? dashboard?.user?.phone ?? null,
    accountStatus: isRestricted ? 'restricted' : rawAccountStatus,
    isRestricted,
    standing,
    roles,
    availableCapabilities,
    defaultCapability,
    canSwitchCapabilities: availableCapabilities.length > 1,
    canSubmitVolunteerFieldReport,
    canSubmitIndependentNeed,
    canViewNeedsPool,
    canAccessOfficerSubmissionsList,
    membership: {
      organizationId: officerContext.organization_id ?? dashboard?.organization?.id ?? null,
      organizationName:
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
      homeBranch,
      accessibleBranches,
      primaryActorRole: officerContext.primary_actor_role,
      membershipRequests: sortedRequests,
      latestPendingRequest,
      latestApprovedRequest,
      latestRejectedRequest,
      backendMemberId: null,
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

export function formatRoleLabel(roleCode: string): string {
  const map: Record<string, string> = {
    volunteer: 'NGO Volunteer',
    field_coordinator: 'Field Coordinator',
    needs_officer: 'Needs Officer',
    independent_social_worker: 'Independent Social Worker',
    field_reporter: 'Field Reporter',
    branch_admin: 'Branch Admin',
    ngo_hq_admin: 'NGO HQ Admin',
    ngo_owner: 'NGO Owner',
    department_operations_manager: 'Operations Manager',
    finance_manager: 'Finance Manager',
    donor: 'Donor',
    platform_admin: 'Platform Admin',
  };
  return map[roleCode] ?? roleCode.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}
