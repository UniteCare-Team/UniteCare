import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  AdministratorDTO,
  MembershipRequestDTO,
  NgoDashboardResponse,
  Organization,
  SessionMetadata,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import { isWorkspaceRoute } from '@/lib/route-policy';
import { Sidebar } from '@/components/Sidebar';
import { Header } from '@/components/Header';
import OverviewPage from '@/app/(workspace)/overview/page';
import AchievementsPage from '@/app/(workspace)/achievements/page';
import MembershipRequestsPage from '@/app/(workspace)/membership-requests/page';
import AdministratorsPage from '@/app/(workspace)/administrators/page';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

function makeSession(): SessionMetadata {
  return {
    session_id: 'sess-stab-1',
    user_id: 'user-owner-1',
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 86400000).toISOString(),
  };
}

function makeOrg(overrides: Partial<Organization> = {}): Organization {
  return {
    id: 'org-stab-1',
    name: 'Shanti Relief Foundation',
    display_name: 'Shanti Relief',
    slug: 'shanti-relief',
    category: 'disaster_relief',
    description: null,
    mission_statement: null,
    registration_number: 'WB-SOC-2026-999',
    tax_identifier: null,
    registration_date: null,
    contact_email: 'hq@shantirelief.org',
    contact_phone: '+919830011223',
    website_url: null,
    address_line1: '10 Park Street',
    address_line2: null,
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700016',
    country_code: 'IN',
    operating_areas: null,
    jurisdiction: 'IN',
    status: 'active',
    verification_status: 'verified',
    verified_at: '2026-11-20T10:00:00Z',
    created_at: '2026-11-18T10:00:00Z',
    updated_at: '2026-11-20T10:00:00Z',
    capabilities: {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    },
    ...overrides,
  };
}

function makeDashboard(overrides: Partial<NgoDashboardResponse> = {}): NgoDashboardResponse {
  return {
    dashboard_mode: 'verified_operational',
    display_status: 'Approved',
    status_explanation: 'Your NGO is verified and active on UniteCare.',
    user: {
      user_id: 'user-owner-1',
      full_name: 'Ananya Sen',
      email: 'owner@shantirelief.org',
      phone: '+919830011223',
      account_status: 'active',
      roles: ['ngo_owner'],
    },
    organization: {
      id: 'org-stab-1',
      name: 'Shanti Relief Foundation',
      display_name: 'Shanti Relief',
      slug: 'shanti-relief',
      category: 'disaster_relief',
      registration_number: 'WB-SOC-2026-999',
      official_reference: 'UC-NGO-ORGSTAB1',
      status: 'active',
      verification_status: 'verified',
      verified_at: '2026-11-20T10:00:00Z',
      created_at: '2026-11-18T10:00:00Z',
      updated_at: '2026-11-20T10:00:00Z',
    },
    application: null,
    progress: {
      profile_completed_fields: 14,
      profile_total_fields: 14,
      profile_completion_percent: 100,
      required_documents_uploaded: 4,
      required_documents_total: 4,
      total_documents_uploaded: 4,
      sections: [],
    },
    timeline: [],
    operational_summary: {
      is_operational_active: true,
      active_administrators_count: 2,
      active_owners_count: 1,
      active_members_count: 4,
      pending_invitations_count: 0,
      pending_membership_requests_count: 3,
      approved_membership_requests_count: 1,
      total_branches_count: 1,
      active_branches_count: 1,
      has_headquarters: true,
      headquarters_city: 'Kolkata',
      branches: [],
      permitted_modules: [
        {
          key: 'overview',
          label: 'Verified NGO Dashboard',
          description: 'Executive summary',
          route: '/overview',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'achievements',
          label: 'Achievements & Milestones',
          description: 'Verified milestones',
          route: '/achievements',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'branches',
          label: 'Branches & Operations',
          description: 'Manage branches',
          route: '/branches',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'membership_requests',
          label: 'Membership Requests',
          description: 'Review incoming applications',
          route: '/membership-requests',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'administrators',
          label: 'Active Administrators',
          description: 'Active admin directory',
          route: '/administrators',
          enabled: true,
          locked_reason: null,
        },
      ],
    },
    achievements: [
      {
        key: 'ngo_verified',
        title: 'Verified NGO on UniteCare',
        description: 'Completed Platform Admin compliance verification.',
        category: 'verification',
        achieved_at: '2026-11-20T10:00:00Z',
        source_record_type: 'organization',
        source_record_id: 'org-stab-1',
        metric_value: 'Verified',
      },
      {
        key: 'headquarters_established',
        title: 'Headquarters Operations Activated',
        description: 'Established primary headquarters in Kolkata.',
        category: 'infrastructure',
        achieved_at: '2026-11-20T10:05:00Z',
        source_record_type: 'organization_branch',
        source_record_id: 'br-hq-1',
        metric_value: 'HQ-01',
      },
    ],
    achievements_empty_message: null,
    recent_activity: [],
    notifications: [
      {
        id: 'notif-membership-pending-org-stab-1',
        severity: 'info',
        title: 'Pending Membership Requests',
        message: 'You have 3 pending membership request(s) waiting for review.',
        action_label: 'Review Requests',
        action_route: '/membership-requests',
      },
    ],
    ...overrides,
  };
}

function renderInWorkspace(
  ui: React.ReactNode,
  {
    pathname = '/overview',
    org = makeOrg(),
    dashboard = makeDashboard(),
  }: { pathname?: string; org?: Organization; dashboard?: NgoDashboardResponse } = {}
) {
  return render(
    <AppRouterContext.Provider value={mockRouter}>
      <PathnameContext.Provider value={pathname}>
        <SearchParamsContext.Provider value={new URLSearchParams()}>
          <LanguageProvider>
            <AuthContext.Provider
              value={{
                session: makeSession(),
                organization: org,
                dashboard,
                isLoading: false,
                error: null,
                isAuthenticated: true,
                isApprovedNgoUser: true,
                refreshOrganization: async () => {},
                refreshSession: async () => ({
                  session: makeSession(),
                  organization: org,
                  applications: [],
                  applicationStatus: null,
                }),
                logout: async () => {},
              }}
            >
              {ui}
            </AuthContext.Provider>
          </LanguageProvider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('Stabilization Verification: Issues 3, 4, 5 & 6', () => {
  let origGetOrgDash: typeof apiClient.getOrganizationDashboard;
  let origListReqs: typeof apiClient.governance.listMembershipRequests;
  let origApproveReq: typeof apiClient.governance.approveMembershipRequest;
  let origRejectReq: typeof apiClient.governance.rejectMembershipRequest;
  let origListAdmins: typeof apiClient.governance.listAdministrators;
  let origGetBranches: typeof apiClient.organizations.getBranches;

  beforeEach(() => {
    origGetOrgDash = apiClient.getOrganizationDashboard;
    origListReqs = apiClient.governance.listMembershipRequests;
    origApproveReq = apiClient.governance.approveMembershipRequest;
    origRejectReq = apiClient.governance.rejectMembershipRequest;
    origListAdmins = apiClient.governance.listAdministrators;
    origGetBranches = apiClient.organizations.getBranches;

    if (typeof localStorage !== 'undefined') {
      try {
        localStorage.removeItem('unitecare_locale');
      } catch {
        // Ignore in node environments without localStorage file
      }
    }
  });

  afterEach(() => {
    cleanup();
    apiClient.getOrganizationDashboard = origGetOrgDash;
    apiClient.governance.listMembershipRequests = origListReqs;
    apiClient.governance.approveMembershipRequest = origApproveReq;
    apiClient.governance.rejectMembershipRequest = origRejectReq;
    apiClient.governance.listAdministrators = origListAdmins;
    apiClient.organizations.getBranches = origGetBranches;
  });

  test('Issue 4 & 5: Route policy classifies /achievements and /membership-requests as workspace routes, and Sidebar replaces /applications with /membership-requests', () => {
    assert.equal(isWorkspaceRoute('/achievements'), true);
    assert.equal(isWorkspaceRoute('/membership-requests'), true);

    const { container } = renderInWorkspace(<Sidebar />, { pathname: '/overview' });

    // Old mistaken Onboarding Applications -> /applications link must NOT exist in workspace sidebar
    assert.equal(container.querySelector('a[href="/applications"]'), null);
    assert.equal(screen.queryByText(/Onboarding Applications/i), null);

    // Dedicated destinations MUST exist
    assert.ok(container.querySelector('a[href="/membership-requests"]'));
    assert.ok(container.querySelector('a[href="/achievements"]'));
    assert.ok(container.querySelector('a[href="/administrators"]'));
    assert.ok(container.querySelector('a[href="/branches"]'));
    assert.equal(screen.getByTestId('sidebar-pending-membership-badge').textContent, '3');

    // Capability gating: hide Branches when can_view_branches is false
    cleanup();
    const restrictedOrg = makeOrg({
      capabilities: {
        can_view_branches: false,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });
    const restricted = renderInWorkspace(<Sidebar />, {
      pathname: '/overview',
      org: restrictedOrg,
    });
    assert.equal(restricted.container.querySelector('a[href="/branches"]'), null);
  });

  test('Issue 4: Achievements page displays DB-backed milestones with category filtering and honest empty state', async () => {
    const dash = makeDashboard();
    apiClient.getOrganizationDashboard = async () => dash;

    renderInWorkspace(<AchievementsPage />, { pathname: '/achievements', dashboard: dash });

    await waitFor(() => {
      assert.ok(screen.getByTestId('achievement-card-ngo_verified'));
      assert.ok(screen.getByTestId('achievement-card-headquarters_established'));
    });

    // Filter to Verification category -> hides Infrastructure milestone
    fireEvent.click(screen.getByRole('tab', { name: /Verification/i }));
    assert.ok(screen.getByTestId('achievement-card-ngo_verified'));
    assert.equal(screen.queryByTestId('achievement-card-headquarters_established'), null);

    // Filter to Operational Activity (0 earned) -> renders honest empty state
    fireEvent.click(screen.getByRole('tab', { name: /Operational Activity/i }));
    assert.ok(screen.getByTestId('achievements-empty-state'));
  });

  test('Issues 5 & 6: MembershipRequestsPage separates role-based tabs, badges admin role requests, and validates rejection modal', async () => {
    const sampleRequests: MembershipRequestDTO[] = [
      {
        id: 'req-vol-1',
        organization_id: 'org-stab-1',
        applicant_user_id: 'u-vol-1',
        applicant_full_name: 'Riya Das',
        applicant_email: 'riya@example.org',
        requested_role: 'volunteer',
        scope_type: 'organization',
        status: 'pending',
        message: 'Ready to volunteer for relief camps.',
        created_at: '2026-11-21T09:00:00Z',
        updated_at: '2026-11-21T09:00:00Z',
      },
      {
        id: 'req-admin-1',
        organization_id: 'org-stab-1',
        applicant_user_id: 'u-admin-1',
        applicant_full_name: 'Sandeep Ghosh',
        applicant_email: 'sandeep@example.org',
        requested_role: 'ngo_hq_admin',
        scope_type: 'organization',
        status: 'pending',
        message: 'Applying for HQ administrator oversight.',
        created_at: '2026-11-21T10:00:00Z',
        updated_at: '2026-11-21T10:00:00Z',
      },
      {
        id: 'req-ops-1',
        organization_id: 'org-stab-1',
        applicant_user_id: 'u-ops-1',
        applicant_full_name: 'Meera Nair',
        applicant_email: 'meera@example.org',
        requested_role: 'finance_manager',
        scope_type: 'organization',
        status: 'pending',
        created_at: '2026-11-21T11:00:00Z',
        updated_at: '2026-11-21T11:00:00Z',
      },
    ];

    let rejectedReasonSent = '';
    apiClient.governance.listMembershipRequests = async () => sampleRequests;
    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
    });
    apiClient.governance.rejectMembershipRequest = async (_orgId, reqId, payload) => {
      rejectedReasonSent = payload.decision_reason;
      const found = sampleRequests.find((r) => r.id === reqId)!;
      return { ...found, status: 'rejected', decision_reason: payload.decision_reason };
    };

    renderInWorkspace(<MembershipRequestsPage />, { pathname: '/membership-requests' });

    await waitFor(() => {
      assert.ok(screen.getByText('Riya Das'));
      assert.ok(screen.getByText('Sandeep Ghosh'));
      assert.ok(screen.getByText('Meera Nair'));
      assert.ok(screen.getByTestId('admin-role-request-badge'));
    });

    // Switch to Administrator Requests tab -> shows ONLY admin request (Sandeep Ghosh)
    fireEvent.click(screen.getByTestId('membership-role-tab-administrators'));
    assert.ok(screen.getByText('Sandeep Ghosh'));
    assert.equal(screen.queryByText('Riya Das'), null);
    assert.equal(screen.queryByText('Meera Nair'), null);

    // Switch to Volunteers tab -> shows ONLY volunteer request (Riya Das)
    fireEvent.click(screen.getByTestId('membership-role-tab-volunteer'));
    assert.ok(screen.getByText('Riya Das'));
    assert.equal(screen.queryByText('Sandeep Ghosh'), null);

    // Open Reject modal and verify short reason validation before submitting
    fireEvent.click(screen.getByTestId('reject-membership-req-vol-1'));
    assert.ok(screen.getByTestId('reject-membership-modal'));
    fireEvent.click(screen.getByTestId('confirm-reject-membership-btn'));
    assert.ok(screen.getByRole('alert'));

    // Enter valid rejection reason and confirm
    fireEvent.change(screen.getByLabelText(/Rejection Reason/i), {
      target: { value: 'Volunteer roster is currently full.' },
    });
    fireEvent.click(screen.getByTestId('confirm-reject-membership-btn'));
    await waitFor(() => {
      assert.equal(rejectedReasonSent, 'Volunteer roster is currently full.');
    });
  });

  test('Issue 6: AdministratorsPage displays ONLY active approved administrators and never pending membership requests', async () => {
    const activeAdmins: AdministratorDTO[] = [
      {
        grantId: 'grant-1',
        userId: 'user-owner-1',
        organizationId: 'org-stab-1',
        branchId: null,
        grantedByUserId: null,
        fullName: 'Ananya Sen',
        email: 'owner@shantirelief.org',
        roleCode: 'ngo_owner',
        scopeType: 'organization',
        scopeId: 'org-stab-1',
        grantedAt: '2026-11-20T10:00:00Z',
        isOwner: true,
        status: 'active',
      },
      {
        grantId: 'grant-pending-should-filter',
        userId: 'user-pending-99',
        organizationId: 'org-stab-1',
        branchId: null,
        grantedByUserId: null,
        fullName: 'Pending Applicant Should Not Show',
        email: 'pending@shantirelief.org',
        roleCode: 'ngo_hq_admin',
        scopeType: 'organization',
        scopeId: 'org-stab-1',
        grantedAt: '2026-11-22T10:00:00Z',
        isOwner: false,
        status: 'pending',
      },
    ];

    apiClient.governance.listAdministrators = async () => activeAdmins;
    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
    });

    renderInWorkspace(<AdministratorsPage />, { pathname: '/administrators' });

    await waitFor(() => {
      assert.ok(screen.getByText('Ananya Sen'));
    });

    // Pending applicant and embedded membership-requests section MUST NOT be rendered here
    assert.equal(screen.queryByText('Pending Applicant Should Not Show'), null);
    assert.equal(screen.queryByTestId('membership-requests-section'), null);
    assert.ok(screen.getByTestId('administrators-active-only-notice'));
    assert.equal(
      screen.getByTestId('administrators-to-membership-requests-link').getAttribute('href'),
      '/membership-requests'
    );
  });

  test('Issue 3: Switching language in Workspace Header updates Sidebar and Overview immediately to Hindi and Bengali', async () => {
    const dash = makeDashboard();
    apiClient.getOrganizationDashboard = async () => dash;

    renderInWorkspace(
      <div>
        <Header />
        <Sidebar />
        <OverviewPage />
      </div>,
      { pathname: '/overview', dashboard: dash }
    );

    // Default English
    assert.ok(screen.getByTestId('workspace-language-switcher'));
    assert.ok(screen.getByTestId('sidebar-link-membership-requests').textContent?.includes('Membership Requests'));

    // Switch to Hindi
    fireEvent.click(screen.getByTestId('lang-btn-hi'));
    await waitFor(() => {
      assert.ok(
        screen.getByTestId('sidebar-link-membership-requests').textContent?.includes('सदस्यता आवेदन')
      );
      assert.ok(screen.getByTestId('sidebar-link-achievements').textContent?.includes('उपलब्धियां'));
      assert.equal(document.documentElement.lang, 'hi');
    });

    // Switch to Bengali
    fireEvent.click(screen.getByTestId('lang-btn-bn'));
    await waitFor(() => {
      assert.ok(
        screen.getByTestId('sidebar-link-membership-requests').textContent?.includes('সদস্যপদ আবেদন')
      );
      assert.ok(screen.getByTestId('sidebar-link-achievements').textContent?.includes('অর্জনসমূহ'));
      assert.equal(document.documentElement.lang, 'bn');
    });
  });
});
