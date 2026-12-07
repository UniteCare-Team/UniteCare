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
  ApprovedNeedListItem,
  AssessmentGroupDetail,
  AssessmentGroupListItem,
  CategorySkillsCatalogResponse,
  FieldSubmissionListResponse,
  NeedDraftAiAssistResponse,
  NeedDraftDetail,
  OfficerContextResponse,
  OfficerOverviewResponse,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import OfficerOverviewPage from '@/app/(workspace)/officer/overview/page';
import OfficerSubmissionsPage from '@/app/(workspace)/officer/submissions/page';
import OfficerAssessmentGroupsPage from '@/app/(workspace)/officer/groups/page';
import OfficerAssessmentGroupDetailPage from '@/app/(workspace)/officer/groups/[id]/page';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';
import OfficerApprovedNeedsPage from '@/app/(workspace)/officer/approved/page';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

const OFFICER_CONTEXT: OfficerContextResponse = {
  user_id: 'user-off-1',
  user_full_name: 'Ananya Bose',
  user_email: 'ananya@sundarban.org',
  primary_actor_role: 'needs_officer',
  roles: ['needs_officer'],
  organization_id: 'org-1',
  organization_name: 'Sundarban Relief',
  is_org_wide_scope: true,
  accessible_branches: [
    {
      id: 'branch-1',
      name: 'Kolkata HQ',
      branch_code: 'KOL-HQ',
      is_headquarters: true,
      city: 'Kolkata',
      state_province: 'West Bengal',
      contact_email: 'hq@sundarban.org',
      contact_phone: '+919830000101',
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
  organization_contact_email: 'hq@sundarban.org',
  organization_contact_phone: '+919830000100',
};

const CATALOG_RESPONSE: CategorySkillsCatalogResponse = {
  categories: [
    {
      category: 'food_and_nutrition',
      label: 'Food & Nutrition',
      skills: [{ code: 'food_distribution', label: 'Food Distribution' }],
    },
    {
      category: 'healthcare',
      label: 'Healthcare',
      skills: [{ code: 'first_aid', label: 'First Aid' }],
    },
    {
      category: 'housing_and_shelter',
      label: 'Housing & Shelter',
      skills: [{ code: 'shelter_setup', label: 'Shelter Setup' }],
    },
  ],
};

function renderWithOfficerContext(ui: React.ReactNode, pathname = '/officer/overview') {
  return render(
    <LanguageProvider>
      <AppRouterContext.Provider value={mockRouter as never}>
        <PathnameContext.Provider value={pathname}>
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <AuthContext.Provider
              value={{
                session: {
                  session_id: 'sess-1',
                  user_id: 'user-off-1',
                  client_type: 'web',
                  original_auth_method: 'password',
                  assurance_level: 'aal1',
                  mfa_verified: false,
                  created_at: '2026-12-06T00:00:00Z',
                  expires_at: '2026-12-13T00:00:00Z',
                },
                organization: {
                  id: 'org-1',
                  name: 'Sundarban Relief',
                  display_name: 'Sundarban Relief',
                } as never,
                dashboard: null,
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
                  session: null,
                  organization: null,
                  dashboard: null,
                  applications: [],
                  applicationStatus: null,
                }),
                logout: async () => {},
              }}
            >
              <OfficerWorkspaceContext.Provider
                value={{
                  context: OFFICER_CONTEXT,
                  counts: null,
                  selectedBranchId: '',
                  setSelectedBranchId: () => {},
                  refreshContext: async () => {},
                  refreshCounts: async () => {},
                  isLoading: false,
                  error: null,
                }}
              >
                {ui}
              </OfficerWorkspaceContext.Provider>
            </AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    </LanguageProvider>
  );
}

describe('Need Officer Workflow Refactor UI', () => {
  let origGetOverview: typeof apiClient.needsOfficer.getOverview;
  let origListSubmissions: typeof apiClient.needsOfficer.listSubmissions;
  let origListGroups: typeof apiClient.needsOfficer.listGroups;
  let origGetGroup: typeof apiClient.needsOfficer.getGroup;
  let origUpdateVerification: typeof apiClient.needsOfficer.updateSubmissionVerification;
  let origReviewDup: typeof apiClient.needsOfficer.reviewSubmissionDuplicates;
  let origGetCatalog: typeof apiClient.needsOfficer.getCategoriesSkillsCatalog;
  let origAssistAi: typeof apiClient.needsOfficer.assistDraftWithAi;
  let origCreateDraft: typeof apiClient.needsOfficer.createDraft;
  let origSubmitDraft: typeof apiClient.needsOfficer.submitDraft;
  let origListApproved: typeof apiClient.needsOfficer.listApproved;

  beforeEach(() => {
    origGetOverview = apiClient.needsOfficer.getOverview;
    origListSubmissions = apiClient.needsOfficer.listSubmissions;
    origListGroups = apiClient.needsOfficer.listGroups;
    origGetGroup = apiClient.needsOfficer.getGroup;
    origUpdateVerification = apiClient.needsOfficer.updateSubmissionVerification;
    origReviewDup = apiClient.needsOfficer.reviewSubmissionDuplicates;
    origGetCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
    origAssistAi = apiClient.needsOfficer.assistDraftWithAi;
    origCreateDraft = apiClient.needsOfficer.createDraft;
    origSubmitDraft = apiClient.needsOfficer.submitDraft;
    origListApproved = apiClient.needsOfficer.listApproved;

    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => CATALOG_RESPONSE;
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.getOverview = origGetOverview;
    apiClient.needsOfficer.listSubmissions = origListSubmissions;
    apiClient.needsOfficer.listGroups = origListGroups;
    apiClient.needsOfficer.getGroup = origGetGroup;
    apiClient.needsOfficer.updateSubmissionVerification = origUpdateVerification;
    apiClient.needsOfficer.reviewSubmissionDuplicates = origReviewDup;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origGetCatalog;
    apiClient.needsOfficer.assistDraftWithAi = origAssistAi;
    apiClient.needsOfficer.createDraft = origCreateDraft;
    apiClient.needsOfficer.submitDraft = origSubmitDraft;
    apiClient.needsOfficer.listApproved = origListApproved;
  });

  test('Simplified Overview removes congested 3-pane command center and highlights Assessment Groups CTA', async () => {
    apiClient.needsOfficer.getOverview = async (): Promise<OfficerOverviewResponse> => ({
      counts: {
        new_submissions_awaiting_review: 4,
        drafts_in_progress: 1,
        needs_awaiting_approval: 1,
        submissions_requiring_clarification: 0,
        food_nutrition_count: 2,
        healthcare_medical_count: 1,
        duplicate_review_pending_count: 1,
        work_order_ready_count: 1,
      },
      priority_items: [],
      recent_activity: [],
    });

    renderWithOfficerContext(<OfficerOverviewPage />);

    await waitFor(() => {
      assert.ok(screen.getByTestId('overview-open-groups-cta'));
      assert.ok(screen.getByTestId('officer-workflow-shortcuts'));
      assert.equal(screen.queryByTestId('needs-command-workspace'), null);
    });
  });

  test('Field Submissions shows Read-Only badge, collapsible filters, and clickable Assessment Group link', async () => {
    apiClient.needsOfficer.listSubmissions = async (): Promise<FieldSubmissionListResponse> => ({
      items: [
        {
          id: 'sub-1',
          title: 'Ward 4 Dry Ration Need',
          short_description: 'Families stranded without rations.',
          category: 'food_and_nutrition',
          branch_name: 'Kolkata HQ',
          locality: 'Ward 4',
          city: 'Kolkata',
          urgency: 'critical',
          status: 'under_review',
          verification_state: 'in_progress',
          duplicate_review_state: 'cleared',
          is_follow_up: false,
          submitter_user_id: 'vol-1',
          submitter_name: 'Sourav Roy',
          submitter_role: 'Volunteer',
          state_province: 'West Bengal',
          affected_people_count: 90,
          affected_families_count: 25,
          attachment_count: 2,
          submitted_at: '2026-12-06T09:00:00Z',
          updated_at: '2026-12-06T09:05:00Z',
          assessment_groups: [
            { id: 'grp-1', title: 'Ward 4 Food Cluster' },
          ],
        },
      ],
      total: 1,
      skip: 0,
      limit: 50,
    });

    renderWithOfficerContext(<OfficerSubmissionsPage />, '/officer/submissions');

    await waitFor(() => {
      assert.ok(screen.getByText('Read-Only Source Record'));
      assert.ok(screen.getByTestId('submission-group-link-grp-1'));
      assert.equal(screen.queryByTestId('submissions-status-filter'), null);
    });

    fireEvent.click(screen.getByTestId('submissions-toggle-filters-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('submissions-status-filter'));
    });
  });

  test('Assessment Groups renders extensible domain tabs, Critical-first order, accurate duplicate state, and Draft actions', async () => {
    const foodGroup: AssessmentGroupListItem = {
      id: 'grp-food',
      title: 'Ward 4 Flood Food Cluster',
      locality: 'Ward 4',
      status: 'open',
      submission_count: 3,
      primary_category: 'food_and_nutrition',
      categories: ['food_and_nutrition'],
      highest_urgency: 'critical',
      priority_score: 400,
      confirmed_duplicate_count: 0,
      pending_duplicate_count: 1,
      new_submissions_count: 2,
      has_conflicts: true,
      created_by_name: 'Ananya Bose',
      created_at: '2026-12-06T08:00:00Z',
      updated_at: '2026-12-06T11:00:00Z',
    };
    const shelterGroup: AssessmentGroupListItem = {
      id: 'grp-shelter',
      title: 'Block B Tarpaulin Shelter Group',
      locality: 'Block B',
      status: 'draft_created',
      submission_count: 1,
      primary_category: 'housing_and_shelter',
      categories: ['housing_and_shelter'],
      highest_urgency: 'low',
      priority_score: 100,
      confirmed_duplicate_count: 0,
      pending_duplicate_count: 0,
      new_submissions_count: 0,
      has_conflicts: false,
      linked_need_id: 'need-draft-9',
      created_by_name: 'Ananya Bose',
      created_at: '2026-12-05T08:00:00Z',
      updated_at: '2026-12-06T07:00:00Z',
    };

    let lastCategory: string | undefined;
    apiClient.needsOfficer.listGroups = async (params): Promise<{
      items: AssessmentGroupListItem[];
      total: number;
      skip: number;
      limit: number;
    }> => {
      lastCategory = params?.category;
      const all = [foodGroup, shelterGroup];
      const filtered = params?.category
        ? all.filter((g) => g.primary_category === params.category)
        : all;
      return { items: filtered, total: filtered.length, skip: 0, limit: 50 };
    };

    renderWithOfficerContext(<OfficerAssessmentGroupsPage />, '/officer/groups');

    await waitFor(() => {
      assert.ok(screen.getByTestId('group-tab-all'));
      assert.ok(screen.getByTestId('group-tab-food_and_nutrition'));
      assert.ok(screen.getByTestId('group-tab-healthcare'));
      assert.ok(screen.getByTestId('group-tab-housing_and_shelter'));
      assert.ok(screen.getByTestId('group-card-grp-food'));
      assert.ok(screen.getByTestId('group-card-grp-shelter'));
      assert.ok(screen.getByText('3 reports grouped'));
      assert.ok(screen.getByText('1 suggested duplicate (unconfirmed)'));
      assert.equal(screen.queryByText(/confirmed duplicate/i), null);
      assert.ok(screen.getByText('Draft (Draft)'));
    });

    fireEvent.click(screen.getByTestId('group-tab-food_and_nutrition'));
    await waitFor(() => {
      assert.equal(lastCategory, 'food_and_nutrition');
      assert.ok(screen.getByTestId('group-card-grp-food'));
      assert.equal(screen.queryByTestId('group-card-grp-shelter'), null);
    });
  });

  test('Group Detail supports officer priority override and non-destructive duplicate resolution', async () => {
    let updatedUrgency: string | undefined;
    let duplicateAction: string | undefined;

    const baseGroup: AssessmentGroupDetail = {
      id: 'grp-1',
      title: 'Ward 4 Food Cluster',
      locality: 'Ward 4',
      status: 'open',
      submission_count: 1,
      primary_category: 'food_and_nutrition',
      highest_urgency: 'high',
      confirmed_duplicate_count: 0,
      pending_duplicate_count: 1,
      has_conflicts: false,
      created_by_name: 'Ananya Bose',
      created_at: '2026-12-06T08:00:00Z',
      updated_at: '2026-12-06T09:00:00Z',
      notes: null,
      conflicts: [],
      audit_history: [],
      submissions: [
        {
          link_id: 'link-1',
          relation_type: 'primary',
          notes: null,
          added_at: '2026-12-06T08:30:00Z',
          submission: {
            id: 'sub-1',
            title: 'Ward 4 Report One',
            short_description: 'Families need rations.',
            category: 'food_and_nutrition',
            locality: 'Ward 4',
            city: 'Kolkata',
            urgency: 'high',
            status: 'under_review',
            verification_state: 'in_progress',
            duplicate_review_state: 'pending_review',
            is_follow_up: false,
            submitter_user_id: 'vol-1',
            submitter_name: 'Sourav Roy',
            submitter_role: 'Volunteer',
            state_province: 'West Bengal',
            affected_people_count: 80,
            affected_families_count: 20,
            attachment_count: 1,
            submitted_at: '2026-12-06T08:00:00Z',
            updated_at: '2026-12-06T08:30:00Z',
          },
        },
      ],
    };

    apiClient.needsOfficer.getGroup = async () => baseGroup;
    apiClient.needsOfficer.updateSubmissionVerification = async (_subId, payload) => {
      updatedUrgency = payload.urgency ?? undefined;
      return {} as never;
    };
    apiClient.needsOfficer.reviewSubmissionDuplicates = async (_subId, payload) => {
      duplicateAction = payload.action;
      return {} as never;
    };

    const paramsPromise = Promise.resolve({ id: 'grp-1' });
    await paramsPromise;
    await act(async () => {
      renderWithOfficerContext(
        <React.Suspense fallback={<div>Loading...</div>}>
          <OfficerAssessmentGroupDetailPage params={paramsPromise} />
        </React.Suspense>,
        '/officer/groups/grp-1'
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByText('Ward 4 Report One'));
    });

    fireEvent.change(screen.getByLabelText('Priority for Ward 4 Report One'), {
      target: { value: 'critical' },
    });
    await waitFor(() => {
      assert.equal(updatedUrgency, 'critical');
    });

    fireEvent.click(screen.getByText('Confirm Unique'));
    await waitFor(() => {
      assert.equal(duplicateAction, 'confirm_unique');
    });
  });

  test('Need Draft Editor supports AI Assist, manual edits, Save without auto-submit, and Final Review confirmation', async () => {
    const aiResponse: NeedDraftAiAssistResponse = {
      suggested_title: 'Ward 4 Food Relief Pack Supply',
      problem_summary: '25 flood-affected households require emergency food rations in Ward 4.',
      category: 'food_and_nutrition',
      urgency: 'critical',
      locality: 'Ward 4',
      city: 'Kolkata',
      district: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      recommended_resources: [{ name: 'Dry Ration Kit', quantity: 25, unit: 'kits' }],
      evidence_summary: '1 linked report verified by officer.',
      source_report_references: [],
      uncertain_fields: ['recommended_resources'],
      verification_warnings: ['Review recommended quantities before approval.'],
      ai_provenance: { source: 'needs_officer_ai_assist', pii_excluded: true },
    };

    let createdPayload: Record<string, unknown> | null = null;
    let submittedId: string | null = null;

    apiClient.needsOfficer.assistDraftWithAi = async () => aiResponse;
    apiClient.needsOfficer.createDraft = async (payload): Promise<NeedDraftDetail> => {
      createdPayload = payload as unknown as Record<string, unknown>;
      return {
        id: 'need-created-1',
        title: payload.title,
        description: payload.description || '',
        city: payload.city || 'Kolkata',
        state_province: payload.state_province || 'West Bengal',
        country_code: 'IN',
        category: payload.category || 'food_and_nutrition',
        urgency: payload.urgency || 'critical',
        workflow_status: 'draft',
        source_submissions_count: 1,
        created_by_name: 'Ananya Bose',
        missing_required_fields: [],
        required_skills: [],
        manpower_required: false,
        required_resources: payload.required_resources || [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard',
        fields_requiring_confirmation: [],
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_at: '2026-12-06T09:00:00Z',
        updated_at: '2026-12-06T09:00:00Z',
      };
    };
    apiClient.needsOfficer.submitDraft = async (id) => {
      submittedId = id;
      return {} as never;
    };

    renderWithOfficerContext(
      <NeedDraftEditor mode="create" initialGroupId="grp-1" initialSubmissionIds={['sub-1']} />,
      '/officer/drafts/new'
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-ai-assist-btn'));
    });

    // Click Assist with AI
    fireEvent.click(screen.getByTestId('draft-ai-assist-btn'));
    await waitFor(() => {
      assert.equal(
        (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
        'Ward 4 Food Relief Pack Supply'
      );
      assert.ok(screen.getByTestId('ai-suggestion-warnings'));
    });

    // Officer edits AI-suggested quantity and enters NGO coordination contact
    fireEvent.change(screen.getByTestId('resource-qty-0'), { target: { value: '30' } });
    fireEvent.change(screen.getByTestId('draft-contact-name'), {
      target: { value: 'Ananya Bose' },
    });
    fireEvent.change(screen.getByTestId('draft-contact-phone'), {
      target: { value: '+919830000101' },
    });

    // Save Draft saves without submitting
    fireEvent.click(screen.getByTestId('save-draft-btn'));
    await waitFor(() => {
      assert.ok(createdPayload);
      assert.equal(submittedId, null);
      assert.deepEqual((createdPayload as { required_resources: unknown[] }).required_resources, [
        { name: 'Dry Ration Kit', quantity: 30, unit: 'kits' },
      ]);
    });

    // Submit for Approval opens Compact Final Review Modal requiring explicit confirmation
    fireEvent.click(screen.getByTestId('submit-for-approval-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('final-review-modal'));
      assert.equal(
        (screen.getByTestId('confirm-final-submit-btn') as HTMLButtonElement).disabled,
        true
      );
    });

    fireEvent.click(screen.getByTestId('final-review-confirm-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-final-submit-btn'));
    await waitFor(() => {
      assert.equal(submittedId, 'need-created-1');
    });
  });

  test('Approved Needs / Archive separates NGO Active Needs from Archived records cleanly', async () => {
    const items: ApprovedNeedListItem[] = [
      {
        id: 'need-active-1',
        title: 'Active Relief Dispatch',
        category: 'food_and_nutrition',
        urgency: 'high',
        city: 'Kolkata',
        state_province: 'West Bengal',
        operational_need_status: 'in_progress',
        follow_up_submissions_count: 0,
        approved_at: '2026-12-06T09:00:00Z',
        need_detail_route: '/needs/need-active-1',
      },
      {
        id: 'need-arch-1',
        title: 'Completed Clinic Outreach',
        category: 'healthcare',
        urgency: 'medium',
        city: 'Howrah',
        state_province: 'West Bengal',
        operational_need_status: 'fulfilled',
        follow_up_submissions_count: 0,
        approved_at: '2026-12-01T09:00:00Z',
        need_detail_route: '/needs/need-arch-1',
      },
    ];
    apiClient.needsOfficer.listApproved = async () => ({
      items,
      total: items.length,
      skip: 0,
      limit: 50,
    });

    renderWithOfficerContext(<OfficerApprovedNeedsPage />, '/officer/approved');

    await waitFor(() => {
      assert.ok(screen.getByText('Approved Needs / Archive'));
      assert.ok(screen.getByText('Active Relief Dispatch'));
      assert.ok(screen.getByText('Completed Clinic Outreach'));
    });

    fireEvent.click(screen.getByTestId('approved-tab-archived'));
    await waitFor(() => {
      assert.equal(screen.queryByText('Active Relief Dispatch'), null);
      assert.ok(screen.getByText('Completed Clinic Outreach'));
    });

    fireEvent.click(screen.getByTestId('approved-tab-active'));
    await waitFor(() => {
      assert.ok(screen.getByText('Active Relief Dispatch'));
      assert.equal(screen.queryByText('Completed Clinic Outreach'), null);
    });
  });
});
