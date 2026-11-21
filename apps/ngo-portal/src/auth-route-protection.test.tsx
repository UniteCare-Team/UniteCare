import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React, { Suspense } from 'react';
import { render, screen, fireEvent, waitFor, act, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  Organization,
  SessionMetadata,
  OnboardingApplicationSummary,
} from '@unitecare/api-client';

import { AuthContext, AuthProvider, useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  isPublicRoute,
  isAuthRoute,
  isApplicantRoute,
  isWorkspaceRoute,
  validateRedirectUrl,
  determinePostLoginRedirect,
} from '@/lib/route-policy';

import PublicWelcomePage from '@/app/(public)/page';
import WorkspaceLayout from '@/app/(workspace)/layout';
import ApplicantLayout from '@/app/(applicant)/layout';
import LoginPage from '@/app/(auth)/login/page';
import OverviewPage from '@/app/(workspace)/overview/page';
import { Sidebar } from '@/components/Sidebar';

// Router Mock stub
function createMockRouter() {
  const calls: { push: string[]; replace: string[] } = { push: [], replace: [] };
  const router = {
    push: (url: string) => {
      calls.push.push(url);
    },
    replace: (url: string) => {
      calls.replace.push(url);
    },
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
    _calls: calls,
  };
  return router;
}

// Fixture helpers
function createTestSession(overrides: Partial<SessionMetadata> = {}): SessionMetadata {
  return {
    session_id: 'sess-1234-uuid',
    user_id: 'user-5678-uuid',
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 86400000).toISOString(),
    ...overrides,
  };
}

function createTestOrg(overrides: Partial<Organization> = {}): Organization {
  return {
    id: 'org-test-uuid',
    name: 'Disaster Relief Alliance',
    display_name: 'DRA India',
    slug: 'disaster-relief-alliance',
    category: 'disaster_relief',
    status: 'active',
    verification_status: 'verified',
    verified_at: new Date().toISOString(),
    registration_number: 'REG-999888',
    tax_identifier: 'TAX-111222',
    registration_date: '2020-01-01',
    description: 'Humanitarian logistics and emergency relief.',
    mission_statement: 'Serving vulnerable populations in crises.',
    contact_email: 'hq@dra.org',
    contact_phone: '+91 98765 00000',
    website_url: 'https://dra.org',
    address_line1: '10 Relief Road',
    address_line2: null,
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    operating_areas: 'West Bengal, Odisha',
    jurisdiction: 'IN',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    capabilities: {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    },
    ...overrides,
  };
}

function createTestApplication(
  overrides: Partial<OnboardingApplicationSummary> = {}
): OnboardingApplicationSummary {
  return {
    id: 'app-9999-uuid',
    applicant_user_id: 'user-5678-uuid',
    status: 'submitted',
    verification_status: 'pending',
    current_revision_number: 1,
    legal_name: 'Hope Community Welfare',
    display_name: 'Hope NGO',
    ngo_category: 'society',
    registration_number: 'WB-SOC-1234',
    official_email: 'hope@example-ngo.org',
    official_phone: '+91 98765 43210',
    city: 'Kolkata',
    district: 'Kolkata',
    state: 'West Bengal',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    submitted_at: new Date().toISOString(),
    ...overrides,
  };
}

// Reusable Test Harness Wrapper
function TestWrapper({
  children,
  pathname = '/',
  searchParams = new URLSearchParams(),
  router,
  authValues,
}: {
  children: React.ReactNode;
  pathname?: string;
  searchParams?: URLSearchParams;
  router?: ReturnType<typeof createMockRouter>;
  authValues?: Partial<React.ComponentProps<typeof AuthContext.Provider>['value']>;
}) {
  const activeRouter = router || createMockRouter();
  const defaultAuth = {
    session: null,
    organization: null,
    applications: [],
    applicationStatus: null,
    isLoading: false,
    error: null,
    isAuthenticated: false,
    isApprovedNgoUser: false,
    isApplicant: false,
    isSuspendedOrDeactivated: false,
    refreshOrganization: async () => {},
    refreshSession: async () => ({
      session: null,
      organization: null,
      applications: [],
      applicationStatus: null,
    }),
    logout: async () => {},
    ...authValues,
  };

  return (
    <AppRouterContext.Provider value={activeRouter}>
      <PathnameContext.Provider value={pathname}>
        <SearchParamsContext.Provider value={searchParams}>
          <AuthContext.Provider value={defaultAuth as any}>
            {children}
          </AuthContext.Provider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('Phase 2: Authentication, Authorization & Route Protection Suite', () => {
  let origGetSession: typeof apiClient.auth.getSession;
  let origGetMe: typeof apiClient.organizations.getMe;
  let origListMyApps: typeof apiClient.listMyApplications;
  let origLogin: typeof apiClient.auth.login;
  let origLogout: typeof apiClient.auth.logout;

  beforeEach(() => {
    origGetSession = apiClient.auth.getSession;
    origGetMe = apiClient.organizations.getMe;
    origListMyApps = apiClient.listMyApplications;
    origLogin = apiClient.auth.login;
    origLogout = apiClient.auth.logout;
  });

  afterEach(() => {
    cleanup();
    apiClient.auth.getSession = origGetSession;
    apiClient.organizations.getMe = origGetMe;
    apiClient.listMyApplications = origListMyApps;
    apiClient.auth.login = origLogin;
    apiClient.auth.logout = origLogout;
  });

  // =========================================================================
  // 1. Public Welcome Page Remains Accessible
  // =========================================================================
  test('1. Public welcome page at / remains accessible to unauthenticated visitors', () => {
    render(
      <TestWrapper pathname="/">
        <PublicWelcomePage />
      </TestWrapper>
    );

    const headings = screen.getAllByRole('heading');
    const mainHeading = headings.find((h) =>
      h.textContent?.includes('Coordinating Disaster Relief')
    );
    assert.ok(mainHeading, 'Public welcome page heading must be visible');

    // CTAs must exist
    const registerCTA = screen.getAllByRole('link', { name: /Apply as a New NGO|Start NGO Application/i });
    const loginCTA = screen.getAllByRole('link', { name: /Sign In to NGO Workspace|Existing NGO Sign In/i });
    assert.ok(registerCTA.length > 0, 'Public page must offer Apply CTA');
    assert.ok(loginCTA.length > 0, 'Public page must offer Sign In CTA');
  });

  // =========================================================================
  // 2. Unauthenticated Direct Access to /overview is Blocked
  // =========================================================================
  test('2. Unauthenticated direct access to /overview is blocked without leaking dashboard content', async () => {
    const router = createMockRouter();

    render(
      <TestWrapper
        pathname="/overview"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: false,
          session: null,
          organization: null,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="protected-overview">Secret NGO Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    // Protected content must not be in DOM
    assert.equal(screen.queryByTestId('protected-overview'), null);

    // Redirect to login with return destination must be triggered
    await waitFor(() => {
      assert.ok(
        router._calls.replace.some((url) => url.includes('/login?redirect=%2Foverview')),
        'Unauthenticated visitor must be redirected to /login with return destination'
      );
    });
  });

  // =========================================================================
  // 3. Unauthenticated Direct Access to /branches is Blocked
  // =========================================================================
  test('3. Unauthenticated direct access to /branches is blocked and redirected to /login', async () => {
    const router = createMockRouter();

    render(
      <TestWrapper
        pathname="/branches"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: false,
          session: null,
          organization: null,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="protected-branches">Branches Management Content</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('protected-branches'), null);
    await waitFor(() => {
      assert.ok(
        router._calls.replace.some((url) => url.includes('/login?redirect=%2Fbranches')),
        'Unauthenticated visitor must be redirected from /branches to /login'
      );
    });
  });

  // =========================================================================
  // 4. Valid Approved NGO Administrator Can Access Authorized Workspace
  // =========================================================================
  test('4. Valid approved NGO administrator can access authorized workspace', () => {
    const activeSession = createTestSession();
    const activeOrg = createTestOrg({ status: 'active' });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: true,
          session: activeSession,
          organization: activeOrg,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="protected-workspace-content">Operational Workspace Content</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    // Workspace sidebar, header, and child content must render
    assert.ok(screen.getByTestId('protected-workspace-content'));
    assert.ok(screen.getByText('DRA India'));
    assert.ok(screen.getByRole('link', { name: /Overview/i }));
    assert.ok(screen.getByRole('link', { name: /Branches/i }));
  });

  // =========================================================================
  // 5. Pending Applicant is Redirected to Application Tracking
  // =========================================================================
  test('5. Pending applicant is blocked from workspace and redirected to application tracking', async () => {
    const router = createMockRouter();
    const applicantSession = createTestSession();
    const pendingApp = createTestApplication({ status: 'submitted' });

    render(
      <TestWrapper
        pathname="/overview"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isApplicant: true,
          session: applicantSession,
          organization: null,
          applications: [pendingApp],
          applicationStatus: 'submitted',
        }}
      >
        <WorkspaceLayout>
          <div data-testid="workspace-secret">Operational Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('workspace-secret'), null);
    await waitFor(() => {
      assert.ok(
        router._calls.replace.includes('/applications'),
        'Pending applicant must be redirected to /applications'
      );
    });
  });

  // =========================================================================
  // 6. Returned Applicant Sees Appropriate Experience
  // =========================================================================
  test('6. Applicant with returned application resolves to correction status', () => {
    const correctionApp = createTestApplication({
      id: 'app-corr-123',
      status: 'correction_requested',
    });

    const targetUrl = determinePostLoginRedirect({
      organization: null,
      applications: [correctionApp],
    });

    assert.equal(
      targetUrl,
      '/applications/app-corr-123',
      'Returned applicant must resolve to specific application detail for correction'
    );
  });

  // =========================================================================
  // 7. Rejected Applicant Does Not Gain Workspace Access
  // =========================================================================
  test('7. Rejected applicant does not gain workspace access and is redirected', async () => {
    const router = createMockRouter();
    const applicantSession = createTestSession();
    const rejectedApp = createTestApplication({ status: 'rejected' });

    render(
      <TestWrapper
        pathname="/overview"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isApplicant: true,
          session: applicantSession,
          organization: null,
          applications: [rejectedApp],
          applicationStatus: 'rejected',
        }}
      >
        <WorkspaceLayout>
          <div data-testid="secret-workspace">Secret Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('secret-workspace'), null);
    await waitFor(() => {
      assert.ok(router._calls.replace.includes('/applications'));
    });
  });

  // =========================================================================
  // 8. Suspended or Deactivated Accounts Cannot Access Workspace
  // =========================================================================
  test('8. Suspended or deactivated organization renders access restricted screen with sign out', () => {
    let logoutCalled = false;
    const session = createTestSession();
    const suspendedOrg = createTestOrg({ status: 'suspended' });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isSuspendedOrDeactivated: true,
          session,
          organization: suspendedOrg,
          logout: async () => {
            logoutCalled = true;
          },
        }}
      >
        <WorkspaceLayout>
          <div data-testid="secret-data">Confidential Operations</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    // Must block workspace children
    assert.equal(screen.queryByTestId('secret-data'), null);

    // Must display explanation
    assert.ok(screen.getByText(/Workspace Access Restricted/i));
    assert.ok(screen.getByText(/Organization account status is/i));

    // Sign out button must work
    const signOutBtn = screen.getByRole('button', { name: /Sign Out of Restricted Account/i });
    fireEvent.click(signOutBtn);
    assert.equal(logoutCalled, true);
  });

  // =========================================================================
  // 9. Insufficient Permissions Prevent Restricted Actions in Sidebar
  // =========================================================================
  test('9. Insufficient permissions prevent restricted actions in Sidebar', () => {
    const orgWithoutBranches = createTestOrg({
      capabilities: {
        can_view_branches: false, // Disallowed
        can_create_branches: false,
        can_update_profile: true,
        can_view_full_summary: true,
      },
    });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          organization: orgWithoutBranches,
        }}
      >
        <Sidebar />
      </TestWrapper>
    );

    // Overview and Profile exist
    assert.ok(screen.getByRole('link', { name: /Overview/i }));
    assert.ok(screen.getByRole('link', { name: /Organization Profile/i }));

    // Branches link must be hidden because can_view_branches is false
    assert.equal(screen.queryByRole('link', { name: /Branches/i }), null);
  });

  // =========================================================================
  // 10. Organization/Branch Boundaries Are Respected
  // =========================================================================
  test('10. Organization/branch tenant boundaries fail closed on unauthorized data', async () => {
    // If backend rejects cross-tenant access with 403 Forbidden
    apiClient.organizations.getMe = async () => {
      const err = new Error('Administrative role required');
      (err as any).status = 403;
      throw err;
    };
    apiClient.auth.getSession = async () => createTestSession();
    apiClient.listMyApplications = async () => [];

    let capturedContext: any = null;
    function Consumer() {
      const ctx = useAuth();
      if (!ctx.isLoading) {
        capturedContext = ctx;
      }
      return <div>Loaded</div>;
    }

    render(
      <TestWrapper>
        <AuthProvider>
          <Consumer />
        </AuthProvider>
      </TestWrapper>
    );

    await waitFor(() => {
      assert.ok(capturedContext, 'Context should resolve');
      assert.equal(capturedContext.isApprovedNgoUser, false, 'Cannot be treated as approved NGO user without valid org grant');
      assert.equal(capturedContext.organization, null, 'No organization should be populated on 403 rejection');
    });
  });

  // =========================================================================
  // 11. Login and Logout Work Correctly
  // =========================================================================
  test('11. Login form validates input, invokes backend API, and routes correctly', async () => {
    const router = createMockRouter();
    let loginPayload: any = null;

    apiClient.auth.login = async (payload) => {
      loginPayload = payload;
      return { status: 'authenticated', mfa_required: false };
    };

    const mockSession = createTestSession();
    const mockOrg = createTestOrg({ status: 'active' });

    render(
      <TestWrapper
        pathname="/login"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: false,
          refreshSession: async () => ({
            session: mockSession,
            organization: mockOrg,
            applications: [],
            applicationStatus: null,
          }),
        }}
      >
        <LoginPage />
      </TestWrapper>
    );

    const emailInput = screen.getByLabelText(/Email Address/i);
    const passwordInput = screen.getByLabelText(/^Password/i);
    const submitBtn = screen.getByRole('button', { name: /Sign In/i });

    fireEvent.change(emailInput, { target: { value: 'admin@unitecare.org' } });
    fireEvent.change(passwordInput, { target: { value: 'SecretPassword123!' } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      assert.deepEqual(loginPayload, {
        email: 'admin@unitecare.org',
        password: 'SecretPassword123!',
      });
      assert.ok(router._calls.replace.includes('/overview'));
    });
  });

  // =========================================================================
  // 11b. Verified Applicant Login Refreshes Session & Routes to /applications
  // =========================================================================
  test('11b. Verified applicant login normalizes email, refreshes session, and routes to /applications (not /overview) while NGO approval is pending', async () => {
    const router = createMockRouter();
    let loginPayload: any = null;
    let refreshCalledCount = 0;

    apiClient.auth.login = async (payload) => {
      loginPayload = payload;
      return { status: 'authenticated', mfa_required: false };
    };

    const applicantSession = createTestSession();

    render(
      <TestWrapper
        pathname="/login"
        searchParams={new URLSearchParams('redirect=%2Foverview')}
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: false,
          refreshSession: async () => {
            refreshCalledCount += 1;
            return {
              session: applicantSession,
              organization: null,
              applications: [],
              applicationStatus: null,
            };
          },
        }}
      >
        <LoginPage />
      </TestWrapper>
    );

    const emailInput = screen.getByLabelText(/Email Address/i);
    const passwordInput = screen.getByLabelText(/^Password/i);
    const submitBtn = screen.getByRole('button', { name: /Sign In/i });

    fireEvent.change(emailInput, { target: { value: '  Rohit.Applicant@Example.ORG ' } });
    fireEvent.change(passwordInput, { target: { value: ' Pass12 ' } });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      assert.deepEqual(loginPayload, {
        email: 'rohit.applicant@example.org',
        password: ' Pass12 ',
      });
      assert.equal(refreshCalledCount, 1, 'Successful login must refresh authenticated session');
      assert.ok(
        router._calls.replace.includes('/applications'),
        'Verified applicant without NGO approval must route to /applications'
      );
      assert.equal(
        router._calls.replace.includes('/overview'),
        false,
        'Unapproved applicant must never be routed to /overview'
      );
    });
  });

  // =========================================================================
  // 11c. Login Displays Clear Session Error If Post-Login Session Cookie Missing
  // =========================================================================
  test('11c. Login shows non-credential session error when post-login session refresh returns null', async () => {
    const router = createMockRouter();

    apiClient.auth.login = async () => ({ status: 'authenticated', mfa_required: false });

    render(
      <TestWrapper
        pathname="/login"
        router={router}
        authValues={{
          isLoading: false,
          isAuthenticated: false,
          refreshSession: async () => ({
            session: null,
            organization: null,
            applications: [],
            applicationStatus: null,
          }),
        }}
      >
        <LoginPage />
      </TestWrapper>
    );

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'applicant@example.org' },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: 'Pass1234' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      const alert = screen.getByRole('alert');
      assert.match(alert.textContent || '', /session could not be established/i);
      assert.equal(
        /Invalid email/i.test(alert.textContent || ''),
        false,
        'Missing session cookie must not be misreported as invalid credentials'
      );
      assert.equal(router._calls.replace.length, 0);
    });
  });

  // =========================================================================
  // 12. Refreshing a Protected Route Preserves Correct Access Behaviour
  // =========================================================================
  test('12. Session refresh fetches backend session and maintains authorization', async () => {
    const mockSession = createTestSession();
    const mockOrg = createTestOrg({ status: 'active' });

    apiClient.auth.getSession = async () => mockSession;
    apiClient.organizations.getMe = async () => mockOrg;

    let authState: any = null;
    function Consumer() {
      const ctx = useAuth();
      if (!ctx.isLoading) {
        authState = ctx;
      }
      return <div>Ready</div>;
    }

    render(
      <TestWrapper>
        <AuthProvider>
          <Consumer />
        </AuthProvider>
      </TestWrapper>
    );

    await waitFor(() => {
      assert.ok(authState);
      assert.equal(authState.isAuthenticated, true);
      assert.equal(authState.isApprovedNgoUser, true);
      assert.equal(authState.organization?.name, 'Disaster Relief Alliance');
    });
  });

  // =========================================================================
  // 13. Expired or Invalid Sessions Are Handled Safely (Fail Closed)
  // =========================================================================
  test('13. Expired or revoked session fails closed and clears authenticated state', async () => {
    apiClient.auth.getSession = async () => {
      const err = new Error('Session expired');
      (err as any).status = 401;
      throw err;
    };

    let authState: any = null;
    function Consumer() {
      const ctx = useAuth();
      if (!ctx.isLoading) {
        authState = ctx;
      }
      return <div>Resolved</div>;
    }

    render(
      <TestWrapper>
        <AuthProvider>
          <Consumer />
        </AuthProvider>
      </TestWrapper>
    );

    await waitFor(() => {
      assert.ok(authState);
      assert.equal(authState.isAuthenticated, false);
      assert.equal(authState.session, null);
      assert.equal(authState.organization, null);
      assert.equal(authState.isApprovedNgoUser, false);
    });
  });

  // =========================================================================
  // 14. No Redirect Loops Occur & Return Destination Sanitization
  // =========================================================================
  test('14. Return destination validator prevents open redirects and redirect loops', () => {
    // Open redirect attempts
    assert.equal(validateRedirectUrl('https://malicious-site.com/steal', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('http://malicious-site.com', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('//malicious-site.com', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('/\\malicious-site.com', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('javascript:alert(1)', '/overview'), '/overview');

    // Redirect loop prevention (auth pages cannot be return destinations)
    assert.equal(validateRedirectUrl('/login', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('/forgot-password', '/overview'), '/overview');
    assert.equal(validateRedirectUrl('/verify-email', '/overview'), '/overview');

    // Valid relative destinations
    assert.equal(validateRedirectUrl('/branches', '/overview'), '/branches');
    assert.equal(validateRedirectUrl('/branches/branch-123', '/overview'), '/branches/branch-123');
    assert.equal(validateRedirectUrl('/applications', '/overview'), '/applications');
    assert.equal(validateRedirectUrl('/profile', '/overview'), '/profile');
  });

  // =========================================================================
  // 15. Approved-but-Pending-Activation NGOs See Activation Experience
  // =========================================================================
  test('15. Approved-but-pending-activation NGO sees activation instructions instead of dashboard', () => {
    const session = createTestSession();
    const pendingActivationOrg = createTestOrg({
      status: 'pending_activation',
    });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isPendingActivation: true,
          session,
          organization: pendingActivationOrg,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="operational-dashboard">Live Operational Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    // Operational features must be completely blocked
    assert.equal(screen.queryByTestId('operational-dashboard'), null);
    assert.equal(screen.queryByRole('link', { name: /Branches/i }), null);

    // Dedicated Activation instructions screen must be displayed
    assert.ok(screen.getByText('Organization Pending Activation'));
    assert.ok(screen.getByText(/Platform Admin Approved/i));
    assert.ok(screen.getByText(/Statutory Onboarding Progress:/i));
    assert.ok(screen.getByRole('link', { name: /View Application & Tracking/i }));
  });

  // =========================================================================
  // 16. Inactive, Closed, or Standby Organizations Are Denied Workspace Access
  // =========================================================================
  test('16. Inactive, closed, or standby organizations are denied operational workspace access', () => {
    const session = createTestSession();
    const closedOrg = createTestOrg({ status: 'closed' });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isSuspendedOrDeactivated: true,
          session,
          organization: closedOrg,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="operational-dashboard">Live Operational Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('operational-dashboard'), null);
    assert.ok(screen.getByText('Workspace Access Restricted'));
    assert.ok(screen.getByText(/Organization account status is/i));
  });

  // =========================================================================
  // 17. Unknown or Unexpected Organization Status Fails Closed
  // =========================================================================
  test('17. Unknown or unexpected organization status fails closed and blocks workspace', () => {
    const session = createTestSession();
    const corruptedOrg = createTestOrg({ status: 'unrecognized_status_xyz' as any });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false,
          isPendingActivation: false,
          isSuspendedOrDeactivated: false,
          session,
          organization: corruptedOrg,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="operational-dashboard">Live Operational Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('operational-dashboard'), null);
    assert.ok(screen.getByText(/Unapproved Account Standing/i));
    assert.ok(screen.getByText(/Access to operational features has failed closed for security/i));
  });

  // =========================================================================
  // 18. Restricted User Account Standing Is Blocked From Operational Features
  // =========================================================================
  test('18. Restricted user account standing is blocked from operational features', () => {
    const restrictedSession = createTestSession({ account_status: 'restricted' } as any);
    const org = createTestOrg({ status: 'active' });

    render(
      <TestWrapper
        pathname="/overview"
        authValues={{
          isLoading: false,
          isAuthenticated: true,
          isApprovedNgoUser: false, // Restricted accounts are not approved for full operations
          isSuspendedOrDeactivated: true,
          session: restrictedSession,
          organization: org,
        }}
      >
        <WorkspaceLayout>
          <div data-testid="operational-dashboard">Live Operational Dashboard</div>
        </WorkspaceLayout>
      </TestWrapper>
    );

    assert.equal(screen.queryByTestId('operational-dashboard'), null);
    assert.ok(screen.getByText(/Workspace Access Restricted/i));
  });
});
