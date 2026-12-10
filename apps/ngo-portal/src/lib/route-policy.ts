/**
 * Centralized Route Access Policy & Classification for UniteCare NGO Portal
 * Defines route groups, access tiers, URL sanitization, and post-login routing rules.
 */

import type { Organization, OnboardingApplicationSummary } from '@unitecare/api-client';

export const PUBLIC_ROUTES = [
  '/',
  '/download',
  '/volunteer/apply',
  '/volunteer/status',
  '/volunteer/invite',
] as const;

export const AUTH_ROUTES = [
  '/login',
  '/forgot-password',
  '/reset-password',
  '/verify-email',
  '/invitation/accept',
] as const;

export const APPLICANT_ROUTES = [
  '/register',
  '/applications',
] as const;

export const WORKSPACE_ROUTES = [
  '/overview',
  '/members',
  '/officer',
  '/needs',
  '/needs/pool',
  '/needs/reporter-submissions',
  '/needs/active',
  '/assignments',
  '/deliveries',
  '/achievements',
  '/membership-requests',
  '/administrators',
  '/branches',
  '/profile',
  '/invitations',
  '/ownership',
  '/governance/policy',
] as const;

/**
 * Checks if a given pathname is the public landing or informational page.
 */
export function isPublicRoute(pathname: string): boolean {
  if (!pathname) return false;
  const clean = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  if (clean === '/volunteer' || clean.startsWith('/volunteer/')) return true;
  return PUBLIC_ROUTES.includes(clean as (typeof PUBLIC_ROUTES)[number]);
}

/**
 * Checks if a given pathname belongs to authentication workflows.
 */
export function isAuthRoute(pathname: string): boolean {
  if (!pathname) return false;
  const clean = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  return AUTH_ROUTES.some((route) => clean === route || clean.startsWith(`${route}/`));
}

/**
 * Checks if a given pathname belongs to applicant onboarding/status tracking.
 */
export function isApplicantRoute(pathname: string): boolean {
  if (!pathname) return false;
  const clean = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  if (clean === '/register' || clean.startsWith('/register/')) return true;
  if (clean === '/applications' || clean.startsWith('/applications/')) return true;
  return false;
}

/**
 * Checks if a given pathname belongs to the protected operational NGO workspace.
 */
export function isWorkspaceRoute(pathname: string): boolean {
  if (!pathname) return false;
  const clean = pathname.split('?')[0].replace(/\/+$/, '') || '/';
  return WORKSPACE_ROUTES.some((route) => clean === route || clean.startsWith(`${route}/`));
}

/**
 * Sanitizes and validates a redirect URL to prevent Open Redirect vulnerabilities.
 * Enforces strict relative URL format (/path) without protocol, scheme, or external domain.
 * Blocks redirecting to authentication pages to prevent redirect loops.
 */
export function validateRedirectUrl(
  url: string | null | undefined,
  fallback = '/overview'
): string {
  if (!url || typeof url !== 'string') {
    return fallback;
  }

  const trimmed = url.trim();

  // Must begin with a single slash (relative URL)
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.startsWith('/\\')) {
    return fallback;
  }

  // Reject explicit protocol handlers or JavaScript execution vectors
  if (
    trimmed.toLowerCase().includes('javascript:') ||
    trimmed.toLowerCase().includes('data:') ||
    trimmed.toLowerCase().includes('vbscript:') ||
    /^\/[a-z0-9+.-]+:/i.test(trimmed)
  ) {
    return fallback;
  }

  // Extract path without query parameters for route checks
  const pathname = trimmed.split('?')[0].replace(/\/+$/, '') || '/';

  // Prevent redirect loops back to auth pages
  if (isAuthRoute(pathname)) {
    return fallback;
  }

  return trimmed;
}

export type NgoLoginCategory =
  | 'ngo_admin'
  | 'needs_officer'
  | 'operations_finance'
  | 'field_coordinator'
  | 'volunteer_field_worker';

const ADMIN_WORKSPACE_ROLES = new Set([
  'ngo_owner',
  'ngo_hq_admin',
  'branch_admin',
  'platform_admin',
]);

const ORG_HQ_ADMIN_ROLES = new Set(['ngo_owner', 'ngo_hq_admin', 'platform_admin']);

const BRANCH_VIEW_ROLES = new Set([
  'ngo_owner',
  'ngo_hq_admin',
  'branch_admin',
  'department_operations_manager',
  'finance_manager',
  'platform_admin',
]);

const ASSIGNMENT_COORDINATOR_ROLES = new Set([
  'ngo_owner',
  'ngo_hq_admin',
  'branch_admin',
  'department_operations_manager',
  'needs_officer',
  'field_coordinator',
  'platform_admin',
]);

const OPERATIONAL_STAFF_ROLES = new Set([
  'ngo_owner',
  'ngo_hq_admin',
  'branch_admin',
  'department_operations_manager',
  'finance_manager',
  'needs_officer',
  'field_coordinator',
  'platform_admin',
]);

/**
 * Determine whether a pathname within the NGO workspace is permitted for the
 * backend-resolved roles of the authenticated user.
 *
 * NOTE: This is a defense-in-depth UI route guard; authoritative authorization
 * is always enforced on the backend API.
 */
export function isRouteAuthorizedForRoles(pathname: string, roles: string[]): boolean {
  if (!roles || roles.length === 0) {
    return true;
  }

  const normalizedRoles = roles.map((r) => r.trim().toLowerCase());
  const clean = pathname.split('?')[0].replace(/\/+$/, '') || '/';

  // Volunteers without any staff/admin/officer role have no operational workspace route
  const hasOperationalOrAdminRole = normalizedRoles.some((r) => OPERATIONAL_STAFF_ROLES.has(r));
  if (!hasOperationalOrAdminRole) {
    return false;
  }

  if (normalizedRoles.includes('platform_admin')) {
    return true;
  }

  const hasOrgHqAdmin = normalizedRoles.some((r) => ORG_HQ_ADMIN_ROLES.has(r));
  const hasAnyAdmin = normalizedRoles.some((r) => ADMIN_WORKSPACE_ROLES.has(r));
  const hasBranchView = normalizedRoles.some((r) => BRANCH_VIEW_ROLES.has(r));
  const hasNeedsOfficer = normalizedRoles.includes('needs_officer');

  // HQ governance & ownership routes
  if (
    clean === '/governance/policy' ||
    clean.startsWith('/governance/') ||
    clean === '/invitations' ||
    clean.startsWith('/invitations/') ||
    clean === '/ownership' ||
    clean.startsWith('/ownership/')
  ) {
    return hasOrgHqAdmin;
  }

  // Administrator management, membership review & org profile routes
  if (
    clean === '/membership-requests' ||
    clean.startsWith('/membership-requests/') ||
    clean === '/administrators' ||
    clean.startsWith('/administrators/') ||
    clean === '/profile' ||
    clean.startsWith('/profile/')
  ) {
    return hasAnyAdmin;
  }

  // Branch directory & operations
  if (clean === '/branches' || clean.startsWith('/branches/')) {
    return hasBranchView;
  }

  // Volunteer assignment coordination
  if (clean === '/assignments' || clean.startsWith('/assignments/')) {
    return normalizedRoles.some((r) => ASSIGNMENT_COORDINATOR_ROLES.has(r));
  }

  // Assistance delivery, verification & verified impact workspace
  if (clean === '/deliveries' || clean.startsWith('/deliveries/')) {
    return normalizedRoles.some((r) => OPERATIONAL_STAFF_ROLES.has(r));
  }

  // Needs Officer Workspace routes
  if (clean === '/officer' || clean.startsWith('/officer/')) {
    if (clean === '/officer/approvals' || clean.startsWith('/officer/approvals/')) {
      return hasNeedsOfficer || hasOrgHqAdmin;
    }
    return hasNeedsOfficer;
  }

  return true;
}

/**
 * Resolve the canonical workspace home route for an active NGO member based
 * strictly on backend-resolved roles. `preferredCategory` acts ONLY as a
 * tie-breaker when the user genuinely holds multiple permitted roles.
 */
export function resolveAuthorizedWorkspaceHome(
  roles: string[] = [],
  preferredCategory?: NgoLoginCategory | string | null
): string {
  const normalizedRoles = roles.map((r) => r.trim().toLowerCase());
  if (normalizedRoles.length === 0) {
    return '/overview';
  }

  const hasOperationalOrAdminRole = normalizedRoles.some((r) => OPERATIONAL_STAFF_ROLES.has(r));
  if (!hasOperationalOrAdminRole) {
    return '/applications';
  }

  const hasNeedsOfficer = normalizedRoles.includes('needs_officer');
  const hasNonOfficerWorkspaceRole = normalizedRoles.some(
    (r) => OPERATIONAL_STAFF_ROLES.has(r) && r !== 'needs_officer'
  );

  if (hasNeedsOfficer && !hasNonOfficerWorkspaceRole) {
    return '/officer/overview';
  }

  if (hasNeedsOfficer && preferredCategory === 'needs_officer') {
    return '/officer/overview';
  }

  return '/overview';
}

/**
 * Post-login authoritative destination resolution based on backend user organization,
 * backend-resolved roles, and application status.
 *
 * `preferredCategory` (selected on the login UI) is NEVER treated as authorization
 * and can never grant access to a workspace the user's backend roles do not permit.
 */
export function determinePostLoginRedirect(params: {
  organization: Organization | null;
  applications?: OnboardingApplicationSummary[];
  requestedRedirect?: string | null;
  roles?: string[] | null;
  preferredCategory?: NgoLoginCategory | string | null;
}): string {
  const {
    organization,
    applications = [],
    requestedRedirect,
    roles = [],
    preferredCategory = null,
  } = params;

  const resolvedRoles = Array.isArray(roles) ? roles : [];
  const hasRoleInfo = resolvedRoles.length > 0;
  const isVolunteerOrNonWorkspaceOnly =
    hasRoleInfo &&
    !resolvedRoles.some((r) => OPERATIONAL_STAFF_ROLES.has(r.trim().toLowerCase()));

  // Volunteer-only or non-operational members always land on the application/membership hub
  if (isVolunteerOrNonWorkspaceOnly) {
    if (requestedRedirect) {
      const sanitized = validateRedirectUrl(requestedRedirect, '/applications');
      if (isApplicantRoute(sanitized)) {
        return sanitized;
      }
    }
    return '/applications';
  }

  // 1. Approved & Active NGO User -> Role-authorized NGO Workspace
  if (organization && organization.status === 'active') {
    const defaultHome = resolveAuthorizedWorkspaceHome(resolvedRoles, preferredCategory);

    if (requestedRedirect) {
      const sanitized = validateRedirectUrl(requestedRedirect, defaultHome);
      if (sanitized === '/') {
        return defaultHome;
      }
      if (isWorkspaceRoute(sanitized)) {
        // Dedicated Needs Officer requesting generic /overview lands directly on /officer/overview
        if (sanitized === '/overview' && defaultHome === '/officer/overview') {
          return '/officer/overview';
        }
        if (!hasRoleInfo || isRouteAuthorizedForRoles(sanitized, resolvedRoles)) {
          return sanitized;
        }
        return defaultHome;
      }
    }

    return defaultHome;
  }

  // 2. Organization exists but is suspended, inactive, or pending activation
  if (organization) {
    if (
      organization.status === 'suspended' ||
      organization.status === 'inactive' ||
      organization.status === 'closed'
    ) {
      return '/overview'; // Workspace guard will render the suspended/deactivated explanatory screen
    }
    if (organization.status === 'pending_activation' || organization.status === 'pending') {
      return '/applications';
    }
  }

  // 3. Applicant (no organization grant)
  // Check latest application status if available
  if (applications && applications.length > 0) {
    const latest = applications[0];
    if (latest.status === 'correction_requested') {
      return `/applications/${latest.id}`;
    }
  }

  if (requestedRedirect) {
    const sanitized = validateRedirectUrl(requestedRedirect, '/applications');
    if (isApplicantRoute(sanitized)) {
      return sanitized;
    }
  }

  return '/applications';
}
