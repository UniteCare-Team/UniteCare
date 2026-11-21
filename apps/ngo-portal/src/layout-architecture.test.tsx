import test, { describe, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';

import PublicWelcomePage from '@/app/(public)/page';
import PublicLayout from '@/app/(public)/layout';
import AuthLayout from '@/app/(auth)/layout';
import ApplicantLayout from '@/app/(applicant)/layout';
import WorkspaceLayout from '@/app/(workspace)/layout';
import OverviewPage from '@/app/(workspace)/overview/page';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

function Wrapper({
  children,
  pathname = '/',
}: {
  children: React.ReactNode;
  pathname?: string;
}) {
  const isWorkspace = pathname.startsWith('/overview') || pathname.startsWith('/branches') || pathname.startsWith('/administrators');
  const isApplicant = pathname.startsWith('/applications');
  const mockSession = (isWorkspace || isApplicant)
    ? {
        session_id: 'test-session-id',
        user_id: 'test-user-id',
        client_type: 'web',
        original_auth_method: 'password',
        assurance_level: 'aal1',
        mfa_verified: false,
        created_at: new Date().toISOString(),
        expires_at: new Date(Date.now() + 86400000).toISOString(),
      }
    : null;
  const mockOrg = isWorkspace
    ? {
        id: 'test-org-id',
        name: 'Relief International',
        display_name: 'Relief International',
        slug: 'relief-international',
        category: 'disaster_relief',
        status: 'active',
        verification_status: 'verified',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        capabilities: {
          can_view_branches: true,
          can_create_branches: true,
          can_update_profile: true,
          can_view_full_summary: true,
        },
      }
    : null;

  return (
    <AppRouterContext.Provider value={mockRouter}>
      <PathnameContext.Provider value={pathname}>
        <SearchParamsContext.Provider value={new URLSearchParams()}>
          <LanguageProvider>
            <AuthContext.Provider
              value={{
                session: mockSession as any,
                organization: mockOrg as any,
                isLoading: false,
                error: null,
                isAuthenticated: Boolean(mockSession),
                isApprovedNgoUser: Boolean(mockSession && mockOrg),
                isApplicant: Boolean(mockSession && !mockOrg),
                isSuspendedOrDeactivated: false,
                refreshOrganization: async () => {},
                refreshSession: async () => ({
                  session: mockSession as any,
                  organization: mockOrg as any,
                  applications: [],
                  applicationStatus: null,
                }),
                logout: async () => {},
              }}
            >
              {children}
            </AuthContext.Provider>
          </LanguageProvider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('NGO Portal Layout Architecture & Public Welcome Verification', () => {
  afterEach(() => {
    cleanup();
  });
  test('1. Public Welcome Page renders mission statement and primary/secondary CTAs', () => {
    render(
      <Wrapper pathname="/">
        <PublicWelcomePage />
      </Wrapper>
    );

    // Verify main headline and mission statement
    const headings = screen.getAllByRole('heading');
    const mainHeading = headings.find((h) =>
      h.textContent?.includes('Coordinating Disaster Relief')
    );
    assert.ok(mainHeading, 'Expected main headline on public welcome page');

    // Verify Primary CTA: Apply as a New NGO -> /register
    const applyLinks = screen.getAllByRole('link', { name: /Apply as a New NGO|Start NGO Application/i });
    assert.ok(applyLinks.length > 0, 'Expected at least one Apply CTA link');
    const hasRegisterTarget = applyLinks.some((l) => l.getAttribute('href') === '/register');
    assert.equal(hasRegisterTarget, true, 'Apply CTA should link to /register');

    // Verify Secondary CTA: Sign In -> /login
    const signInLinks = screen.getAllByRole('link', { name: /Sign In to NGO Workspace|Existing NGO Sign In/i });
    assert.ok(signInLinks.length > 0, 'Expected at least one Sign In CTA link');
    const hasLoginTarget = signInLinks.some((l) => l.getAttribute('href') === '/login');
    assert.equal(hasLoginTarget, true, 'Sign In CTA should link to /login');

    // Verify sections present
    assert.ok(screen.getByText(/How UniteCare Works for Non-Profits/i));
    assert.ok(screen.getByText(/Built for Complex Humanitarian Coordination/i));
    assert.ok(screen.getByText(/Empowering Volunteers, Rescuing Communities/i));
    assert.ok(screen.getByText(/Transparency, Accountability & Trust/i));
    assert.ok(screen.getByText(/Frequently Asked Questions/i));
  });

  test('2. Public Layout provides public branding and does not render operational sidebar', () => {
    const { container } = render(
      <Wrapper pathname="/">
        <PublicLayout>
          <div>Public Child Content</div>
        </PublicLayout>
      </Wrapper>
    );

    assert.ok(screen.getByText('Public Child Content'));
    assert.ok(screen.getByText('Humanitarian Disaster Grid'));

    // Verify operational sidebar is NOT present
    const aside = container.querySelector('aside');
    assert.equal(aside, null, 'Public layout must not render operational sidebar');

    // Verify navigation links
    const registerLink = container.querySelector('a[href="/register"]');
    assert.ok(registerLink, 'Expected public link to /register');
    const loginLink = container.querySelector('a[href="/login"]');
    assert.ok(loginLink, 'Expected public link to /login');
  });

  test('3. Auth Layout provides clean authentication container without operational sidebar', () => {
    const { container } = render(
      <Wrapper pathname="/login">
        <AuthLayout>
          <div>Auth Form Content</div>
        </AuthLayout>
      </Wrapper>
    );

    assert.ok(screen.getByText('Auth Form Content'));
    assert.ok(screen.getByText('NGO Portal Authentication'));

    // Operational sidebar must not exist
    const aside = container.querySelector('aside');
    assert.equal(aside, null, 'Auth layout must not render operational sidebar');
  });

  test('4. Applicant Layout provides applicant header and does not render operational sidebar', () => {
    const { container } = render(
      <Wrapper pathname="/applications">
        <ApplicantLayout>
          <div>Applicant Wizard Content</div>
        </ApplicantLayout>
      </Wrapper>
    );

    assert.ok(screen.getByText('Applicant Wizard Content'));
    assert.ok(screen.getByText('NGO Onboarding & Verification'));

    // Operational sidebar must not exist
    const aside = container.querySelector('aside');
    assert.equal(aside, null, 'Applicant layout must not render operational sidebar');

    // Quick links for applicants must be present
    assert.ok(screen.getByText('My Applications'));
    assert.ok(screen.getByText('New Registration'));
  });

  test('5. Workspace Layout renders operational Sidebar and Header for internal workspace', () => {
    const { container } = render(
      <Wrapper pathname="/overview">
        <WorkspaceLayout>
          <div>Workspace Dashboard Content</div>
        </WorkspaceLayout>
      </Wrapper>
    );

    assert.ok(screen.getByText('Workspace Dashboard Content'));

    // Operational sidebar MUST exist in WorkspaceLayout
    const aside = container.querySelector('aside');
    assert.ok(aside, 'Workspace layout must render operational sidebar');

    // Verify Sidebar navigation links
    const overviewLink = container.querySelector('a[href="/overview"]');
    assert.ok(overviewLink, 'Workspace sidebar must link to /overview');
    const branchesLink = container.querySelector('a[href="/branches"]');
    assert.ok(branchesLink, 'Workspace sidebar must link to /branches');
    const adminsLink = container.querySelector('a[href="/administrators"]');
    assert.ok(adminsLink, 'Workspace sidebar must link to /administrators');
    const invitationsLink = container.querySelector('a[href="/invitations"]');
    assert.ok(invitationsLink, 'Workspace sidebar must link to /invitations');
  });

  test('6. Overview Page renders operational dashboard with clean fallback', () => {
    render(
      <Wrapper pathname="/overview">
        <OverviewPage />
      </Wrapper>
    );

    assert.ok(screen.getByText('Organization Overview & Governance'));
    assert.ok(screen.getByText('Active Administrators'));
    assert.ok(screen.getByText('Pending Invitations'));
    assert.ok(screen.getByText('Branch Directory'));
    assert.ok(screen.getAllByText(/Organization Profile/i).length > 0);
    assert.ok(screen.getByText('UniteCare Architecture & Security Highlights'));
  });
});
