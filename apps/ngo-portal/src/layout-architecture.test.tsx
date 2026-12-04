import test, { describe, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';

import PublicWelcomePage from '@/app/(public)/page';
import PublicLayout from '@/app/(public)/layout';
import AuthLayout from '@/app/(auth)/layout';
import ApplicantLayout from '@/app/(applicant)/layout';
import RegisterWizardPage from '@/app/(applicant)/register/page';
import LoginPage from '@/app/(auth)/login/page';
import WorkspaceLayout from '@/app/(workspace)/layout';
import OverviewPage from '@/app/(workspace)/overview/page';
import { ApplicantAccountModal } from '@/components/onboarding/ApplicantAccountModal';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  ForbiddenError,
  NETWORK_FAILURE_MESSAGE,
  NetworkError,
  SERVICE_UNAVAILABLE_MESSAGE,
  ServiceUnavailableError,
  UnauthorizedError,
  UpstreamChallengeError,
  ValidationError,
} from '@unitecare/api-client';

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
    assert.ok(screen.getByText('NGO Onboarding'));

    // Operational sidebar must not exist
    const aside = container.querySelector('aside');
    assert.equal(aside, null, 'Applicant layout must not render operational sidebar');

    // Quick links for applicants must be present
    assert.ok(screen.getByText('My Applications'));
    assert.ok(screen.getByText('New Registration'));
  });

  test('4b. Signup page (/register) renders exactly one primary header with visible "NGO Onboarding" label', () => {
    const origListMyApps = apiClient.listMyApplications;
    apiClient.listMyApplications = async () => [];
    try {
      const { container } = render(
        <Wrapper pathname="/register">
          <ApplicantLayout>
            <RegisterWizardPage />
          </ApplicantLayout>
        </Wrapper>
      );

      // Must render exactly ONE <header> (no duplicate secondary header bar)
      const headers = container.querySelectorAll('header');
      assert.equal(headers.length, 1, `Expected exactly 1 header on /register, found ${headers.length}`);

      // Must render exactly ONE <main> landmark
      const mains = container.querySelectorAll('main');
      assert.equal(mains.length, 1, `Expected exactly 1 main landmark on /register, found ${mains.length}`);

      // Primary header must visibly include "NGO Onboarding"
      const headerLabel = screen.getByTestId('primary-header-onboarding-label');
      assert.equal(headerLabel.textContent?.trim(), 'NGO Onboarding');
      assert.ok(headers[0].contains(headerLabel), '"NGO Onboarding" label must be inside the primary header');

      // Wizard title and progress sections remain intact
      assert.ok(screen.getByText(/Join or Register an NGO/i));
      assert.ok(screen.getByText(/NGO Onboarding & Self-Registration/i));
      assert.ok(screen.getByTestId('mode-join-existing-ngo'));
      assert.ok(screen.getByTestId('mode-register-new-ngo'));
      assert.ok(screen.getByRole('button', { name: /Save Draft/i }));

      // Switching to Option A ("Apply to Join an Existing NGO") displays the searchable NGO dropdown
      fireEvent.click(screen.getByTestId('mode-join-existing-ngo'));
      assert.ok(screen.getByText(/Which NGO are you applying under\?/i));
      assert.ok(screen.getByTestId('eligible-ngo-select'));
    } finally {
      apiClient.listMyApplications = origListMyApps;
    }
  });

  test('4c. Login page handles Cloudflare upstream challenge, network error, 401, and genuine 403 without misclassification', async () => {
    const origLogin = apiClient.auth.login;
    try {
      // Case 1: Upstream Cloudflare challenge (HTTP 403 HTML) must NOT be misclassified as suspended account or bad password
      apiClient.auth.login = async () => {
        throw new UpstreamChallengeError(403, SERVICE_UNAVAILABLE_MESSAGE, { kind: 'upstream_challenge' });
      };
      const { container } = render(
        <Wrapper pathname="/login">
          <LoginPage />
        </Wrapper>
      );
      const emailInput = container.querySelector('#login-email') as HTMLInputElement;
      const passwordInput = container.querySelector('#login-password') as HTMLInputElement;
      fireEvent.change(emailInput, { target: { value: 'ngo@example.org' } });
      fireEvent.change(passwordInput, { target: { value: 'ValidPassword123!' } });
      fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

      await waitFor(() => {
        const alert = screen.getByRole('alert');
        assert.equal(alert.textContent?.trim(), SERVICE_UNAVAILABLE_MESSAGE);
        assert(!alert.textContent?.includes('suspended'));
        assert(!alert.textContent?.includes('<html'));
      });

      // Case 2: Network failure
      apiClient.auth.login = async () => {
        throw new NetworkError(NETWORK_FAILURE_MESSAGE);
      };
      fireEvent.change(passwordInput, { target: { value: 'ValidPassword123!' } });
      fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

      await waitFor(() => {
        const alert = screen.getByRole('alert');
        assert.equal(alert.textContent?.trim(), NETWORK_FAILURE_MESSAGE);
      });

      // Case 3: Genuine 401 invalid credentials
      apiClient.auth.login = async () => {
        throw new UnauthorizedError('Invalid email or password.');
      };
      fireEvent.change(passwordInput, { target: { value: 'WrongPassword123!' } });
      fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

      await waitFor(() => {
        const alert = screen.getByRole('alert');
        assert.match(alert.textContent || '', /Invalid email address or password/i);
      });

      // Case 4: Genuine JSON 403 suspended account
      apiClient.auth.login = async () => {
        throw new ForbiddenError('Account suspended');
      };
      fireEvent.change(passwordInput, { target: { value: 'ValidPassword123!' } });
      fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

      await waitFor(() => {
        const alert = screen.getByRole('alert');
        assert.match(alert.textContent || '', /suspended or restricted/i);
      });
    } finally {
      apiClient.auth.login = origLogin;
    }
  });

  test('4d. Applicant signup modal shows safe service error on upstream challenge and clean validation error on 422', async () => {
    const origRegister = apiClient.registerApplicant;
    try {
      apiClient.registerApplicant = async () => {
        throw new UpstreamChallengeError(403, SERVICE_UNAVAILABLE_MESSAGE);
      };

      const { container } = render(
        <Wrapper pathname="/register">
          <ApplicantAccountModal isOpen={true} onClose={() => {}} onAuthenticated={() => {}} />
        </Wrapper>
      );

      const inputs = container.querySelectorAll('input');
      const fullNameInput = screen.getByLabelText(/Full Name/i) as HTMLInputElement;
      assert.equal(
        fullNameInput.placeholder,
        'e.g. Rohit Sharma',
        'Applicant registration full-name placeholder must be "e.g. Rohit Sharma"'
      );
      assert.equal(container.innerHTML.includes('Subhrangsu'), false);
      fireEvent.change(inputs[0], { target: { value: 'Priya Sen' } });
      fireEvent.change(inputs[1], { target: { value: 'priya@example-ngo.org' } });
      fireEvent.change(inputs[2], { target: { value: '+91 98300 12345' } });
      fireEvent.change(inputs[3], { target: { value: 'SecurePassword2026!' } });
      fireEvent.change(inputs[4], { target: { value: 'SecurePassword2026!' } });
      fireEvent.click(screen.getByRole('button', { name: /Create Applicant Account/i }));

      await waitFor(() => {
        assert.ok(screen.getByText(SERVICE_UNAVAILABLE_MESSAGE));
      });

      apiClient.registerApplicant = async () => {
        throw new ValidationError('Password: String should have at least 8 characters');
      };
      fireEvent.click(screen.getByRole('button', { name: /Create Applicant Account/i }));

      await waitFor(() => {
        assert.ok(screen.getByText('Password: String should have at least 8 characters'));
      });
    } finally {
      apiClient.registerApplicant = origRegister;
    }
  });

  test('4e. Applicant signup modal enforces 7/8/9 password boundary, preserves spaces, shows direct creation message without admin verification, and continues directly to Sign In', async () => {
    const origRegister = apiClient.registerApplicant;
    const submittedPasswords: string[] = [];
    try {
      apiClient.registerApplicant = async (payload) => {
        submittedPasswords.push(payload.password);
        return {
          success: true,
          email: payload.email,
          message:
            'Your account has been created successfully. You can now sign in and complete your NGO application.',
          email_verified: false,
          debug_raw_token: null,
        };
      };

      const { container } = render(
        <Wrapper pathname="/register">
          <ApplicantAccountModal isOpen={true} onClose={() => {}} onAuthenticated={() => {}} />
        </Wrapper>
      );

      const inputs = container.querySelectorAll('input');
      const fullNameInput = screen.getByLabelText(/Full Name/i) as HTMLInputElement;
      assert.equal(
        fullNameInput.placeholder,
        'e.g. Rohit Sharma',
        'Applicant registration full-name placeholder must be "e.g. Rohit Sharma"'
      );
      assert.equal(container.innerHTML.includes('Subhrangsu'), false);
      fireEvent.change(inputs[0], { target: { value: 'Priya Sen' } });
      fireEvent.change(inputs[1], { target: { value: 'priya@example-ngo.org' } });
      fireEvent.change(inputs[2], { target: { value: '+91 98300 12345' } });

      // 7-char password rejected client-side without calling backend
      fireEvent.change(inputs[3], { target: { value: '1234567' } });
      fireEvent.change(inputs[4], { target: { value: '1234567' } });
      fireEvent.submit(container.querySelector('form')!);
      await waitFor(() => {
        assert.ok(screen.getByText('Password must be at least 8 characters long.'));
      });
      assert.equal(submittedPasswords.length, 0);

      // 8-char password with leading space accepted and NOT trimmed
      fireEvent.change(inputs[3], { target: { value: ' Abc123!' } });
      fireEvent.change(inputs[4], { target: { value: ' Abc123!' } });
      fireEvent.submit(container.querySelector('form')!);
      await waitFor(() => {
        assert.ok(
          screen.getByText(
            /Your account has been created successfully\. You can now sign in and complete your NGO application\./i
          )
        );
        assert.equal(
          /Platform Administrator must verify/i.test(container.textContent || ''),
          false,
          'Registration success UI must never require Platform Admin applicant verification'
        );
        assert.ok(screen.getByRole('button', { name: /Continue to Sign In/i }));
      });
      assert.equal(submittedPasswords[0], ' Abc123!');

      // Clicking "Continue to Sign In" switches directly to Sign In mode with email preserved
      fireEvent.click(screen.getByRole('button', { name: /Continue to Sign In/i }));
      await waitFor(() => {
        const loginEmailInput = container.querySelector('input[type="email"]') as HTMLInputElement;
        assert.equal(loginEmailInput.value, 'priya@example-ngo.org');
        const submitBtn = container.querySelector('form button[type="submit"]');
        assert.ok(submitBtn && /Sign In/i.test(submitBtn.textContent || ''));
      });
    } finally {
      apiClient.registerApplicant = origRegister;
    }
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

  test('6. Overview Page renders compact operational dashboard without removed overview sections', async () => {
    const origGetDash = apiClient.getOrganizationDashboard;
    apiClient.getOrganizationDashboard = async () => ({
      dashboard_mode: 'verified_operational',
      display_status: 'Approved',
      status_explanation: 'Verified',
      user: {
        user_id: 'test-user-id',
        full_name: 'Director',
        account_status: 'active',
        roles: ['ngo_owner'],
      },
      organization: {
        id: 'test-org-id',
        name: 'Relief International',
        display_name: 'Relief International',
        slug: 'relief-international',
        category: 'disaster_relief',
        official_reference: 'UC-NGO-TESTORG1',
        status: 'active',
        verification_status: 'verified',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      application: null,
      progress: null,
      timeline: [],
      operational_summary: {
        is_operational_active: true,
        active_administrators_count: 1,
        active_owners_count: 1,
        active_members_count: 1,
        pending_invitations_count: 0,
        pending_membership_requests_count: 0,
        approved_membership_requests_count: 0,
        total_branches_count: 1,
        active_branches_count: 1,
        need_pool_count: 0,
        active_needs_count: 0,
        pending_collaboration_requests_count: 0,
        has_headquarters: true,
        headquarters_city: 'Kolkata',
        branches: [],
        permitted_modules: [],
      },
      achievements: [],
      recent_activity: [],
      notifications: [],
    });
    try {
      render(
        <Wrapper pathname="/overview">
          <OverviewPage />
        </Wrapper>
      );

      await waitFor(() => {
        assert.ok(screen.getByTestId('ngo-overview-page'));
      });
      assert.ok(screen.getByText('Relief International'));
      assert.ok(screen.getByTestId('dashboard-org-summary'));
      assert.ok(screen.getByTestId('dashboard-needs-summary'));
      assert.ok(screen.getByTestId('dashboard-quick-actions'));
      assert.ok(screen.getByText('Active Administrators'));
      assert.ok(screen.getByText('Pending Requests'));
      assert.ok(screen.getByText('Active Branches'));
      // Removed overview sections MUST NOT appear on /overview
      assert.equal(screen.queryByTestId('metric-profile-completion'), null);
      assert.equal(screen.queryByTestId('overview-achievements-summary'), null);
      assert.equal(screen.queryByText(/Permitted Operational Modules/i), null);
      assert.equal(
        screen.getByTestId('overview-membership-requests-cta').getAttribute('href'),
        '/membership-requests'
      );
    } finally {
      apiClient.getOrganizationDashboard = origGetDash;
    }
  });
});
