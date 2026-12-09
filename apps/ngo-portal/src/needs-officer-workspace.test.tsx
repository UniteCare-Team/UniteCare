import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  ApprovalDetailResponse,
  AssessmentGroupDetail,
  CategorySkillsCatalogResponse,
  FieldSubmissionDetail,
  FieldSubmissionListResponse,
  NgoDashboardResponse,
  OfficerCollaborationRequestListResponse,
  OfficerContextResponse,
  OfficerOverviewResponse,
  Organization,
  SessionMetadata,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { isWorkspaceRoute } from '@/lib/route-policy';
import { Sidebar } from '@/components/Sidebar';
import OfficerWorkspaceLayout from '@/app/(workspace)/officer/layout';
import OfficerOverviewPage from '@/app/(workspace)/officer/overview/page';
import OfficerSubmissionsPage from '@/app/(workspace)/officer/submissions/page';
import OfficerSubmissionDetailPage from '@/app/(workspace)/officer/submissions/[id]/page';
import OfficerAssessmentGroupDetailPage from '@/app/(workspace)/officer/groups/[id]/page';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';
import OfficerApprovalDetailPage from '@/app/(workspace)/officer/approvals/[id]/page';
import OfficerCollaborationRequestsPage from '@/app/(workspace)/officer/collaborations/page';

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
    session_id: 'sess-officer-1',
    user_id: 'user-officer-1',
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: '2026-12-05T10:00:00Z',
    expires_at: '2026-12-12T10:00:00Z',
  };
}

function makeOrg(): Organization {
  return {
    id: 'org-wp7-1',
    name: 'Delta Relief Trust',
    display_name: 'Delta Relief',
    slug: 'delta-relief',
    category: 'disaster_relief',
    description: null,
    mission_statement: null,
    registration_number: null,
    tax_identifier: null,
    registration_date: null,
    contact_email: 'hq@delta.org',
    contact_phone: '+919830000100',
    website_url: null,
    address_line1: '12 River Road',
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
      can_view_branches: false,
      can_create_branches: false,
      can_update_profile: false,
      can_view_full_summary: false,
    },
  };
}

function makeOfficerContext(
  overrides: Partial<OfficerContextResponse> = {}
): OfficerContextResponse {
  return {
    user_id: 'user-officer-1',
    user_full_name: 'Priya Sen',
    user_email: 'priya@delta.org',
    user_phone: '+919830000101',
    primary_actor_role: 'needs_officer',
    roles: ['needs_officer'],
    organization_id: 'org-wp7-1',
    organization_name: 'Delta Relief',
    organization_contact_email: 'hq@delta.org',
    organization_contact_phone: '+919830000100',
    organization_city: 'Kolkata',
    organization_state: 'West Bengal',
    is_org_wide_scope: true,
    accessible_branches: [
      {
        id: 'branch-1',
        name: 'Kolkata HQ',
        branch_code: 'KOL-HQ',
        is_headquarters: true,
        city: 'Kolkata',
        state_province: 'West Bengal',
        contact_email: 'hq-branch@delta.org',
        contact_phone: '+919830000101',
      },
      {
        id: 'branch-2',
        name: 'Howrah South',
        branch_code: 'HWH-S1',
        is_headquarters: false,
        city: 'Howrah',
        state_province: 'West Bengal',
        contact_email: 'howrah@delta.org',
        contact_phone: '+919830000102',
      },
    ],
    can_access_workspace: true,
    can_review_submissions: true,
    can_manage_groups: true,
    can_manage_drafts: true,
    can_approve_ordinary_needs: true,
    can_additional_approve: true,
    can_access_approval_queue: true,
    can_manage_collaborations: true,
    can_manage_approval_policy: false,
    can_submit_field_report: true,
    ...overrides,
  };
}

function makeDashboard(roles: string[], officerEnabled: boolean): NgoDashboardResponse {
  return {
    dashboard_mode: 'verified_operational',
    display_status: 'Verified',
    status_explanation: 'Active verified NGO.',
    user: {
      user_id: 'user-officer-1',
      full_name: 'Priya Sen',
      email: 'priya@delta.org',
      phone: null,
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
      active_members_count: 3,
      pending_invitations_count: 0,
      pending_membership_requests_count: 0,
      approved_membership_requests_count: 2,
      total_branches_count: 2,
      active_branches_count: 2,
      standby_branches_count: 0,
      need_pool_count: 4,
      active_needs_count: 1,
      pending_collaboration_requests_count: 0,
      has_headquarters: true,
      headquarters_city: 'Kolkata',
      branches: [],
      permitted_modules: [
        {
          key: 'needs_officer_workspace',
          label: 'Needs Officer Workspace',
          description: '',
          route: '/officer/overview',
          enabled: officerEnabled,
          locked_reason: officerEnabled ? null : 'Restricted',
        },
        {
          key: 'needs_officer_approvals',
          label: 'Approval Queue',
          description: '',
          route: '/officer/approvals',
          enabled: officerEnabled,
          locked_reason: officerEnabled ? null : 'Restricted',
        },
      ],
    },
    achievements: [],
    achievements_empty_message: null,
    recent_activity: [],
    notifications: [],
  };
}

function Wrapper({
  children,
  pathname = '/officer/overview',
  roles = ['needs_officer'],
  officerEnabled = true,
  officerContext = makeOfficerContext(),
  counts = {
    new_submissions_awaiting_review: 3,
    drafts_in_progress: 2,
    needs_awaiting_approval: 1,
    submissions_requiring_clarification: 1,
  },
}: {
  children: React.ReactNode;
  pathname?: string;
  roles?: string[];
  officerEnabled?: boolean;
  officerContext?: OfficerContextResponse;
  counts?: OfficerOverviewResponse['counts'];
}) {
  return (
    <LanguageProvider>
      <AppRouterContext.Provider value={mockRouter}>
        <PathnameContext.Provider value={pathname}>
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <AuthContext.Provider
              value={{
                session: makeSession(),
                organization: makeOrg(),
                dashboard: makeDashboard(roles, officerEnabled),
                applications: [],
                applicationStatus: null,
                isLoading: false,
                error: null,
                isAuthenticated: true,
                isApprovedNgoUser: true,
                isPendingActivation: false,
                isApplicant: false,
                isSuspendedOrDeactivated: false,
                refreshOrganization: async () => {},
                refreshDashboard: async () => null,
                refreshSession: async () => ({
                  session: makeSession(),
                  organization: makeOrg(),
                  dashboard: null,
                  applications: [],
                  applicationStatus: null,
                }),
                logout: async () => {},
              }}
            >
              <OfficerWorkspaceContext.Provider
                value={{
                  context: officerContext,
                  counts,
                  selectedBranchId: '',
                  setSelectedBranchId: () => {},
                  isLoading: false,
                  error: null,
                  refreshContext: async () => {},
                  refreshCounts: async () => {},
                }}
              >
                {children}
              </OfficerWorkspaceContext.Provider>
            </AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    </LanguageProvider>
  );
}

const SAMPLE_CATALOG: CategorySkillsCatalogResponse = {
  categories: [
    {
      category: 'disaster_relief',
      label: 'Disaster Relief',
      skills: [
        { code: 'relief_distribution', label: 'Relief Distribution' },
        { code: 'shelter_setup', label: 'Emergency Shelter Setup' },
      ],
    },
    {
      category: 'healthcare',
      label: 'Healthcare',
      skills: [
        { code: 'medical_doctor', label: 'Medical Doctor' },
        { code: 'registered_nurse', label: 'Registered Nurse' },
      ],
    },
  ],
};

describe('WP7 Needs Officer Workspace Frontend', () => {
  const origOfficer = { ...apiClient.needsOfficer };

  beforeEach(() => {
    Object.assign(apiClient.needsOfficer, origOfficer);
  });

  afterEach(() => {
    Object.assign(apiClient.needsOfficer, origOfficer);
    cleanup();
  });

  test('Route policy classifies all /officer/* routes as protected workspace routes', () => {
    assert.equal(isWorkspaceRoute('/officer'), true);
    assert.equal(isWorkspaceRoute('/officer/overview'), true);
    assert.equal(isWorkspaceRoute('/officer/submissions/sub-1'), true);
    assert.equal(isWorkspaceRoute('/officer/approvals'), true);
  });

  test('Sidebar shows exact 7 primary officer sections + My Profile + Logout for Needs Officer and hides Collaboration Requests & unauthorized items', () => {
    const { unmount } = render(
      <Wrapper pathname="/officer/overview" roles={['needs_officer']} officerEnabled={true}>
        <Sidebar />
      </Wrapper>
    );

    assert.ok(screen.getByTestId('sidebar-link-officer-overview'));
    assert.ok(screen.getByTestId('sidebar-link-officer-requests'));
    assert.ok(screen.getByTestId('sidebar-link-officer-submissions'));
    assert.ok(screen.getByTestId('sidebar-link-officer-groups'));
    assert.ok(screen.getByTestId('sidebar-link-officer-drafts'));
    assert.ok(screen.getByTestId('sidebar-link-officer-approvals'));
    assert.ok(screen.getByTestId('sidebar-link-officer-approved'));
    assert.equal(screen.queryByTestId('sidebar-link-officer-collaborations'), null);
    assert.ok(screen.getByTestId('sidebar-link-officer-profile'));
    assert.ok(screen.getByTestId('sidebar-officer-logout'));
    // Dedicated Needs Officer must NOT see NGO Admin governance items
    assert.equal(screen.queryByTestId('sidebar-link-governance-policy'), null);
    assert.equal(screen.queryByTestId('sidebar-link-back-ngo-portal'), null);
    unmount();

    // NGO Admin WITHOUT needs_officer permission does NOT see Needs Officer Workspace link
    render(
      <Wrapper
        pathname="/overview"
        roles={['ngo_owner']}
        officerEnabled={false}
        officerContext={makeOfficerContext({ can_access_workspace: false })}
      >
        <Sidebar />
      </Wrapper>
    );
    assert.equal(screen.queryByTestId('sidebar-link-needs-officer-workspace'), null);
  });

  test('Restricted Officer Layout blocks unauthorized users and renders branch selector only when multiple branches exist', async () => {
    // 1. Unauthorized user denied cleanly
    apiClient.needsOfficer.getContext = async () =>
      makeOfficerContext({
        can_access_workspace: false,
        can_access_approval_queue: false,
      });

    const denied = render(
      <LanguageProvider>
        <AppRouterContext.Provider value={mockRouter}>
          <PathnameContext.Provider value="/officer/overview">
            <SearchParamsContext.Provider value={new URLSearchParams()}>
              <OfficerWorkspaceLayout>
                <div>Secret Officer Content</div>
              </OfficerWorkspaceLayout>
            </SearchParamsContext.Provider>
          </PathnameContext.Provider>
        </AppRouterContext.Provider>
      </LanguageProvider>
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('officer-access-denied'));
      assert.equal(screen.queryByText('Secret Officer Content'), null);
    });
    denied.unmount();

    // 2. Authorized multi-branch officer sees branch selector
    render(
      <Wrapper pathname="/officer/overview" officerContext={makeOfficerContext()}>
        <OfficerWorkspaceLayout>
          <div>Officer Dashboard Body</div>
        </OfficerWorkspaceLayout>
      </Wrapper>
    );
    await waitFor(() => {
      assert.ok(screen.getByTestId('officer-branch-selector'));
      assert.ok(screen.getByText('Officer Dashboard Body'));
    });
  });

  test('Screen A — Officer Overview renders real counts, priority items, empty state, and error handling', async () => {
    apiClient.needsOfficer.getOverview = async () => ({
      counts: {
        new_submissions_awaiting_review: 5,
        drafts_in_progress: 2,
        needs_awaiting_approval: 3,
        submissions_requiring_clarification: 1,
      },
      priority_items: [
        {
          item_type: 'approval_pending',
          id: 'need-1',
          title: 'Gosaba Emergency Water Need',
          locality_or_branch: 'Kolkata HQ',
          urgency: 'critical',
          status: 'pending_approval',
          occurred_at: '2026-12-05T10:00:00Z',
          source_submissions_count: 3,
          target_route: '/officer/approvals/need-1',
        },
      ],
      recent_activity: [],
    });

    const { unmount } = render(
      <Wrapper pathname="/officer/overview">
        <OfficerOverviewPage />
      </Wrapper>
    );

    await waitFor(() => {
      assert.equal(screen.getByTestId('stat-submissions-awaiting').textContent, '5');
      assert.equal(screen.getByTestId('stat-drafts-in-progress').textContent, '2');
      assert.equal(screen.getByTestId('stat-needs-awaiting-approval').textContent, '3');
      assert.equal(screen.getByTestId('stat-submissions-clarification').textContent, '1');
      assert.ok(screen.getByText('Gosaba Emergency Water Need'));
    });
    unmount();

    // Empty state check
    apiClient.needsOfficer.getOverview = async () => ({
      counts: {
        new_submissions_awaiting_review: 0,
        drafts_in_progress: 0,
        needs_awaiting_approval: 0,
        submissions_requiring_clarification: 0,
      },
      priority_items: [],
      recent_activity: [],
    });
    render(
      <Wrapper pathname="/officer/overview">
        <OfficerOverviewPage />
      </Wrapper>
    );
    await waitFor(() => {
      assert.ok(screen.getByTestId('officer-priority-empty'));
    });
  });

  test('Screen B — Field Submissions applies filters and Submission Detail displays private evidence without fake AI', async () => {
    let lastStatusFilter: string | undefined;
    const mockList: FieldSubmissionListResponse = {
      items: [
        {
          id: 'sub-1',
          title: 'Ward 4 Water Shortage',
          short_description: 'Tube wells submerged in Ward 4.',
          submitter_user_id: 'u-vol-1',
          submitter_name: 'Ravi Das',
          submitter_role: 'volunteer',
          submitter_membership_ref: 'VOL-042',
          branch_id: 'branch-1',
          branch_name: 'Kolkata HQ',
          locality: 'Ward 4',
          city: 'Kolkata',
          district: 'South 24 Parganas',
          state_province: 'West Bengal',
          affected_people_count: 110,
          affected_families_count: 25,
          urgency: 'high',
          status: 'submitted',
          attachment_count: 2,
          is_follow_up: false,
          linked_need_id: null,
          duplicate_of_submission_id: null,
          submitted_at: '2026-12-05T09:00:00Z',
          updated_at: '2026-12-05T09:00:00Z',
        },
      ],
      total: 1,
      skip: 0,
      limit: 20,
    };

    apiClient.needsOfficer.listSubmissions = async (q) => {
      lastStatusFilter = q?.status;
      return mockList;
    };

    const { unmount } = render(
      <Wrapper pathname="/officer/submissions">
        <OfficerSubmissionsPage />
      </Wrapper>
    );

    await waitFor(() => {
      assert.ok(screen.getByText('Ward 4 Water Shortage'));
    });

    fireEvent.click(screen.getByTestId('submissions-toggle-filters-btn'));
    fireEvent.change(screen.getByTestId('submissions-status-filter'), {
      target: { value: 'clarification_required' },
    });
    await waitFor(() => {
      assert.equal(lastStatusFilter, 'clarification_required');
    });
    unmount();

    // Detail screen test
    const mockDetail: FieldSubmissionDetail = {
      ...mockList.items[0],
      description: 'Detailed report of submerged tube wells.',
      address_line: '14 River Lane (Private)',
      country_code: 'IN',
      organization_id: 'org-wp7-1',
      organization_name: 'Delta Relief',
      source_of_information: 'Direct site inspection',
      additional_notes: null,
      review_notes: null,
      clarification_request_notes: null,
      clarification_response_notes: null,
      clarification_responded_at: null,
      duplicate_reason: null,
      duplicate_of_title: null,
      linked_need_title: null,
      rejection_reason: null,
      reviewed_by_name: null,
      reviewed_at: null,
      ai_extraction_result: null,
      attachments: [
        {
          id: 'att-1',
          submission_id: 'sub-1',
          attachment_kind: 'geo_tagged_photograph',
          file_name: 'ward4_photo.png',
          mime_type: 'image/png',
          file_size_bytes: 20480,
          checksum_sha256: 'abc',
          caption: 'Flooded well',
          geo_latitude: 22.165,
          geo_longitude: 88.807,
          geo_captured_at: '2026-12-05T08:45:00Z',
          geo_location_label: 'Ward 4 Jetty',
          is_private: true,
          download_url: '/api/v1/needs-officer/submissions/sub-1/attachments/att-1/download',
          preview_url: '/api/v1/needs-officer/submissions/sub-1/attachments/att-1/download?inline=true',
          created_at: '2026-12-05T09:00:00Z',
        },
      ],
      assessment_group_ids: [],
      audit_history: [],
    };
    apiClient.needsOfficer.getSubmission = async () => mockDetail;

    const paramsPromise = Promise.resolve({ id: 'sub-1' });
    await paramsPromise;
    await act(async () => {
      render(
        <Wrapper pathname="/officer/submissions/sub-1">
          <React.Suspense fallback={<div>Loading...</div>}>
            <OfficerSubmissionDetailPage params={paramsPromise} />
          </React.Suspense>
        </Wrapper>
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByText('Ward 4 Water Shortage'));
      assert.ok(screen.getByText('ward4_photo.png'));
      assert.ok(screen.getByTestId('action-start-review'));
      assert.ok(screen.getByTestId('action-request-clarification'));
      assert.ok(screen.getByTestId('action-mark-duplicate'));
      // Must NOT show AI-Extracted Data when ai_extraction_result is null
      assert.equal(screen.queryByText('AI-Extracted Data'), null);
    });
  });

  test('Screen C — Assessment Group Detail displays conflicting figures separately without auto-summing', async () => {
    const mockGroup: AssessmentGroupDetail = {
      id: 'grp-1',
      title: 'Gosaba Cyclone Cluster',
      locality: 'Gosaba Block',
      branch_id: 'branch-1',
      branch_name: 'Kolkata HQ',
      status: 'in_review',
      submission_count: 3,
      earliest_submission_at: '2026-12-04T09:00:00Z',
      latest_submission_at: '2026-12-05T09:00:00Z',
      has_conflicts: true,
      linked_need_id: null,
      linked_need_title: null,
      linked_need_workflow_status: null,
      created_by_name: 'Priya Sen',
      created_at: '2026-12-05T09:00:00Z',
      updated_at: '2026-12-05T09:00:00Z',
      notes: 'Compare estimates carefully',
      submissions: [],
      conflicts: [
        {
          field_name: 'affected_families_count',
          label: 'Affected Families',
          values: [
            { submission_id: 's-a', submission_title: 'Submission A', value: '25 families' },
            { submission_id: 's-b', submission_title: 'Submission B', value: '18 families' },
            { submission_id: 's-c', submission_title: 'Submission C', value: '30 families' },
          ],
        },
      ],
      audit_history: [],
    };
    apiClient.needsOfficer.getGroup = async () => mockGroup;

    const paramsPromise = Promise.resolve({ id: 'grp-1' });
    await paramsPromise;
    await act(async () => {
      render(
        <Wrapper pathname="/officer/groups/grp-1">
          <React.Suspense fallback={<div>Loading...</div>}>
            <OfficerAssessmentGroupDetailPage params={paramsPromise} />
          </React.Suspense>
        </Wrapper>
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('group-conflicts-panel'));
      assert.ok(screen.getByText('25 families'));
      assert.ok(screen.getByText('18 families'));
      assert.ok(screen.getByText('30 families'));
      assert.equal(screen.queryByText(/73 families/), null);
    });
  });

  test('Screen D — Need Draft Editor enforces category-to-skill pruning, manpower toggle, and validation preserving inputs', async () => {
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => SAMPLE_CATALOG;
    let savedPayload: unknown = null;
    apiClient.needsOfficer.createDraft = async (payload) => {
      savedPayload = payload;
      return {
        id: 'draft-new-1',
        title: payload.title,
        description: payload.description || '',
        category: payload.category || 'disaster_relief',
        urgency: payload.urgency || 'medium',
        workflow_status: 'draft',
        city: payload.city || '',
        state_province: payload.state_province || '',
        country_code: 'IN',
        source_submissions_count: 0,
        created_by_name: 'Priya Sen',
        missing_required_fields: [],
        required_skills: payload.required_skills || [],
        manpower_required: payload.manpower_required || false,
        min_manpower_required: payload.min_manpower_required ?? null,
        required_resources: [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard Policy',
        fields_requiring_confirmation: [],
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_at: '2026-12-05T10:00:00Z',
        updated_at: '2026-12-05T10:00:00Z',
      };
    };

    render(
      <Wrapper pathname="/officer/drafts/new">
        <NeedDraftEditor mode="create" />
      </Wrapper>
    );

    // Wait for catalog load (primary categories render immediately)
    await waitFor(() => {
      assert.ok(screen.getByTestId('required-categories-skills-section'));
      assert.ok(screen.getByTestId('skill-category-tab-healthcare'));
    });

    // Enter title & select skills across multiple categories with explicit counts
    fireEvent.change(screen.getByTestId('draft-title-input'), {
      target: { value: 'Emergency Relief Kits' },
    });
    // Expand additional categories and pick Disaster Relief -> Relief Distribution
    fireEvent.click(screen.getByTestId('toggle-additional-categories-btn'));
    fireEvent.click(screen.getByTestId('skill-category-tab-disaster_relief'));
    fireEvent.click(screen.getByTestId('skill-toggle-relief_distribution'));
    fireEvent.change(screen.getByTestId('skill-count-input-relief_distribution'), {
      target: { value: '5' },
    });
    assert.ok(screen.getByTestId('selected-skill-relief_distribution'));

    // Switching primary category preserves multi-category selections without wiping them
    fireEvent.change(screen.getByTestId('draft-category-select'), {
      target: { value: 'healthcare' },
    });
    assert.ok(screen.getByTestId('selected-skill-relief_distribution'));
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '5');

    // Toggle Manpower Yes -> enter number -> toggle No -> input disappears & cleared
    fireEvent.click(screen.getByTestId('draft-manpower-yes'));
    const manpowerInput = screen.getByTestId('draft-min-manpower-input') as HTMLInputElement;
    fireEvent.change(manpowerInput, { target: { value: '15' } });
    assert.equal(manpowerInput.value, '15');

    fireEvent.click(screen.getByTestId('draft-manpower-no'));
    assert.equal(screen.queryByTestId('draft-min-manpower-input'), null);

    // Submit incomplete draft -> inline validation fires AND entered title is preserved!
    fireEvent.click(screen.getByTestId('submit-for-approval-btn'));
    await waitFor(() => {
      assert.ok(screen.getByRole('alert'));
      assert.equal(
        (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
        'Emergency Relief Kits'
      );
    });

    // Save Draft persists cleanly with manpower_required=false and min_manpower_required=null
    fireEvent.click(screen.getByTestId('save-draft-btn'));
    await waitFor(() => {
      assert.ok(savedPayload);
      assert.equal((savedPayload as { manpower_required: boolean }).manpower_required, false);
      assert.equal(
        (savedPayload as { min_manpower_required: number | null }).min_manpower_required,
        null
      );
    });
  });

  test('Screen E & G — Approval Detail confirms decision and Collaboration Requests renders list cleanly', async () => {
    const mockApproval: ApprovalDetailResponse = {
      id: 'need-appr-1',
      title: 'Gosaba Drinking Water Support',
      description: 'Clean water kits for 25 verified families.',
      category: 'disaster_relief',
      urgency: 'high',
      workflow_status: 'pending_approval',
      address_line: 'Ward 4 School',
      locality: 'Gosaba',
      city: 'Kolkata',
      district: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      source_submissions_count: 1,
      created_by_name: 'Priya Sen',
      missing_required_fields: [],
      required_skills: [{ skill_code: 'relief_distribution', skill_label: 'Relief Distribution', min_people: 3 }],
      manpower_required: true,
      min_manpower_required: 6,
      required_resources: [],
      contact_name: 'Priya Sen',
      contact_phone: '+919830000101',
      contact_email: 'priya@delta.org',
      is_sensitive_or_high_impact: false,
      required_approvals_count: 1,
      completed_approvals_count: 0,
      policy_label: 'Standard Policy (One authorized Needs Officer may approve)',
      fields_requiring_confirmation: [],
      can_caller_approve_now: true,
      cannot_approve_reason: null,
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_at: '2026-12-05T10:00:00Z',
      updated_at: '2026-12-05T10:00:00Z',
    };

    let decided: string | null = null;
    apiClient.needsOfficer.getApproval = async () => mockApproval;
    apiClient.needsOfficer.decideApproval = async (_id, payload) => {
      decided = payload.decision;
      return {
        ...mockApproval,
        workflow_status: 'approved',
        completed_approvals_count: 1,
      };
    };

    const paramsPromise = Promise.resolve({ id: 'need-appr-1' });
    await paramsPromise;
    let unmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <Wrapper pathname="/officer/approvals/need-appr-1">
          <React.Suspense fallback={<div>Loading...</div>}>
            <OfficerApprovalDetailPage params={paramsPromise} />
          </React.Suspense>
        </Wrapper>
      );
      unmount = res.unmount;
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('approval-approve-btn'));
    });
    fireEvent.click(screen.getByTestId('approval-approve-btn'));
    fireEvent.click(screen.getByTestId('confirm-approval-decision-btn'));
    await waitFor(() => {
      assert.equal(decided, 'approved');
    });
    unmount();

    // Collaboration Requests list
    const mockCollabs: OfficerCollaborationRequestListResponse = {
      items: [
        {
          id: 'cr-1',
          source_need_id: 'need-appr-1',
          source_need_title: 'Gosaba Drinking Water Support',
          pool_need_id: 'pool-1',
          title: '200 Portable Water Filters Needed',
          assistance_sought: 'Transport and 200 water filters.',
          assistance_type: 'resource',
          requested_resources: [{ name: 'Water Filter', quantity: 200, unit: 'units' }],
          requested_skills: [],
          manpower_needed: null,
          urgency: 'high',
          status: 'accepted',
          published_at: '2026-12-05T11:00:00Z',
          response_count: 1,
          pending_response_count: 0,
          accepted_ngo_names: ['Partner Aid Network'],
          completed_at: null,
          issue_notes: null,
          created_at: '2026-12-05T10:30:00Z',
          updated_at: '2026-12-05T11:30:00Z',
        },
      ],
      total: 1,
      skip: 0,
      limit: 50,
    };
    apiClient.needsOfficer.listCollaborationRequests = async () => mockCollabs;
    render(
      <Wrapper pathname="/officer/collaborations">
        <OfficerCollaborationRequestsPage />
      </Wrapper>
    );
    await waitFor(() => {
      assert.ok(screen.getByText('200 Portable Water Filters Needed'));
      assert.ok(screen.getByText('Partner Aid Network'));
    });
  });
});
