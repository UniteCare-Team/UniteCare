import assert from 'node:assert/strict';
import { afterEach, describe, test } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type { NeedPoolItem, NgoDashboardResponse, Organization, SessionMetadata } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DEFAULT_PORTAL_AI_ASSIST_ENABLED,
  readPortalAiPreference,
  savePortalAiPreferenceToBackend,
  syncPortalAiPreferenceFromBackend,
  writePortalAiPreference,
} from '@/lib/ai-preferences';
import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { isWorkspaceRoute } from '@/lib/route-policy';
import { UNITECARE_SLOGAN } from '@/components/BrandLogo';
import { ReporterReviewPanel } from '@/components/needs/ReporterReviewPanel';
import { Sidebar } from '@/components/Sidebar';
import NeedPoolPage from '@/app/(workspace)/needs/pool/page';
import ReporterSubmissionsPage from '@/app/(workspace)/needs/reporter-submissions/page';
import PublicLayout from '@/app/(public)/layout';
import AndroidDownloadPage from '@/app/(public)/download/page';

const BASE_NEED: NeedPoolItem = {
  id: 'need-rep-1',
  title: 'Emergency drinking water for riverside shelter',
  description: '25 households need safe drinking water and ORS packets immediately.',
  category: 'food_and_nutrition',
  urgency: 'high',
  locality: 'Ward 5 Embankment',
  city: 'Kolkata',
  district: 'Kolkata',
  state_province: 'West Bengal',
  country_code: 'IN',
  required_resources: [],
  status: 'open',
  source_disclosed: true,
  source_type: 'field_reporter',
  source_label: 'Independent Field Reporter',
  distribution_mode: 'all_eligible_ngos',
  verification_status: 'unverified',
  occupancy_status: 'unclaimed',
  occupancy_label: 'Pending NGO Verification',
  claimed_by_my_organization: false,
  is_occupied_by_other_ngo: false,
  geo_latitude: 22.572646,
  geo_longitude: 88.363895,
  geo_accuracy_meters: 14,
  ai_assisted: true,
  evidence_count: 2,
  review_flags: [
    {
      code: 'possible_duplicate',
      severity: 'warning',
      label: 'Similar Recent Report Detected',
      detail: 'Shares locality and category with a recent report.',
    },
  ],
  can_verify: true,
  can_accept_responsibility: false,
  can_release_to_pool: false,
  active_collaborators_count: 0,
  active_collaborators: [],
  can_request_collaboration: false,
  created_at: '2026-12-08T12:00:00Z',
  updated_at: '2026-12-08T12:00:00Z',
};

describe('NGO Portal AI Preferences & Independent Reporter Verification Workflow', () => {
  afterEach(() => {
    cleanup();
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.clear();
    }
  });

  test('AI assistance defaults to ON and preserves explicit opt-out', () => {
    assert.equal(DEFAULT_PORTAL_AI_ASSIST_ENABLED, true);
    assert.equal(readPortalAiPreference(), true);

    writePortalAiPreference(false);
    assert.equal(readPortalAiPreference(), false);

    writePortalAiPreference(true);
    assert.equal(readPortalAiPreference(), true);
  });

  test('NGO Portal AI preference syncs authoritatively from backend and surfaces save failures honestly', async () => {
    writePortalAiPreference(true);

    const mockApi = {
      members: {
        getMyProfile: async () => ({
          user_id: 'u-1',
          full_name: 'Officer A',
          account_status: 'active',
          roles: ['needs_officer'],
          skills: [],
          qualifications: [],
          languages: [],
          is_available: true,
          availability_locked: false,
          active_assignments_count: 0,
          memberships: [],
          ai_assist_enabled: false,
        }),
        updateMyProfile: async (payload: { ai_assist_enabled?: boolean | null }) => ({
          user_id: 'u-1',
          full_name: 'Officer A',
          account_status: 'active',
          roles: ['needs_officer'],
          skills: [],
          qualifications: [],
          languages: [],
          is_available: true,
          availability_locked: false,
          active_assignments_count: 0,
          memberships: [],
          ai_assist_enabled: Boolean(payload.ai_assist_enabled),
        }),
      },
    };

    // Backend false overrides stale localStorage true
    const loaded = await syncPortalAiPreferenceFromBackend(mockApi);
    assert.equal(loaded.synced, true);
    assert.equal(loaded.enabled, false);
    assert.equal(readPortalAiPreference(), false);

    // Saving true persists to server and updates local cache
    const saved = await savePortalAiPreferenceToBackend(mockApi, true, false);
    assert.equal(saved.synced, true);
    assert.equal(saved.enabled, true);
    assert.equal(readPortalAiPreference(), true);

    // Server save failure reverts to previous state and does NOT falsely claim saved
    const failingApi = {
      members: {
        getMyProfile: mockApi.members.getMyProfile,
        updateMyProfile: async () => {
          throw new Error('Server unavailable');
        },
      },
    };
    const failed = await savePortalAiPreferenceToBackend(failingApi, false, true);
    assert.equal(failed.synced, false);
    assert.equal(failed.enabled, true);
    assert.ok(failed.error);
    assert.equal(readPortalAiPreference(), true);
  });

  test('ReporterReviewPanel displays provenance, advisory flags, and separates Verify from Accept', async () => {
    const origVerify = apiClient.needs.verify;
    const verifyCalls: Array<{ id: string; decision: string }> = [];
    apiClient.needs.verify = async (needId, payload) => {
      verifyCalls.push({ id: needId, decision: payload.decision });
      return {
        ...BASE_NEED,
        verification_status: 'verified',
        can_verify: false,
        can_accept_responsibility: true,
        can_release_to_pool: true,
        can_review_collaborations: false,
        incoming_collaboration_requests: [],
      };
    };

    let successMsg = '';
    let refreshed = 0;

    try {
      render(
        <ReporterReviewPanel
          items={[BASE_NEED]}
          loading={false}
          error={null}
          onRefresh={async () => {
            refreshed += 1;
          }}
          onActionSuccess={(msg) => {
            successMsg = msg;
          }}
        />
      );

      assert.ok(screen.getByText('Independent Field Reporter'));
      assert.ok(screen.getByText('Unverified — Needs Review'));
      assert.ok(screen.getByTestId('reporter-review-flags-need-rep-1'));
      assert.ok(screen.getByTestId('verify-need-btn-need-rep-1'));
      assert.ok(screen.getByTestId('reject-need-btn-need-rep-1'));
      // Cannot accept responsibility before verifying legitimacy
      assert.equal(screen.queryByTestId('accept-need-btn-need-rep-1'), null);

      fireEvent.click(screen.getByTestId('verify-need-btn-need-rep-1'));
      fireEvent.change(screen.getByTestId('reporter-action-notes-input'), {
        target: { value: 'Confirmed with shelter volunteer on phone.' },
      });
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.equal(verifyCalls.length, 1);
      });
      assert.equal(verifyCalls[0].decision, 'verify');
      assert.equal(refreshed, 1);
      assert.match(successMsg, /Verified/);
    } finally {
      apiClient.needs.verify = origVerify;
    }
  });

  test('ReporterReviewPanel handles concurrent acceptance 409 conflict cleanly', async () => {
    const verifiedItem: NeedPoolItem = {
      ...BASE_NEED,
      id: 'need-rep-2',
      verification_status: 'verified',
      occupancy_status: 'unclaimed',
      occupancy_label: 'Available — Verified',
      can_verify: false,
      can_accept_responsibility: true,
      can_release_to_pool: true,
    };

    const origAccept = apiClient.needs.accept;
    apiClient.needs.accept = async () => {
      throw new Error('This verified need has already been accepted by another NGO.');
    };

    let refreshed = 0;
    try {
      render(
        <ReporterReviewPanel
          items={[verifiedItem]}
          loading={false}
          error={null}
          onRefresh={async () => {
            refreshed += 1;
          }}
          onActionSuccess={() => {}}
        />
      );

      fireEvent.click(screen.getByTestId('accept-need-btn-need-rep-2'));
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.ok(screen.getByTestId('reporter-action-modal-error'));
      });
      assert.match(
        screen.getByTestId('reporter-action-modal-error').textContent || '',
        /already been accepted by another NGO/
      );
      assert.equal(refreshed, 1);
    } finally {
      apiClient.needs.accept = origAccept;
    }
  });

  test('ReporterReviewPanel routes directly to operational need workspace upon Accept Responsibility', async () => {
    const verifiedItem: NeedPoolItem = {
      ...BASE_NEED,
      id: 'need-rep-accept-1',
      verification_status: 'verified',
      occupancy_status: 'unclaimed',
      occupancy_label: 'Available — Verified',
      can_verify: false,
      can_accept_responsibility: true,
      can_release_to_pool: true,
    };

    const origAccept = apiClient.needs.accept;
    const pushedUrls: string[] = [];
    const callbackNavs: string[] = [];

    apiClient.needs.accept = async (needId) => ({
      ...verifiedItem,
      id: needId,
      occupancy_status: 'claimed',
      claimed_by_my_organization: true,
      can_accept_responsibility: false,
      can_review_collaborations: false,
      incoming_collaboration_requests: [],
    });

    try {
      render(
        <AppRouterContext.Provider
          value={{
            push: (url: string) => pushedUrls.push(url),
            replace: () => {},
            refresh: () => {},
            back: () => {},
            forward: () => {},
            prefetch: () => {},
          }}
        >
          <ReporterReviewPanel
            items={[verifiedItem]}
            loading={false}
            error={null}
            onRefresh={async () => {}}
            onActionSuccess={() => {}}
            onAcceptedNavigate={(needId) => callbackNavs.push(`/needs/${needId}`)}
          />
        </AppRouterContext.Provider>
      );

      fireEvent.click(screen.getByTestId('accept-need-btn-need-rep-accept-1'));
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.deepEqual(callbackNavs, ['/needs/need-rep-accept-1']);
      });
      assert.equal(pushedUrls.length, 0);
    } finally {
      apiClient.needs.accept = origAccept;
    }
  });

  test('NeedPoolPage is strictly Verified Needs Pool and Sidebar + route policy expose dedicated /needs/reporter-submissions', async () => {
    assert.equal(isWorkspaceRoute('/needs/reporter-submissions'), true);

    const mockSession: SessionMetadata = {
      session_id: 'sess-rep-1',
      user_id: 'user-rep-1',
      client_type: 'web',
      original_auth_method: 'password',
      assurance_level: 'aal1',
      mfa_verified: false,
      created_at: '2026-12-01T10:00:00Z',
      expires_at: '2026-12-08T10:00:00Z',
    };
    const mockOrg: Organization = {
      id: 'org-rep-1',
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
    };
    const mockDashboard: NgoDashboardResponse = {
      dashboard_mode: 'verified_operational',
      display_status: 'Approved',
      status_explanation: 'Verified and active.',
      user: {
        user_id: 'user-rep-1',
        full_name: 'Subhrangsu Das',
        email: 'owner@coastalrelief.org',
        phone: '+919830000001',
        account_status: 'active',
        roles: ['ngo_owner'],
      },
      organization: {
        id: 'org-rep-1',
        name: 'Coastal Relief Foundation',
        display_name: 'Coastal Relief',
        slug: 'coastal-relief',
        category: 'disaster_relief',
        registration_number: 'WB-2026-888',
        official_reference: 'UC-NGO-1',
        status: 'active',
        verification_status: 'verified',
        verified_at: '2026-12-01T10:00:00Z',
        created_at: '2026-11-28T10:00:00Z',
        updated_at: '2026-12-01T10:00:00Z',
      },
      application: null,
      progress: {
        profile_completed_fields: 10,
        profile_total_fields: 12,
        profile_completion_percent: 83,
        required_documents_uploaded: 3,
        required_documents_total: 3,
        total_documents_uploaded: 3,
        sections: [],
      },
      timeline: [],
      operational_summary: {
        is_operational_active: true,
        active_administrators_count: 1,
        active_owners_count: 1,
        active_members_count: 2,
        pending_invitations_count: 0,
        pending_membership_requests_count: 0,
        approved_membership_requests_count: 0,
        total_branches_count: 1,
        active_branches_count: 1,
        standby_branches_count: 0,
        need_pool_count: 2,
        active_needs_count: 1,
        pending_collaboration_requests_count: 0,
        has_headquarters: true,
        headquarters_city: 'Kolkata',
        branches: [],
        permitted_modules: [
          {
            key: 'overview',
            label: 'Overview',
            description: 'Overview',
            route: '/overview',
            enabled: true,
            locked_reason: null,
          },
          {
            key: 'need_pool',
            label: 'Need Pool',
            description: 'Need Pool',
            route: '/needs/pool',
            enabled: true,
            locked_reason: null,
          },
        ],
      },
      achievements: [],
      achievements_empty_message: null,
      recent_activity: [],
      notifications: [],
    };

    const pushedUrls: string[] = [];
    const origListPool = apiClient.needs.listPool;
    const origListReporter = apiClient.needs.listReporterSubmissions;
    const origAccept = apiClient.needs.accept;

    const capabilities = {
      can_view_needs: true,
      can_create_need: true,
      can_request_collaboration: true,
      can_update_collaboration: true,
      organization_id: 'org-rep-1',
      organization_name: 'Coastal Relief',
    };
    apiClient.needs.listPool = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 50,
      capabilities,
    });
    apiClient.needs.listReporterSubmissions = async () => ({
      items: [
        {
          ...BASE_NEED,
          id: 'need-rep-dedicated-1',
          verification_status: 'verified',
          occupancy_status: 'unclaimed',
          occupancy_label: 'Available — Verified',
          can_verify: false,
          can_accept_responsibility: true,
          can_release_to_pool: true,
        },
      ],
      total: 1,
      pending_verification_count: 0,
      verified_unclaimed_count: 1,
      skip: 0,
      limit: 50,
      capabilities,
    });
    apiClient.needs.accept = async (needId) => ({
      ...BASE_NEED,
      id: needId,
      verification_status: 'verified',
      occupancy_status: 'claimed',
      claimed_by_my_organization: true,
      can_verify: false,
      can_accept_responsibility: false,
      can_release_to_pool: true,
      can_review_collaborations: false,
      incoming_collaboration_requests: [],
    });

    const wrap = (pathname: string, ui: React.ReactNode) =>
      render(
        <AppRouterContext.Provider
          value={{
            push: (url: string) => pushedUrls.push(url),
            replace: () => {},
            refresh: () => {},
            back: () => {},
            forward: () => {},
            prefetch: () => {},
          }}
        >
          <PathnameContext.Provider value={pathname}>
            <SearchParamsContext.Provider value={new URLSearchParams()}>
              <LanguageProvider>
                <AuthContext.Provider
                  value={{
                    session: mockSession,
                    organization: mockOrg,
                    dashboard: mockDashboard,
                    isLoading: false,
                    error: null,
                    isAuthenticated: true,
                    isApprovedNgoUser: true,
                    refreshOrganization: async () => {},
                    refreshDashboard: async () => mockDashboard,
                    refreshSession: async () => ({
                      session: mockSession,
                      organization: mockOrg,
                      dashboard: mockDashboard,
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

    try {
      // 1. Sidebar exposes dedicated Reporter Submissions link alongside Verified Needs Pool
      const sidebarRender = wrap('/needs/pool', <Sidebar />);
      assert.ok(sidebarRender.container.querySelector('a[href="/needs/reporter-submissions"]'));
      assert.ok(sidebarRender.container.querySelector('a[href="/needs/pool"]'));
      sidebarRender.unmount();

      // 2. NeedPoolPage has NO reporter review tab and links to /needs/reporter-submissions
      const poolRender = wrap('/needs/pool', <NeedPoolPage />);
      await waitFor(() => {
        assert.ok(screen.getByTestId('need-pool-empty'));
      });
      assert.equal(screen.queryByTestId('tab-reporter-submissions'), null);
      assert.ok(poolRender.container.querySelector('a[href="/needs/reporter-submissions"]'));
      poolRender.unmount();

      // 3. Dedicated ReporterSubmissionsPage renders items and routes to /needs/<id> on accept
      wrap('/needs/reporter-submissions', <ReporterSubmissionsPage />);
      await waitFor(() => {
        assert.ok(screen.getByTestId('accept-need-btn-need-rep-dedicated-1'));
      });
      fireEvent.click(screen.getByTestId('accept-need-btn-need-rep-dedicated-1'));
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.deepEqual(pushedUrls, ['/needs/need-rep-dedicated-1']);
      });
    } finally {
      apiClient.needs.listPool = origListPool;
      apiClient.needs.listReporterSubmissions = origListReporter;
      apiClient.needs.accept = origAccept;
    }
  });

  test('Public brand lockup, slogan, and Android download page display latest release cleanly', async () => {
    assert.equal(UNITECARE_SLOGAN, 'Connecting Needs. United Care.');

    const origFetch = globalThis.fetch;
    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({
          tag_name: 'android-v1.0.1',
          name: 'UniteCare Field Android v1.0.1',
          published_at: '2026-12-08T19:00:00Z',
          html_url: 'https://github.com/UniteCare-Team/unitecare-releases/releases/tag/android-v1.0.1',
          draft: false,
          prerelease: false,
          assets: [
            {
              name: 'unitecare-android.apk',
              size: 40 * 1024 * 1024,
              browser_download_url:
                'https://github.com/UniteCare-Team/unitecare-releases/releases/download/android-v1.0.1/unitecare-android.apk',
            },
            {
              name: 'unitecare-android.apk.sha256',
              size: 86,
              browser_download_url:
                'https://github.com/UniteCare-Team/unitecare-releases/releases/download/android-v1.0.1/unitecare-android.apk.sha256',
            },
          ],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )) as typeof fetch;

    try {
      const { container } = render(
        <PathnameContext.Provider value="/download">
          <LanguageProvider>
            <PublicLayout>
              <AndroidDownloadPage />
            </PublicLayout>
          </LanguageProvider>
        </PathnameContext.Provider>
      );

      await waitFor(() => {
        assert.ok(screen.getByText('UniteCare Field v1.0.1'));
      });
      assert.ok(screen.getByText('android-v1.0.1'));
      assert.ok(screen.getAllByText('Connecting Needs. United Care.').length >= 1);
      assert.ok(container.querySelector('a[href="/download"]'));
      assert.ok(
        container.querySelector(
          'a[href="https://github.com/UniteCare-Team/unitecare-releases/releases/latest/download/unitecare-android.apk"]'
        )
      );
    } finally {
      globalThis.fetch = origFetch;
    }
  });
});
