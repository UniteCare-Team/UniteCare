import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import {
  ConflictError,
  type ActiveNeedItem,
  type NeedPoolItem,
  type NgoDashboardResponse,
  type Organization,
  type SessionMetadata,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  determinePostLoginRedirect,
  isWorkspaceRoute,
} from '@/lib/route-policy';
import { Sidebar } from '@/components/Sidebar';
import OverviewPage from '@/app/(workspace)/overview/page';
import NeedPoolPage from '@/app/(workspace)/needs/pool/page';
import MyActiveNeedsPage from '@/app/(workspace)/needs/active/page';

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
    session_id: 'sess-needs-1',
    user_id: 'user-owner-1',
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: '2026-12-01T10:00:00Z',
    expires_at: '2026-12-08T10:00:00Z',
  };
}

function makeOrg(overrides: Partial<Organization> = {}): Organization {
  return {
    id: 'org-needs-1',
    name: 'Coastal Relief Foundation',
    display_name: 'Coastal Relief',
    slug: 'coastal-relief',
    category: 'disaster_relief',
    description: null,
    mission_statement: null,
    registration_number: 'WB-2026-888',
    tax_identifier: null,
    registration_date: null,
    contact_email: 'hq@coastalrelief.org',
    contact_phone: '+919830000001',
    website_url: null,
    address_line1: '12 Strand Road',
    address_line2: null,
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    operating_areas: null,
    jurisdiction: 'IN',
    status: 'active',
    verification_status: 'verified',
    verified_at: '2026-12-01T10:00:00Z',
    created_at: '2026-11-28T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    capabilities: {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    },
    ...overrides,
  };
}

function makeDashboard(
  overrides: Partial<NgoDashboardResponse> = {}
): NgoDashboardResponse {
  return {
    dashboard_mode: 'verified_operational',
    display_status: 'Approved',
    status_explanation: 'Verified and active.',
    user: {
      user_id: 'user-owner-1',
      full_name: 'Sougata Ghosh',
      email: 'owner@coastalrelief.org',
      phone: '+919830000001',
      account_status: 'active',
      roles: ['ngo_owner'],
    },
    organization: {
      id: 'org-needs-1',
      name: 'Coastal Relief Foundation',
      display_name: 'Coastal Relief',
      slug: 'coastal-relief',
      category: 'disaster_relief',
      registration_number: 'WB-2026-888',
      official_reference: 'UC-NGO-ORGNEEDS',
      status: 'active',
      verification_status: 'verified',
      verified_at: '2026-12-01T10:00:00Z',
      created_at: '2026-11-28T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
    },
    application: null,
    progress: {
      profile_completed_fields: 12,
      profile_total_fields: 14,
      profile_completion_percent: 86,
      required_documents_uploaded: 4,
      required_documents_total: 4,
      total_documents_uploaded: 4,
      sections: [],
    },
    timeline: [],
    operational_summary: {
      is_operational_active: true,
      active_administrators_count: 3,
      active_owners_count: 1,
      active_members_count: 8,
      pending_invitations_count: 1,
      pending_membership_requests_count: 2,
      approved_membership_requests_count: 4,
      total_branches_count: 3,
      active_branches_count: 2,
      standby_branches_count: 1,
      need_pool_count: 5,
      active_needs_count: 2,
      pending_collaboration_requests_count: 1,
      has_headquarters: true,
      headquarters_city: 'Kolkata',
      branches: [],
      permitted_modules: [
        {
          key: 'overview',
          label: 'Verified NGO Dashboard',
          description: 'Overview',
          route: '/overview',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'need_pool',
          label: 'Need Pool',
          description: 'Discover community needs',
          route: '/needs/pool',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'active_needs',
          label: 'My Active Needs',
          description: 'Manage commitments',
          route: '/needs/active',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'branches',
          label: 'Branches',
          description: 'Manage branches',
          route: '/branches',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'membership_requests',
          label: 'Membership Requests',
          description: 'Review join requests',
          route: '/membership-requests',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'administrators',
          label: 'Administrators',
          description: 'Active admins',
          route: '/administrators',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'governance',
          label: 'Governance',
          description: 'Governance',
          route: '/governance/policy',
          enabled: true,
          locked_reason: null,
        },
        {
          key: 'achievements',
          label: 'Achievements',
          description: 'Milestones',
          route: '/achievements',
          enabled: true,
          locked_reason: null,
        },
      ],
    },
    achievements: [
      {
        key: 'ngo_verified',
        title: 'Verified NGO on UniteCare',
        description: 'Verified',
        category: 'verification',
        achieved_at: '2026-12-01T10:00:00Z',
        source_record_type: 'organization',
        source_record_id: 'org-needs-1',
        metric_value: 'Verified',
      },
    ],
    achievements_empty_message: null,
    recent_activity: [],
    notifications: [],
    ...overrides,
  };
}

function makePoolNeed(overrides: Partial<NeedPoolItem> = {}): NeedPoolItem {
  return {
    id: 'need-1',
    title: 'Clean drinking water for Ward 12 relief camp',
    description: 'Emergency drinking water and ORS needed for flood-affected locality.',
    category: 'disaster_relief',
    urgency: 'critical',
    locality: 'Ward 12',
    city: 'Kolkata',
    district: 'Kolkata',
    state_province: 'West Bengal',
    country_code: 'IN',
    required_resources: [
      { name: 'Drinking Water', quantity: 500, unit: 'liters' },
      { name: 'ORS Packets', quantity: 200, unit: 'packs' },
    ],
    status: 'open',
    source_disclosed: false,
    source_type: null,
    source_label: null,
    submitting_organization_name: null,
    target_date: '2026-12-10',
    timeframe_label: 'Within 48 hours',
    active_collaborators_count: 1,
    active_collaborators: [
      {
        organization_id: 'org-partner-1',
        organization_name: 'Bengal Aid Network',
        status: 'accepted',
        committed_at: '2026-12-03T10:00:00Z',
      },
    ],
    my_collaboration: null,
    can_request_collaboration: true,
    created_at: '2026-12-03T08:00:00Z',
    updated_at: '2026-12-03T08:00:00Z',
    ...overrides,
  };
}

function makeActiveNeedItem(
  overrides: Partial<ActiveNeedItem> = {}
): ActiveNeedItem {
  const baseNeed = makePoolNeed({
    id: 'need-active-1',
    title: 'Flood shelter blankets and dry rations',
    status: 'in_progress',
    active_collaborators_count: 2,
    active_collaborators: [
      {
        organization_id: 'org-needs-1',
        organization_name: 'Coastal Relief',
        status: 'accepted',
        committed_at: '2026-12-03T11:00:00Z',
      },
      {
        organization_id: 'org-partner-2',
        organization_name: 'Sundarban Care',
        status: 'in_progress',
        committed_at: '2026-12-03T12:00:00Z',
      },
    ],
  });
  return {
    need: baseNeed,
    collaboration: {
      id: 'collab-active-1',
      need_id: baseNeed.id,
      organization_id: 'org-needs-1',
      organization_name: 'Coastal Relief',
      branch_id: 'branch-hq-1',
      branch_name: 'Coastal Relief HQ',
      status: 'accepted',
      proposed_contribution: 'Supplying 100 thermal blankets from Kolkata HQ.',
      contributed_resources: [],
      progress_percent: 25,
      progress_notes: 'Blankets packed for dispatch.',
      decision_reason: 'Approved for multi-NGO coordination.',
      reviewed_at: '2026-12-03T11:00:00Z',
      committed_at: '2026-12-03T11:00:00Z',
      completed_at: null,
      created_at: '2026-12-03T09:00:00Z',
      updated_at: '2026-12-03T11:00:00Z',
    },
    is_shared_need: true,
    can_update_collaboration: true,
    allowed_next_statuses: ['in_progress', 'completed'],
    ...overrides,
  };
}

function renderWorkspace(
  ui: React.ReactNode,
  {
    pathname = '/overview',
    org = makeOrg(),
    dashboard = makeDashboard(),
  }: {
    pathname?: string;
    org?: Organization;
    dashboard?: NgoDashboardResponse | null;
  } = {}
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
                refreshDashboard: async () => dashboard,
                refreshSession: async () => ({
                  session: makeSession(),
                  organization: org,
                  dashboard,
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

describe('NGO Portal Dashboard & Needs Workflow', () => {
  let origGetOrgDash: typeof apiClient.getOrganizationDashboard;
  let origGetBranches: typeof apiClient.organizations.getBranches;
  let origListPool: typeof apiClient.needs.listPool;
  let origListActive: typeof apiClient.needs.listActive;
  let origReqCollab: typeof apiClient.needs.requestCollaboration;
  let origUpdateCollab: typeof apiClient.needs.updateCollaboration;

  beforeEach(() => {
    origGetOrgDash = apiClient.getOrganizationDashboard;
    origGetBranches = apiClient.organizations.getBranches;
    origListPool = apiClient.needs.listPool;
    origListActive = apiClient.needs.listActive;
    origReqCollab = apiClient.needs.requestCollaboration;
    origUpdateCollab = apiClient.needs.updateCollaboration;

    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 50,
    });
  });

  afterEach(() => {
    cleanup();
    apiClient.getOrganizationDashboard = origGetOrgDash;
    apiClient.organizations.getBranches = origGetBranches;
    apiClient.needs.listPool = origListPool;
    apiClient.needs.listActive = origListActive;
    apiClient.needs.requestCollaboration = origReqCollab;
    apiClient.needs.updateCollaboration = origUpdateCollab;
  });

  test('1. Dashboard: post-login redirect targets /overview, displays real org/branch/needs counts, and removes Profile Completion, Verified Achievements, and Permitted Operational Modules', async () => {
    assert.equal(determinePostLoginRedirect({ organization: makeOrg() }), '/overview');

    const dash = makeDashboard();
    apiClient.getOrganizationDashboard = async () => dash;

    renderWorkspace(<OverviewPage />, { pathname: '/overview', dashboard: dash });

    await waitFor(() => {
      assert.equal(screen.getByTestId('metric-branches').textContent, '2');
      assert.equal(screen.getByTestId('metric-active-admins').textContent, '3');
      assert.equal(screen.getByTestId('metric-pending-invitations').textContent, '3');
      assert.equal(screen.getByTestId('metric-need-pool').textContent, '5');
      assert.equal(screen.getByTestId('metric-active-needs').textContent, '2');
      assert.equal(screen.getByTestId('metric-pending-collaborations').textContent, '1');
    });

    // Removed sections MUST NOT be rendered on /overview
    assert.equal(screen.queryByText(/Profile Completion/i), null);
    assert.equal(screen.queryByTestId('metric-profile-completion'), null);
    assert.equal(screen.queryByText(/Verified Achievements/i), null);
    assert.equal(screen.queryByTestId('overview-achievements-summary'), null);
    assert.equal(screen.queryByText(/Permitted Operational Modules/i), null);

    // Quick actions present with correct routes
    assert.equal(
      screen.getByTestId('quick-action-need-pool').getAttribute('href'),
      '/needs/pool'
    );
    assert.equal(
      screen.getByTestId('quick-action-active-needs').getAttribute('href'),
      '/needs/active'
    );
    assert.equal(
      screen.getByTestId('quick-action-branches').getAttribute('href'),
      '/branches'
    );
    assert.equal(
      screen.getByTestId('quick-action-pending-requests').getAttribute('href'),
      '/membership-requests'
    );
  });

  test('2. Dashboard: respects permissions (hides unauthorized quick actions) and handles loading, error, and unavailable states honestly', async () => {
    // Loading + Error state when no cached dashboard
    apiClient.getOrganizationDashboard = async () => {
      throw new Error('Backend temporarily unavailable');
    };
    renderWorkspace(<OverviewPage />, { pathname: '/overview', dashboard: null });
    await waitFor(() => {
      assert.ok(screen.getByTestId('dashboard-error-state'));
      // Unavailable counts must show "Unavailable" rather than fabricated 0
      assert.equal(screen.getByTestId('metric-need-pool').textContent, 'Unavailable');
    });

    cleanup();

    // Restricted permissions hide Branches and Pending Requests actions
    const restrictedOrg = makeOrg({
      capabilities: {
        can_view_branches: false,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });
    const restrictedDash = makeDashboard();
    restrictedDash.operational_summary.permitted_modules =
      restrictedDash.operational_summary.permitted_modules.map((m) =>
        m.key === 'branches' || m.key === 'membership_requests' || m.key === 'governance'
          ? { ...m, enabled: false }
          : m
      );
    apiClient.getOrganizationDashboard = async () => restrictedDash;

    renderWorkspace(<OverviewPage />, {
      pathname: '/overview',
      org: restrictedOrg,
      dashboard: restrictedDash,
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('quick-action-need-pool'));
      assert.equal(screen.queryByTestId('quick-action-branches'), null);
      assert.equal(screen.queryByTestId('quick-action-pending-requests'), null);
    });
  });

  test('3. Navigation: Sidebar shows Need Pool and My Active Needs without duplicates, highlights active route, and respects module permissions', () => {
    assert.equal(isWorkspaceRoute('/needs/pool'), true);
    assert.equal(isWorkspaceRoute('/needs/active'), true);
    assert.equal(isWorkspaceRoute('/needs/abc-123'), true);

    const { container } = renderWorkspace(<Sidebar />, { pathname: '/needs/pool' });

    const poolLinks = container.querySelectorAll('a[href="/needs/pool"]');
    const activeLinks = container.querySelectorAll('a[href="/needs/active"]');
    assert.equal(poolLinks.length, 1, 'Expected exactly one Need Pool link');
    assert.equal(activeLinks.length, 1, 'Expected exactly one My Active Needs link');
    assert.equal(poolLinks[0].getAttribute('aria-current'), 'page');
    assert.equal(activeLinks[0].getAttribute('aria-current'), null);
    assert.equal(screen.getByTestId('sidebar-active-needs-badge').textContent, '2');

    // Hiding Need Pool / My Active Needs when module permission is false
    cleanup();
    const lockedDash = makeDashboard();
    lockedDash.operational_summary.permitted_modules =
      lockedDash.operational_summary.permitted_modules.map((m) =>
        m.key === 'need_pool' || m.key === 'active_needs' ? { ...m, enabled: false } : m
      );
    const locked = renderWorkspace(<Sidebar />, {
      pathname: '/overview',
      dashboard: lockedDash,
    });
    assert.equal(locked.container.querySelector('a[href="/needs/pool"]'), null);
    assert.equal(locked.container.querySelector('a[href="/needs/active"]'), null);
  });

  test('4. Need Pool: renders eligible needs, hides undisclosed sources, filters, requests collaboration, and handles duplicate 409 safely', async () => {
    let lastQuery: Record<string, unknown> | undefined;
    let poolItems: NeedPoolItem[] = [
      makePoolNeed({ id: 'need-1', source_disclosed: false, source_label: null }),
      makePoolNeed({
        id: 'need-2',
        title: 'School notebooks for rural learning center',
        category: 'education',
        urgency: 'medium',
        source_disclosed: true,
        source_label: 'Bengal Education Trust',
      }),
    ];

    apiClient.needs.listPool = async (query) => {
      lastQuery = query as Record<string, unknown>;
      return {
        items: poolItems,
        total: poolItems.length,
        skip: 0,
        limit: 50,
        capabilities: {
          can_view_needs: true,
          can_create_need: true,
          can_request_collaboration: true,
          can_update_collaboration: true,
        },
      };
    };

    let submittedNeedId = '';
    let submittedContribution = '';
    apiClient.needs.requestCollaboration = async (needId, payload) => {
      submittedNeedId = needId;
      submittedContribution = payload.proposed_contribution;
      if (payload.proposed_contribution.includes('DUPLICATE')) {
        throw new ConflictError(
          'Your organization already has an active collaboration record for this need.'
        );
      }
      poolItems = poolItems.map((n) =>
        n.id === needId
          ? {
              ...n,
              can_request_collaboration: false,
              my_collaboration: {
                id: 'collab-new-1',
                need_id: needId,
                organization_id: 'org-needs-1',
                status: 'requested',
                proposed_contribution: payload.proposed_contribution,
                contributed_resources: [],
                created_at: '2026-12-04T12:00:00Z',
                updated_at: '2026-12-04T12:00:00Z',
              },
            }
          : n
      );
      return poolItems[0].my_collaboration!;
    };

    renderWorkspace(<NeedPoolPage />, { pathname: '/needs/pool' });

    await waitFor(() => {
      assert.ok(screen.getByTestId('need-pool-card-need-1'));
      assert.ok(screen.getByTestId('need-pool-card-need-2'));
    });

    // Source disclosure rules verified
    assert.equal(screen.getByTestId('need-source-need-1').textContent, 'Source undisclosed');
    assert.equal(
      screen.getByTestId('need-source-need-2').textContent,
      'Source: Bengal Education Trust'
    );

    // Search & filter sends backend query parameters
    fireEvent.change(screen.getByTestId('need-pool-search-input'), {
      target: { value: 'Ward 12' },
    });
    fireEvent.click(screen.getByTestId('need-pool-search-submit'));
    await waitFor(() => {
      assert.equal(lastQuery?.search, 'Ward 12');
    });

    // Request collaboration modal submits real POST and displays pending (NOT auto-approved) status
    fireEvent.click(screen.getByTestId('request-collab-btn-need-1'));
    assert.ok(screen.getByTestId('request-collaboration-modal'));
    fireEvent.change(screen.getByLabelText(/Proposed Contribution/i), {
      target: { value: 'DUPLICATE check for conflict error handling' },
    });
    fireEvent.click(screen.getByTestId('confirm-request-collab-btn'));
    await waitFor(() => {
      assert.match(screen.getByRole('alert').textContent || '', /already has an active collaboration/i);
    });

    // Submit valid collaboration request
    fireEvent.change(screen.getByLabelText(/Proposed Contribution/i), {
      target: { value: 'Providing 250L clean bottled water from Kolkata HQ.' },
    });
    fireEvent.click(screen.getByTestId('confirm-request-collab-btn'));

    await waitFor(() => {
      assert.equal(submittedNeedId, 'need-1');
      assert.match(submittedContribution, /250L clean bottled water/);
      assert.match(
        screen.getByTestId('my-collab-status-need-1').textContent || '',
        /Requested \(Pending Approval\)/i
      );
      assert.ok(screen.getByTestId('pending-collab-indicator-need-1'));
    });
  });

  test('5. Need Pool: displays honest empty and filtered-empty states without fake needs', async () => {
    apiClient.needs.listPool = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 50,
      capabilities: {
        can_view_needs: true,
        can_create_need: false,
        can_request_collaboration: false,
        can_update_collaboration: false,
      },
    });

    renderWorkspace(<NeedPoolPage />, { pathname: '/needs/pool' });

    await waitFor(() => {
      assert.ok(screen.getByTestId('need-pool-empty'));
    });

    fireEvent.change(screen.getByTestId('need-pool-category-filter'), {
      target: { value: 'healthcare' },
    });
    await waitFor(() => {
      assert.ok(screen.getByTestId('need-pool-filtered-empty'));
    });
  });

  test('6. My Active Needs: distinguishes overall need status from NGO contribution status, shows multi-NGO shared badge, runs real status updates, and renders empty state', async () => {
    let activeItems: ActiveNeedItem[] = [makeActiveNeedItem()];
    let updatedPayload: Record<string, unknown> | null = null;

    apiClient.needs.listActive = async () => ({
      items: activeItems,
      total: activeItems.length,
      skip: 0,
      limit: 50,
      counts_by_status: {
        accepted: activeItems.filter((i) => i.collaboration.status === 'accepted').length,
        in_progress: activeItems.filter((i) => i.collaboration.status === 'in_progress').length,
        completed: activeItems.filter((i) => i.collaboration.status === 'completed').length,
      },
      capabilities: {
        can_view_needs: true,
        can_create_need: true,
        can_request_collaboration: true,
        can_update_collaboration: true,
      },
    });

    apiClient.needs.updateCollaboration = async (_needId, _collabId, payload) => {
      updatedPayload = payload as Record<string, unknown>;
      activeItems = activeItems.map((i) => ({
        ...i,
        collaboration: {
          ...i.collaboration,
          status: (payload.status || i.collaboration.status) as any,
          progress_percent: payload.progress_percent ?? i.collaboration.progress_percent,
        },
        allowed_next_statuses: payload.status === 'in_progress' ? ['completed'] : [],
      }));
      return activeItems[0].collaboration;
    };

    renderWorkspace(<MyActiveNeedsPage />, { pathname: '/needs/active' });

    await waitFor(() => {
      assert.ok(screen.getByTestId('active-need-card-collab-active-1'));
    });

    // Clearly separates Overall Need Status ("In Progress") vs Your NGO Contribution ("Accepted")
    assert.equal(
      screen.getByTestId('overall-need-status-collab-active-1').textContent,
      'In Progress'
    );
    assert.equal(
      screen.getByTestId('ngo-contribution-status-collab-active-1').textContent,
      'Accepted'
    );
    assert.match(
      screen.getByTestId('shared-need-badge-collab-active-1').textContent || '',
      /Shared Multi-NGO Need \(2 NGOs\)/i
    );

    // Clicking Start Work calls backend PATCH with status='in_progress'
    fireEvent.click(screen.getByTestId('start-work-btn-collab-active-1'));
    await waitFor(() => {
      assert.equal(updatedPayload?.status, 'in_progress');
      assert.equal(
        screen.getByTestId('ngo-contribution-status-collab-active-1').textContent,
        'In Progress'
      );
    });

    // Empty state check
    cleanup();
    apiClient.needs.listActive = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 50,
      counts_by_status: { accepted: 0, in_progress: 0, completed: 0 },
      capabilities: {
        can_view_needs: true,
        can_create_need: false,
        can_request_collaboration: false,
        can_update_collaboration: false,
      },
    });

    renderWorkspace(<MyActiveNeedsPage />, { pathname: '/needs/active' });
    await waitFor(() => {
      assert.ok(screen.getByTestId('active-needs-empty'));
    });
  });
});
