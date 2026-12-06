import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import {
  ServiceUnavailableError,
  UniteCareApiClient,
  getSafeUserErrorMessage,
  type NgoDashboardResponse,
  type Organization,
  type SessionMetadata,
} from '@unitecare/api-client';

import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import { LanguageProvider } from '@/context/LanguageContext';
import LoginPage from '@/app/(auth)/login/page';
import OverviewPage from '@/app/(workspace)/overview/page';
import AchievementsPage from '@/app/(workspace)/achievements/page';
import WorkspaceLayout from '@/app/(workspace)/layout';
import ApplicationsListPage from '@/app/(applicant)/applications/page';
import { Step5ComplianceDocuments } from '@/components/onboarding/Step5ComplianceDocuments';

function createMockRouter() {
  const calls = { push: [] as string[], replace: [] as string[] };
  return {
    push: (u: string) => calls.push.push(u),
    replace: (u: string) => calls.replace.push(u),
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
    _calls: calls,
  };
}

function makeSession(): SessionMetadata {
  return {
    session_id: 'sess-master-001',
    user_id: 'user-master-001',
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: '2026-11-20T09:00:00Z',
    expires_at: '2026-11-25T09:00:00Z',
  };
}

function makeOrg(overrides: Partial<Organization> = {}): Organization {
  return {
    id: 'org-master-001',
    name: 'Kolkata Coastal Relief Foundation',
    display_name: 'Coastal Relief',
    slug: 'coastal-relief',
    category: 'disaster_relief',
    description: null,
    mission_statement: 'Rapid coastal relief and healthcare.',
    registration_number: 'WB-COAST-2026-001',
    tax_identifier: null,
    registration_date: '2022-05-01',
    status: 'active',
    verification_status: 'verified',
    verified_at: '2026-11-21T11:30:00Z',
    contact_email: 'hq@coastalrelief.org',
    contact_phone: '+91 98300 11111',
    website_url: 'https://coastalrelief.org',
    address_line1: '18 Strand Road',
    address_line2: null,
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    operating_areas: 'Kolkata, South 24 Parganas',
    jurisdiction: 'West Bengal / Kolkata',
    created_at: '2026-11-20T09:00:00Z',
    updated_at: '2026-11-21T11:30:00Z',
    capabilities: {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    },
    ...overrides,
  };
}

function makePendingDashboard(): NgoDashboardResponse {
  return {
    dashboard_mode: 'pending_onboarding',
    display_status: 'Submitted',
    status_explanation:
      'Your NGO application has been submitted and is queued for Platform Admin verification review.',
    user: {
      user_id: 'user-master-001',
      full_name: 'Anirban Sen',
      email: 'anirban@coastalrelief.org',
      phone: '+919830011111',
      account_status: 'active',
      roles: ['ngo_owner'],
    },
    organization: {
      id: 'org-master-001',
      name: 'Kolkata Coastal Relief Foundation',
      display_name: 'Coastal Relief',
      slug: 'coastal-relief',
      category: 'disaster_relief',
      registration_number: 'WB-COAST-2026-001',
      official_reference: 'UC-NGO-ORGMASTE',
      status: 'pending',
      verification_status: 'pending',
      verified_at: null,
      created_at: '2026-11-20T09:00:00Z',
      updated_at: '2026-11-20T10:00:00Z',
    },
    application: {
      id: 'app-master-001',
      applicant_user_id: 'user-master-001',
      organization_id: 'org-master-001',
      status: 'submitted',
      verification_status: 'pending',
      current_revision_number: 1,
      legal_name: 'Kolkata Coastal Relief Foundation',
      display_name: 'Coastal Relief',
      ngo_category: 'society',
      registration_number: 'WB-COAST-2026-001',
      official_email: 'hq@coastalrelief.org',
      official_phone: '+919830011111',
      address_line1: '18 Strand Road',
      city: 'Kolkata',
      district: 'Kolkata',
      state: 'West Bengal',
      postal_code: '700001',
      country: 'India',
      assistance_categories: ['disaster_relief'],
      areas_of_operation: ['Kolkata'],
      primary_representative_name: 'Anirban Sen',
      primary_representative_designation: 'Secretary',
      primary_representative_email: 'anirban@coastalrelief.org',
      primary_representative_phone: '+919830011111',
      created_at: '2026-11-20T09:00:00Z',
      updated_at: '2026-11-20T10:00:00Z',
      submitted_at: '2026-11-20T10:00:00Z',
      documents: [
        {
          id: 'doc-1',
          application_id: 'app-master-001',
          document_type: 'registration_certificate',
          file_name: 'reg_cert.pdf',
          file_size_bytes: 12000,
          mime_type: 'application/pdf',
          checksum_sha256: 'abc123',
          scan_status: 'clean',
          verification_status: 'pending',
          created_at: '2026-11-20T09:30:00Z',
        },
      ],
      revisions: [],
      reviews: [],
      correction_requests: [],
      duplicate_candidates: [],
    },
    progress: {
      profile_completed_fields: 15,
      profile_total_fields: 16,
      profile_completion_percent: 94,
      required_documents_uploaded: 3,
      required_documents_total: 4,
      total_documents_uploaded: 3,
      sections: [
        {
          key: 'compliance_documents',
          label: 'Compliance Documents',
          status: 'in_progress',
          detail: '3 of 4 required documents uploaded (3 total)',
        },
      ],
    },
    timeline: [
      {
        id: 'ev-1',
        event_type: 'application_created',
        title: 'NGO Application Created',
        description: 'Registration initialized.',
        status: 'completed',
        occurred_at: '2026-11-20T09:00:00Z',
        actor_label: 'Anirban Sen',
      },
      {
        id: 'ev-2',
        event_type: 'awaiting_review',
        title: 'Awaiting Platform Admin Review',
        description: 'Queued for compliance verification.',
        status: 'current',
        occurred_at: null,
      },
    ],
    operational_summary: {
      is_operational_active: false,
      active_administrators_count: 1,
      active_owners_count: 1,
      active_members_count: 1,
      pending_invitations_count: 0,
      pending_membership_requests_count: 0,
      approved_membership_requests_count: 0,
      total_branches_count: 0,
      active_branches_count: 0,
      has_headquarters: false,
      headquarters_city: null,
      branches: [],
      permitted_modules: [
        {
          key: 'branches',
          label: 'Branches & Operations',
          description: 'Manage branches.',
          route: '/branches',
          enabled: false,
          locked_reason: 'Unlocks automatically once Platform Admin verifies and activates your NGO.',
        },
      ],
    },
    achievements: [],
    achievements_empty_message: 'Verified achievements unlock after approval.',
    recent_activity: [],
    notifications: [],
  };
}

function makeVerifiedDashboard(): NgoDashboardResponse {
  return {
    dashboard_mode: 'verified_operational',
    display_status: 'Approved',
    status_explanation: 'Your NGO is verified and active on UniteCare.',
    user: {
      user_id: 'user-master-001',
      full_name: 'Anirban Sen',
      email: 'anirban@coastalrelief.org',
      phone: '+919830011111',
      account_status: 'active',
      roles: ['ngo_owner'],
    },
    organization: {
      id: 'org-master-001',
      name: 'Kolkata Coastal Relief Foundation',
      display_name: 'Coastal Relief',
      slug: 'coastal-relief',
      category: 'disaster_relief',
      registration_number: 'WB-COAST-2026-001',
      official_reference: 'UC-NGO-ORGMASTE',
      status: 'active',
      verification_status: 'verified',
      verified_at: '2026-11-21T11:30:00Z',
      created_at: '2026-11-20T09:00:00Z',
      updated_at: '2026-11-21T11:30:00Z',
    },
    application: null,
    progress: {
      profile_completed_fields: 16,
      profile_total_fields: 16,
      profile_completion_percent: 100,
      required_documents_uploaded: 4,
      required_documents_total: 4,
      total_documents_uploaded: 4,
      sections: [],
    },
    timeline: [],
    operational_summary: {
      is_operational_active: true,
      active_administrators_count: 1,
      active_owners_count: 1,
      active_members_count: 2,
      pending_invitations_count: 0,
      pending_membership_requests_count: 3,
      approved_membership_requests_count: 1,
      total_branches_count: 1,
      active_branches_count: 1,
      has_headquarters: true,
      headquarters_city: 'Kolkata',
      branches: [
        {
          id: 'br-hq',
          name: 'Coastal Relief Headquarters',
          branch_code: 'HQ',
          is_headquarters: true,
          operational_status: 'active',
          city: 'Kolkata',
          state_province: 'West Bengal',
        },
      ],
      permitted_modules: [
        {
          key: 'branches',
          label: 'Branches & Operations',
          description: 'Manage branches.',
          route: '/branches',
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
        achieved_at: '2026-11-21T11:30:00Z',
        source_record_type: 'organization',
        source_record_id: 'org-master-001',
        metric_value: 'Verified',
      },
      {
        key: 'headquarters_established',
        title: 'Headquarters Operations Activated',
        description: 'Established primary headquarters in Kolkata.',
        category: 'infrastructure',
        achieved_at: '2026-11-21T11:30:00Z',
        source_record_type: 'organization_branch',
        source_record_id: 'br-hq',
        metric_value: 'HQ',
      },
    ],
    achievements_empty_message: null,
    recent_activity: [
      {
        id: 'act-1',
        event_type: 'onboarding.application_approved',
        title: 'Application Approved & Verified',
        description: 'Verified by Platform Admin.',
        occurred_at: '2026-11-21T11:30:00Z',
      },
    ],
    notifications: [
      {
        id: 'notif-1',
        severity: 'info',
        title: 'Pending Membership Requests',
        message: 'You have 3 pending membership request(s).',
        action_label: 'Review Requests',
        action_route: '/membership-requests',
      },
    ],
  };
}

describe('Master NGO Portal: Auth, Storage Recovery, Pending & Verified Individual Dashboards', () => {
  let origLogin: typeof apiClient.auth.login;
  let origGetOrgDash: typeof apiClient.getOrganizationDashboard;

  beforeEach(() => {
    origLogin = apiClient.auth.login;
    origGetOrgDash = apiClient.getOrganizationDashboard;
  });

  afterEach(() => {
    cleanup();
    apiClient.auth.login = origLogin;
    apiClient.getOrganizationDashboard = origGetOrgDash;
  });

  test('1. Login validation rejects missing credentials and displays clear failure on 401', async () => {
    const router = createMockRouter();
    apiClient.auth.login = async () => {
      const err: any = new Error('Invalid email or password.');
      err.status = 401;
      throw err;
    };

    render(
      <AppRouterContext.Provider value={router as any}>
        <PathnameContext.Provider value="/login">
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <LanguageProvider>
              <AuthContext.Provider
                value={{
                  session: null,
                  organization: null,
                  isLoading: false,
                  error: null,
                  isAuthenticated: false,
                  refreshOrganization: async () => {},
                  refreshSession: async () => {},
                  logout: async () => {},
                }}
              >
                <LoginPage />
              </AuthContext.Provider>
            </LanguageProvider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    );

    // Empty submission triggers validation
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));
    await waitFor(() => {
      assert.ok(screen.getByRole('alert'));
    });

    // Invalid credentials show clean 401 message
    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: 'wrong@example.org' },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: 'BadPass#123' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Sign In/i }));

    await waitFor(() => {
      assert.match(
        screen.getByRole('alert').textContent || '',
        /Invalid email address or password/i
      );
    });
  });

  test('2. Pending NGO dashboard renders real status, 3 of 4 doc progress, timeline & locked operational notice', async () => {
    const pendingDash = makePendingDashboard();
    const origListApps = UniteCareApiClient.prototype.listMyApplications;
    const origListMem = UniteCareApiClient.prototype.listMyMembershipRequests;
    const origGetDash = UniteCareApiClient.prototype.getMyNgoDashboard;

    UniteCareApiClient.prototype.listMyApplications = async () => [pendingDash.application!];
    UniteCareApiClient.prototype.listMyMembershipRequests = async () => ({ items: [], total: 0 });
    UniteCareApiClient.prototype.getMyNgoDashboard = async () => pendingDash;

    try {
      render(
        <LanguageProvider>
          <ApplicationsListPage />
        </LanguageProvider>
      );

      await waitFor(() => {
        assert.ok(screen.getByTestId('individual-ngo-dashboard'));
        assert.equal(screen.getByTestId('ngo-dashboard-display-status').textContent, 'Submitted');
        assert.match(
          screen.getByTestId('progress-docs-count').textContent || '',
          /3 of 4 required documents uploaded/i
        );
        assert.ok(screen.getByTestId('pending-operational-lock-notice'));
      });

      // Switch to Timeline tab and verify real persisted chronological events
      fireEvent.click(screen.getByRole('button', { name: /Timeline \(2\)/i }));
      await waitFor(() => {
        assert.ok(screen.getByTestId('application-timeline'));
        assert.ok(screen.getByText('NGO Application Created'));
        assert.ok(screen.getByText('Awaiting Platform Admin Review'));
      });
    } finally {
      UniteCareApiClient.prototype.listMyApplications = origListApps;
      UniteCareApiClient.prototype.listMyMembershipRequests = origListMem;
      UniteCareApiClient.prototype.getMyNgoDashboard = origGetDash;
    }
  });

  test('3. Verified NGO dashboard displays real DB counts (zero fake 4/2), verified date, and dedicated Achievements page renders factual milestones', async () => {
    const verifiedDash = makeVerifiedDashboard();
    apiClient.getOrganizationDashboard = async () => verifiedDash;

    render(
      <LanguageProvider>
        <AuthContext.Provider
          value={{
            session: makeSession(),
            organization: makeOrg(),
            dashboard: verifiedDash,
            isLoading: false,
            error: null,
            isAuthenticated: true,
            isApprovedNgoUser: true,
            refreshOrganization: async () => {},
            refreshSession: async () => {},
            logout: async () => {},
          }}
        >
          <OverviewPage />
        </AuthContext.Provider>
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('verified-org-badge'));
      assert.ok(screen.getByTestId('verified-date-badge'));
      // Real DB counts (1 admin, 3 pending requests = 3 join + 0 invitations)
      assert.equal(screen.getByTestId('metric-active-admins').textContent, '1');
      assert.equal(screen.getByTestId('metric-pending-invitations').textContent, '3');
      // Removed overview sections are no longer rendered on /overview
      assert.equal(screen.queryByTestId('overview-achievements-summary'), null);
      assert.equal(screen.queryByTestId('metric-profile-completion'), null);
      assert.equal(screen.queryByText(/Permitted Operational Modules/i), null);
    });

    cleanup();

    render(
      <LanguageProvider>
        <AuthContext.Provider
          value={{
            session: makeSession(),
            organization: makeOrg(),
            dashboard: verifiedDash,
            isLoading: false,
            error: null,
            isAuthenticated: true,
            isApprovedNgoUser: true,
            refreshOrganization: async () => {},
            refreshSession: async () => {},
            logout: async () => {},
          }}
        >
          <AchievementsPage />
        </AuthContext.Provider>
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('achievement-card-ngo_verified'));
      assert.ok(screen.getByTestId('achievement-card-headquarters_established'));
    });
  });

  test('4. Step 5 compliance upload handles storage failure honestly and recovers via Retry Upload', async () => {
    let attempts = 0;
    let uploadedItems: Array<{ id: string; name: string; type: string; size: number }> = [];

    const TestHarness = () => {
      const [docs, setDocs] = React.useState(uploadedItems);
      return (
        <LanguageProvider>
          <Step5ComplianceDocuments
            documents={docs}
            onUpload={async (type, file) => {
              attempts += 1;
              if (attempts === 1) {
                throw new ServiceUnavailableError(
                  503,
                  'Document storage service is temporarily unavailable. Please try again shortly.',
                  { kind: 'structured_service_unavailable' },
                  'DOCUMENT_STORAGE_UNAVAILABLE'
                );
              }
              const next = [{ id: 'doc-real-1', name: file.name, type, size: file.size }];
              uploadedItems = next;
              setDocs(next);
            }}
            onDelete={async () => {}}
            errors={{}}
          />
        </LanguageProvider>
      );
    };

    render(<TestHarness />);

    const input = document.getElementById('file-input-registration_certificate') as HTMLInputElement;
    assert.ok(input);

    const file = new window.File(['%PDF-1.4 sample'], 'reg_cert.pdf', {
      type: 'application/pdf',
    });
    fireEvent.change(input, { target: { files: [file] } });

    // Failure must NOT mark document attached, and must show Retry Upload button
    await waitFor(() => {
      assert.ok(screen.getByRole('alert'));
      assert.match(screen.getByRole('alert').textContent || '', /temporarily unavailable/i);
      assert.ok(screen.getByRole('button', { name: /Retry Upload/i }));
      assert.ok(screen.getByText(/0 of 4 Mandatory Attached/i));
    });

    // Clicking Retry Upload recovers safely
    fireEvent.click(screen.getByRole('button', { name: /Retry Upload/i }));
    await waitFor(() => {
      assert.ok(screen.getByText(/1 of 4 Mandatory Attached/i));
      assert.ok(screen.getByText('reg_cert.pdf'));
    });
  });

  test('5. Responsive mobile navigation drawer opens and closes cleanly on WorkspaceLayout', async () => {
    const router = createMockRouter();
    render(
      <AppRouterContext.Provider value={router as any}>
        <PathnameContext.Provider value="/overview">
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <AuthContext.Provider
              value={{
                session: makeSession(),
                organization: makeOrg(),
                dashboard: makeVerifiedDashboard(),
                isLoading: false,
                error: null,
                isAuthenticated: true,
                isApprovedNgoUser: true,
                refreshOrganization: async () => {},
                refreshSession: async () => {},
                logout: async () => {},
              }}
            >
              <WorkspaceLayout>
                <div>Workspace Body</div>
              </WorkspaceLayout>
            </AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    );

    const openBtn = screen.getByRole('button', { name: /Open navigation menu/i });
    fireEvent.click(openBtn);

    await waitFor(() => {
      assert.ok(screen.getByRole('dialog', { name: /NGO Navigation Menu/i }));
    });

    const closeBtn = screen.getByRole('button', { name: /Close navigation menu/i });
    fireEvent.click(closeBtn);

    await waitFor(() => {
      assert.equal(screen.queryByRole('dialog', { name: /NGO Navigation Menu/i }), null);
    });
  });

  test('6. Distinct structured storage errors preserve safe diagnostic messages without masking as generic outage', () => {
    const cases: Array<[string, string]> = [
      [
        'DOCUMENT_STORAGE_BUCKET_NOT_FOUND',
        'The configured private document storage bucket could not be found. Please contact a UniteCare administrator.',
      ],
      [
        'DOCUMENT_STORAGE_AUTH_ERROR',
        'Document storage credentials could not be authenticated by the server. Please contact a UniteCare administrator.',
      ],
      [
        'DOCUMENT_STORAGE_PERMISSION_DENIED',
        'Document storage rejected access permissions for the private bucket. Please contact a UniteCare administrator.',
      ],
      [
        'DOCUMENT_STORAGE_MISCONFIGURED',
        'Document storage is not properly configured on the server. Please contact a UniteCare administrator.',
      ],
      [
        'DOCUMENT_METADATA_PERSISTENCE_FAILED',
        'Document metadata could not be saved. Any uploaded file was rolled back safely; please try again.',
      ],
    ];

    for (const [code, detail] of cases) {
      const err = new ServiceUnavailableError(503, detail, { errorCode: code }, code as any);
      assert.equal(getSafeUserErrorMessage(err), detail);
    }
  });
});
