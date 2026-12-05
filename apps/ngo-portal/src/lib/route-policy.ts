/**
 * Centralized Route Access Policy & Classification for UniteCare NGO Portal
 * Defines route groups, access tiers, URL sanitization, and post-login routing rules.
 */

import type { Organization, OnboardingApplicationSummary } from '@unitecare/api-client';

export const PUBLIC_ROUTES = ['/'] as const;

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
  '/officer',
  '/needs',
  '/needs/pool',
  '/needs/active',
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

/**
 * Post-login authoritative destination resolution based on backend user organization and application status.
 */
export function determinePostLoginRedirect(params: {
  organization: Organization | null;
  applications?: OnboardingApplicationSummary[];
  requestedRedirect?: string | null;
}): string {
  const { organization, applications = [], requestedRedirect } = params;

  // 1. Approved & Active NGO User -> NGO Workspace
  if (organization && organization.status === 'active') {
    if (requestedRedirect) {
      const sanitized = validateRedirectUrl(requestedRedirect, '/overview');
      // Ensure redirect is appropriate for workspace
      if (isWorkspaceRoute(sanitized) || sanitized === '/') {
        return sanitized === '/' ? '/overview' : sanitized;
      }
    }
    return '/overview';
  }

  // 2. Organization exists but is suspended, inactive, or pending activation
  if (organization) {
    if (organization.status === 'suspended' || organization.status === 'inactive' || organization.status === 'closed') {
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
