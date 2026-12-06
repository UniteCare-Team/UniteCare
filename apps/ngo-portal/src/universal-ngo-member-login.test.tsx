import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  Branch,
  MembershipRequestDTO,
  NgoDashboardResponse,
  Organization,
  SessionMetadata,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext, type AuthContextType } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  determinePostLoginRedirect,
  isRouteAuthorizedForRoles,
} from '@/lib/route-policy';
import LoginPage from '@/app/(auth)/login/page';
import WorkspaceLayout from '@/app/(workspace)/layout';
import MembershipRequestsPage from '@/app/(workspace)/membership-requests/page';

function createMockRouter() {
  const calls: { push: string[]; replace: string[] } = { push: [], replace: [] };
  return {
    push: (href: string) => calls.push.push(href),
    replace: (href: string) => calls.replace.push(href),
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
    _calls: calls,
  };
}

function makeSession(method = 'password'): SessionMetadata {
  return {
    session_id: 'sess-uni-1',
    user_id: 'user-uni-1',
    client_type: 'web',
    original_auth_method: method,
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: '2026-12-05T10:00:00Z',
    expires_at: '2026-12-12T10:00:00Z',
  };
}

function makeOrg(status: Organization['status'] = 'active'): Organization {
  return {
    id: 'org-uni-1',
    name: 'Hope Relief Foundation',
    display_name: 'Hope Relief',
    slug: 'hope-relief',
    category: 'disaster_relief',
    description: null,
    mission_statement: null,
    registration_number: null,
    tax_identifier: null,
    registration_date: null,
    contact_email: 'hq@hoperelief.org',
    contact_phone: '+919830000100',
    website_url: null,
    address_line1: '10 Relief Road',
    address_line2: null,
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    operating_areas: null,
    jurisdiction: 'IN',
    status,
    verification_status: 'verified',
    verified_at: '2026-12-01T10:00:00Z',
    created_at: '2026-11-20T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    capabilities: {
      can_view_branches: false,
      can_create_branches: false,
      can_update_profile: false,
      can_view_full_summary: false,
    },
  };
}

function makeDashboard(roles: string[]): NgoDashboardResponse {
  return {
    dashboard_mode: 'verified_operational',
    display_status: 'Approved',
    status_explanation: 'Active verified NGO.',
    user: {
      user_id: 'user-uni-1',
      full_name: 'Priya Officer',
      email: 'priya@hoperelief.org',
      phone: '+919876543210',
      account_status: 'active',
      roles,
    },
    organization: null,
    application: null,
    progress: null,
    timeline: [],
    operational_summary: {
      is_operational_active: true,
      active_administrators_count: 1,
      active_owners_count: 1,
      active_members_count: 4,
      pending_invitations_count: 0,
      pending_membership_requests_count: 0,
      approved_membership_requests_count: 2,
      total_branches_count: 2,
      active_branches_count: 2,
      standby_branches_count: 0,
      need_pool_count: 3,
      active_needs_count: 1,
      pending_collaboration_requests_count: 0,
      has_headquarters: true,
      headquarters_city: 'Kolkata',
      branches: [],
      permitted_modules: [],
    },
    achievements: [],
    achievements_empty_message: null,
    recent_activity: [],
    notifications: [],
  };
}

function Wrapper({
  children,
  pathname = '/login',
  searchParams = new URLSearchParams(),
  router = createMockRouter(),
  authValues = {},
}: {
  children: React.ReactNode;
  pathname?: string;
  searchParams?: URLSearchParams;
  router?: ReturnType<typeof createMockRouter>;
  authValues?: Partial<AuthContextType>;
}) {
  const defaultAuth: AuthContextType = {
    session: null,
    organization: null,
    dashboard: null,
    applications: [],
    applicationStatus: null,
    isLoading: false,
    error: null,
    isAuthenticated: false,
    isApprovedNgoUser: false,
    isPendingActivation: false,
    isApplicant: false,
    isSuspendedOrDeactivated: false,
    refreshOrganization: async () => {},
    refreshDashboard: async () => null,
    refreshSession: async () => ({
      session: null,
      organization: null,
      dashboard: null,
      applications: [],
      applicationStatus: null,
    }),
    logout: async () => {},
    ...authValues,
  };

  return (
    <LanguageProvider>
      <AppRouterContext.Provider value={router}>
        <PathnameContext.Provider value={pathname}>
          <SearchParamsContext.Provider value={searchParams}>
            <AuthContext.Provider value={defaultAuth}>{children}</AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    </LanguageProvider>
  );
}

describe('Universal NGO Portal Login & Role-Aware Routing', () => {
  const origLogin = apiClient.auth.login;
  const origRequestOtp = apiClient.auth.requestOtp;
  const origLoginWithOtp = apiClient.auth.loginWithOtp;
  const origListMembership = apiClient.governance.listMembershipRequests;
  const origApproveMembership = apiClient.governance.approveMembershipRequest;
  const origGetBranches = apiClient.organizations.getBranches;

  beforeEach(() => {
    cleanup();
  });

  afterEach(() => {
    cleanup();
    apiClient.auth.login = origLogin;
    apiClient.auth.requestOtp = origRequestOtp;
    apiClient.auth.loginWithOtp = origLoginWithOtp;
    apiClient.governance.listMembershipRequests = origListMembership;
    apiClient.governance.approveMembershipRequest = origApproveMembership;
    apiClient.organizations.getBranches = origGetBranches;
  });

  test('Account-type selector displays only approved NGO-member categories and excludes Platform Admin', () => {
    render(
      <Wrapper>
        <LoginPage />
      </Wrapper>
    );

    const selector = screen.getByTestId('ngo-account-type-selector');
    assert.equal(selector.getAttribute('role'), 'radiogroup');

    assert.ok(screen.getByTestId('login-category-ngo_admin'));
    assert.ok(screen.getByTestId('login-category-needs_officer'));
    assert.ok(screen.getByTestId('login-category-operations_finance'));
    assert.ok(screen.getByTestId('login-category-field_coordinator'));
    assert.ok(screen.getByTestId('login-category-volunteer_field_worker'));

    // Platform Administrator MUST NOT appear anywhere in the NGO Portal login selector
    assert.equal(screen.queryByText(/Platform Administrator/i), null);
    assert.equal(screen.queryByText(/Platform Admin/i), null);
  });

  test('Dynamic category switching updates form cleanly without page reload and hides email/password for OTP-only roles', () => {
    render(
      <Wrapper>
        <LoginPage />
      </Wrapper>
    );

    // Default: NGO Administrator -> Email + Password form only
    assert.ok(screen.getByTestId('email-password-login-form'));
    assert.equal(screen.queryByTestId('mobile-otp-request-form'), null);

    // Switch to Needs Officer -> Email + Password with Needs Officer instructions
    fireEvent.click(screen.getByTestId('login-category-needs_officer'));
    assert.match(
      screen.getByTestId('active-login-category-title').textContent || '',
      /Needs Officer/i
    );
    assert.ok(screen.getByTestId('email-password-login-form'));
    assert.equal(screen.queryByTestId('mobile-otp-request-form'), null);

    // Switch to NGO Volunteer / Field Worker -> Mobile + OTP ONLY, NO email/password inputs
    fireEvent.click(screen.getByTestId('login-category-volunteer_field_worker'));
    assert.ok(screen.getByTestId('mobile-otp-request-form'));
    assert.equal(screen.queryByTestId('email-password-login-form'), null);
    assert.equal(screen.queryByLabelText(/Email Address/i), null);
    assert.equal(screen.queryByLabelText(/^Password/i), null);

    // Keyboard ArrowRight wraps from last radio back to NGO Administrator
    fireEvent.keyDown(screen.getByTestId('login-category-volunteer_field_worker'), {
      key: 'ArrowRight',
    });
    assert.equal(
      screen.getByTestId('login-category-ngo_admin').getAttribute('aria-checked'),
      'true'
    );
    assert.ok(screen.getByTestId('email-password-login-form'));
  });

  test('Accepted Needs Officer selects Needs Officer, authenticates with email/password, and routes to /officer/overview', async () => {
    const router = createMockRouter();
    let capturedPayload: any = null;

    apiClient.auth.login = async (payload) => {
      capturedPayload = payload;
      return { status: 'authenticated', mfa_required: false };
    };

    render(
      <Wrapper
        router={router}
        searchParams={new URLSearchParams('category=needs_officer')}
        authValues={{
          refreshSession: async () => ({
            session: makeSession('password'),
            organization: makeOrg('active'),
            dashboard: makeDashboard(['needs_officer']),
            applications: [],
            applicationStatus: null,
          }),
        }}
      >
        <LoginPage />
      </Wrapper>
    );

    assert.equal(
      screen.getByTestId('login-category-needs_officer').getAttribute('aria-checked'),
      'true'
    );

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'priya.officer@hoperelief.org' },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: 'OfficerPass!2026' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      assert.deepEqual(capturedPayload, {
        email: 'priya.officer@hoperelief.org',
        password: 'OfficerPass!2026',
      });
      assert.ok(
        router._calls.replace.includes('/officer/overview'),
        `Expected /officer/overview, got ${JSON.stringify(router._calls.replace)}`
      );
    });
  });

  test('Security: selecting Needs Officer in UI cannot grant officer access to a user without backend needs_officer role', async () => {
    const router = createMockRouter();

    apiClient.auth.login = async () => ({ status: 'authenticated', mfa_required: false });

    render(
      <Wrapper
        router={router}
        authValues={{
          refreshSession: async () => ({
            session: makeSession('password'),
            organization: makeOrg('active'),
            dashboard: makeDashboard(['ngo_hq_admin']),
            applications: [],
            applicationStatus: null,
          }),
        }}
      >
        <LoginPage />
      </Wrapper>
    );

    // User clicks Needs Officer category even though backend only grants ngo_hq_admin
    fireEvent.click(screen.getByTestId('login-category-needs_officer'));
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'hq.admin@hoperelief.org' },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: 'AdminPass!2026' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      assert.ok(router._calls.replace.includes('/overview'));
      assert.equal(router._calls.replace.includes('/officer/overview'), false);
    });
  });

  test('NGO Volunteer / Field Worker completes Mobile + OTP request, cooldown, verification, and routes to /applications', async () => {
    const router = createMockRouter();
    let otpRequestPayload: any = null;
    let otpLoginPayload: any = null;

    apiClient.auth.requestOtp = async (payload) => {
      otpRequestPayload = payload;
      return {
        status: 'ok',
        message: 'If the phone number is eligible, an OTP has been sent.',
        challenge_id: 'ch-vol-123',
        resend_cooldown_seconds: 30,
        expires_in_seconds: 300,
      };
    };
    apiClient.auth.loginWithOtp = async (payload) => {
      otpLoginPayload = payload;
      return {
        status: 'ok',
        user_id: 'user-vol-1',
        auth_method: 'otp',
        assurance_level: 'aal1',
        mfa_verified: false,
        is_restricted: false,
        roles: ['volunteer'],
        session: { session_id: 'sess-otp-1' },
        access_token: null,
      };
    };

    render(
      <Wrapper
        router={router}
        authValues={{
          refreshSession: async () => ({
            session: makeSession('otp'),
            organization: null,
            dashboard: makeDashboard(['volunteer']),
            applications: [],
            applicationStatus: null,
          }),
        }}
      >
        <LoginPage />
      </Wrapper>
    );

    fireEvent.click(screen.getByTestId('login-category-volunteer_field_worker'));

    // Invalid format without '+' shows validation alert
    fireEvent.change(screen.getByLabelText(/Registered Mobile Number/i), {
      target: { value: '9876543210' },
    });
    fireEvent.click(screen.getByTestId('request-otp-btn'));
    assert.ok(screen.getByRole('alert'));
    assert.equal(otpRequestPayload, null);

    // Valid international phone requests OTP
    fireEvent.change(screen.getByLabelText(/Registered Mobile Number/i), {
      target: { value: '+919876543210' },
    });
    fireEvent.click(screen.getByTestId('request-otp-btn'));

    await waitFor(() => {
      assert.deepEqual(otpRequestPayload, { phone: '+919876543210', purpose: 'login' });
      assert.ok(screen.getByTestId('mobile-otp-verify-form'));
      assert.ok(screen.getByTestId('otp-status-banner'));
      assert.equal(
        (screen.getByTestId('resend-otp-btn') as HTMLButtonElement).disabled,
        true
      );
    });

    // Enter OTP and verify
    fireEvent.change(screen.getByLabelText(/One-Time Verification Code/i), {
      target: { value: '481920' },
    });
    fireEvent.click(screen.getByTestId('verify-otp-btn'));

    await waitFor(() => {
      assert.deepEqual(otpLoginPayload, {
        challenge_id: 'ch-vol-123',
        otp_code: '481920',
        client_type: 'web',
      });
      assert.ok(router._calls.replace.includes('/applications'));
      assert.equal(router._calls.replace.includes('/overview'), false);
    });
  });

  test('OTP 403 inactive NGO membership and 429 cooldown display clear feedback', async () => {
    apiClient.auth.requestOtp = async () => ({
      status: 'ok',
      message: 'If the phone number is eligible, an OTP has been sent.',
      challenge_id: 'ch-vol-403',
      resend_cooldown_seconds: 30,
      expires_in_seconds: 300,
    });
    apiClient.auth.loginWithOtp = async () => {
      const err: any = new Error('Volunteer membership has not been approved by an NGO administrator.');
      err.status = 403;
      err.userMessage = 'Volunteer membership has not been approved by an NGO administrator.';
      throw err;
    };

    render(
      <Wrapper>
        <LoginPage />
      </Wrapper>
    );

    fireEvent.click(screen.getByTestId('login-category-volunteer_field_worker'));
    fireEvent.change(screen.getByLabelText(/Registered Mobile Number/i), {
      target: { value: '+919876543210' },
    });
    fireEvent.click(screen.getByTestId('request-otp-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('mobile-otp-verify-form'));
    });

    fireEvent.change(screen.getByLabelText(/One-Time Verification Code/i), {
      target: { value: '654321' },
    });
    fireEvent.click(screen.getByTestId('verify-otp-btn'));

    await waitFor(() => {
      assert.match(
        screen.getByRole('alert').textContent || '',
        /not been approved/i
      );
    });

    // Change mobile number returns cleanly to Step 1
    fireEvent.click(screen.getByTestId('change-mobile-number-btn'));
    assert.ok(screen.getByTestId('mobile-otp-request-form'));
  });

  test('Route policy enforces dual-role tie-breaking and blocks unauthorized direct workspace routes', async () => {
    // Dual-role (ngo_hq_admin + needs_officer): preferredCategory breaks tie safely
    assert.equal(
      determinePostLoginRedirect({
        organization: makeOrg('active'),
        roles: ['ngo_hq_admin', 'needs_officer'],
        preferredCategory: 'needs_officer',
      }),
      '/officer/overview'
    );
    assert.equal(
      determinePostLoginRedirect({
        organization: makeOrg('active'),
        roles: ['ngo_hq_admin', 'needs_officer'],
        preferredCategory: 'ngo_admin',
      }),
      '/overview'
    );

    // Volunteer-only never gets workspace access
    assert.equal(
      determinePostLoginRedirect({
        organization: makeOrg('active'),
        roles: ['volunteer'],
        requestedRedirect: '/overview',
      }),
      '/applications'
    );

    // Dedicated Needs Officer cannot access admin management routes directly
    assert.equal(isRouteAuthorizedForRoles('/membership-requests', ['needs_officer']), false);
    assert.equal(isRouteAuthorizedForRoles('/administrators', ['needs_officer']), false);
    assert.equal(isRouteAuthorizedForRoles('/branches', ['needs_officer']), false);
    assert.equal(isRouteAuthorizedForRoles('/governance/policy', ['needs_officer']), false);
    assert.equal(isRouteAuthorizedForRoles('/officer/overview', ['needs_officer']), true);

    const router = createMockRouter();
    render(
      <Wrapper
        pathname="/membership-requests"
        router={router}
        authValues={{
          isAuthenticated: true,
          isApprovedNgoUser: true,
          session: makeSession('password'),
          organization: makeOrg('active'),
          dashboard: makeDashboard(['needs_officer']),
        }}
      >
        <WorkspaceLayout>
          <div data-testid="admin-only-secret">Admin Membership Review</div>
        </WorkspaceLayout>
      </Wrapper>
    );

    assert.equal(screen.queryByTestId('admin-only-secret'), null);
    assert.ok(screen.getByTestId('workspace-route-redirecting'));
    await waitFor(() => {
      assert.ok(router._calls.replace.includes('/officer/overview'));
    });
  });

  test('MembershipRequestsPage allows NGO Admin to approve a Needs Officer with optional branch scope', async () => {
    const sampleBranch: Branch = {
      id: 'branch-south-1',
      organization_id: 'org-uni-1',
      name: 'Howrah South Branch',
      branch_code: 'HWH-S1',
      is_headquarters: false,
      operational_status: 'active',
      contact_email: 'south@hoperelief.org',
      contact_phone: '+919830000102',
      address_line1: '20 South St',
      address_line2: null,
      city: 'Howrah',
      state_province: 'West Bengal',
      postal_code: '711101',
      country_code: 'IN',
      latitude: null,
      longitude: null,
      coverage_area: null,
      created_at: '2026-11-20T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
    };

    const officerReq: MembershipRequestDTO = {
      id: 'req-officer-1',
      organization_id: 'org-uni-1',
      applicant_user_id: 'user-off-1',
      applicant_full_name: 'Priya Officer',
      applicant_email: 'priya@hoperelief.org',
      requested_role: 'needs_officer',
      scope_type: 'organization',
      status: 'pending',
      message: 'Ready to manage community need drafts.',
      created_at: '2026-12-04T09:00:00Z',
      updated_at: '2026-12-04T09:00:00Z',
    };

    let approvalPayload: any = null;
    apiClient.governance.listMembershipRequests = async () => [officerReq];
    apiClient.organizations.getBranches = async () => ({
      items: [sampleBranch],
      total: 1,
      skip: 0,
      limit: 100,
    });
    apiClient.governance.approveMembershipRequest = async (_orgId, _reqId, payload) => {
      approvalPayload = payload;
      return {
        ...officerReq,
        status: 'approved',
        assigned_role: payload?.assigned_role || 'needs_officer',
        branch_id: payload?.branch_id || null,
        scope_type: payload?.scope_type || 'organization',
      };
    };

    render(
      <Wrapper
        pathname="/membership-requests"
        authValues={{
          isAuthenticated: true,
          isApprovedNgoUser: true,
          session: makeSession('password'),
          organization: makeOrg('active'),
          dashboard: makeDashboard(['ngo_owner']),
        }}
      >
        <MembershipRequestsPage />
      </Wrapper>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('Priya Officer'));
    });

    // Branch selector is available for Needs Officer with Organization-wide default
    const branchSelect = screen.getByLabelText(
      /Assign branch for Priya Officer/i
    ) as HTMLSelectElement;
    assert.equal(branchSelect.value, '');

    // Select Howrah South Branch and approve
    fireEvent.change(branchSelect, { target: { value: 'branch-south-1' } });
    fireEvent.click(screen.getByTestId('approve-membership-req-officer-1'));

    await waitFor(() => {
      assert.equal(approvalPayload?.assigned_role, 'needs_officer');
      assert.equal(approvalPayload?.scope_type, 'branch');
      assert.equal(approvalPayload?.branch_id, 'branch-south-1');
    });
  });
});
