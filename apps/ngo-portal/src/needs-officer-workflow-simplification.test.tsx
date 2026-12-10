import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React, { Suspense } from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  ApprovalDetailResponse,
  AssessmentGroupListItem,
  FieldSubmissionDetail,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import OfficerAssessmentGroupsPage from '@/app/(workspace)/officer/groups/page';
import OfficerSubmissionsPage from '@/app/(workspace)/officer/submissions/page';
import OfficerApprovalDetailPage from '@/app/(workspace)/officer/approvals/[id]/page';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';
import { NeedInvestigationWorkspace } from '@/components/officer/NeedInvestigationWorkspace';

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
      id: 'branch-gosaba',
      name: 'Gosaba Branch',
      branch_code: 'GOS',
      is_headquarters: true,
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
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
};

function renderWithWorkspace(
  ui: React.ReactNode,
  { pathname = '/officer/groups', pushSpy }: { pathname?: string; pushSpy?: string[] } = {}
) {
  const router = {
    push: (href: string) => {
      pushSpy?.push(href);
    },
    replace: () => {},
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
  };
  return render(
    <AppRouterContext.Provider value={router as never}>
      <PathnameContext.Provider value={pathname}>
        <OfficerWorkspaceContext.Provider
          value={{
            context: OFFICER_CONTEXT,
            counts: {
              new_submissions_awaiting_review: 1,
              drafts_in_progress: 1,
              needs_awaiting_approval: 1,
              submissions_requiring_clarification: 0,
              total_open_queue: 2,
              food_nutrition_count: 1,
              healthcare_medical_count: 0,
              critical_high_count: 1,
              duplicate_review_pending_count: 0,
              clinical_review_requested_count: 0,
              work_order_ready_count: 0,
              approved_work_orders_count: 0,
            },
            selectedBranchId: '',
            setSelectedBranchId: () => {},
            isLoading: false,
            error: null,
            refreshContext: async () => {},
            refreshCounts: async () => {},
          }}
        >
          {ui}
        </OfficerWorkspaceContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('Needs Officer Workflow Simplification UI Tests (Changes 1–5)', () => {
  let origListGroups: typeof apiClient.needsOfficer.listGroups;
  let origDeleteGroup: typeof apiClient.needsOfficer.deleteGroup;
  let origListSubmissions: typeof apiClient.needsOfficer.listSubmissions;
  let origGetApproval: typeof apiClient.needsOfficer.getApproval;
  let origDecideApproval: typeof apiClient.needsOfficer.decideApproval;
  let origUpdateSensitivity: typeof apiClient.needsOfficer.updateApprovalSensitivity;
  let origCatalog: typeof apiClient.needsOfficer.getCategoriesSkillsCatalog;
  let origGetProfile: typeof apiClient.members.getMyProfile;

  beforeEach(() => {
    origListGroups = apiClient.needsOfficer.listGroups;
    origDeleteGroup = apiClient.needsOfficer.deleteGroup;
    origListSubmissions = apiClient.needsOfficer.listSubmissions;
    origGetApproval = apiClient.needsOfficer.getApproval;
    origDecideApproval = apiClient.needsOfficer.decideApproval;
    origUpdateSensitivity = apiClient.needsOfficer.updateApprovalSensitivity;
    origCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
    origGetProfile = apiClient.members.getMyProfile;

    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({ categories: [] });
    apiClient.members.getMyProfile = async () =>
      ({ user_id: 'user-off-1', full_name: 'Ananya Bose', ai_assist_enabled: false }) as never;
  });

  afterEach(() => {
    apiClient.needsOfficer.listGroups = origListGroups;
    apiClient.needsOfficer.deleteGroup = origDeleteGroup;
    apiClient.needsOfficer.listSubmissions = origListSubmissions;
    apiClient.needsOfficer.getApproval = origGetApproval;
    apiClient.needsOfficer.decideApproval = origDecideApproval;
    apiClient.needsOfficer.updateApprovalSensitivity = origUpdateSensitivity;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origCatalog;
    apiClient.members.getMyProfile = origGetProfile;
    cleanup();
  });

  test('Change 1: Assessment Groups page deletes a group with confirmation and preserves original records notice', async () => {
    let groups: AssessmentGroupListItem[] = [
      {
        id: 'grp-del-1',
        title: 'Invalid Exploratory Cluster',
        locality: 'Gosaba',
        status: 'open',
        group_origin: 'officer_created',
        is_finalized: false,
        cluster_version: 1,
        submission_count: 2,
        distinct_volunteer_count: 2,
        primary_category: 'food_and_nutrition',
        categories: ['food_and_nutrition'],
        highest_urgency: 'high',
        priority_score: 70,
        confirmed_duplicate_count: 0,
        pending_duplicate_count: 0,
        new_submissions_count: 0,
        has_conflicts: false,
        created_by_name: 'Ananya Bose',
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:00:00Z',
      },
    ];
    const deletedIds: string[] = [];

    apiClient.needsOfficer.listGroups = async () => ({
      items: groups,
      total: groups.length,
      skip: 0,
      limit: 50,
    });
    apiClient.needsOfficer.deleteGroup = async (groupId) => {
      deletedIds.push(groupId);
      groups = [];
      return {
        deleted_group_id: groupId,
        title: 'Invalid Exploratory Cluster',
        detached_submission_ids: ['sub-1', 'sub-2'],
        detached_need_ids: [],
        message: 'Assessment Group deleted. Original records remain intact.',
      };
    };

    renderWithWorkspace(<OfficerAssessmentGroupsPage />, { pathname: '/officer/groups' });

    await waitFor(() => {
      assert.ok(screen.getByTestId('delete-group-btn-grp-del-1'));
    });

    fireEvent.click(screen.getByTestId('delete-group-btn-grp-del-1'));
    const dialog = screen.getByTestId('delete-group-confirm-modal');
    assert.ok(dialog.textContent?.includes('membership associations only'));
    assert.ok(dialog.textContent?.includes('remain intact'));

    fireEvent.click(screen.getByTestId('confirm-delete-group-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('groups-feedback-banner'));
    });
    assert.deepEqual(deletedIds, ['grp-del-1']);
    assert.ok(screen.getByTestId('groups-empty-state'));
  });

  test('Change 2 & Change 3: Approval detail shows sensitivity-only policy, recalculates sensitivity, and Return for Correction navigates directly without blocking modal', async () => {
    const pushed: string[] = [];
    const decisions: Array<{ decision: string; reason?: string | null }> = [];
    let detail: ApprovalDetailResponse = {
      id: 'need-ret-1',
      title: 'Critical Water Delivery',
      description: 'Clean drinking water needed urgently.',
      category: 'food_and_nutrition',
      urgency: 'critical',
      workflow_status: 'pending_approval',
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      pin_code: '743370',
      country_code: 'IN',
      required_skills: [],
      manpower_required: false,
      required_resources: [],
      is_sensitive_or_high_impact: true,
      required_approvals_count: 2,
      policy_label: 'Sensitive need — two independent officer approvals required.',
      fields_requiring_confirmation: [],
      source_submissions_count: 1,
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_by_name: 'Ananya Bose',
      missing_required_fields: [],
      created_at: '2026-12-10T00:00:00Z',
      updated_at: '2026-12-10T00:00:00Z',
      completed_approvals_count: 0,
      can_caller_approve_now: true,
    };

    apiClient.needsOfficer.getApproval = async () => detail;
    apiClient.needsOfficer.updateApprovalSensitivity = async (_id, payload) => {
      detail = {
        ...detail,
        is_sensitive_or_high_impact: payload.is_sensitive_or_high_impact,
        required_approvals_count: payload.is_sensitive_or_high_impact ? 2 : 1,
        policy_label: payload.is_sensitive_or_high_impact
          ? 'Sensitive need — two independent officer approvals required.'
          : 'Standard verification — one officer approval required.',
      };
      return detail;
    };
    apiClient.needsOfficer.decideApproval = async (_id, payload) => {
      decisions.push(payload);
      return { ...detail, workflow_status: 'returned_for_correction' };
    };

    const paramsPromise = Promise.resolve({ id: 'need-ret-1' });
    await act(async () => {
      renderWithWorkspace(
        <Suspense fallback={null}>
          <OfficerApprovalDetailPage params={paramsPromise} />
        </Suspense>,
        { pathname: '/officer/approvals/need-ret-1', pushSpy: pushed }
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('approval-policy-label'));
    });
    assert.ok(
      screen
        .getByTestId('approval-policy-label')
        .textContent?.includes('Sensitive need — two independent officer approvals required.')
    );

    // Toggle sensitivity OFF while urgency remains CRITICAL -> switches to 1-officer standard verification
    fireEvent.click(screen.getByTestId('approval-sensitivity-toggle'));
    await waitFor(() => {
      assert.ok(
        screen
          .getByTestId('approval-policy-label')
          .textContent?.includes('Standard verification — one officer approval required.')
      );
    });

    // Click Return for Correction -> NO modal, directly decides and routes to existing draft!
    fireEvent.click(screen.getByTestId('approval-return-btn'));
    await waitFor(() => {
      assert.equal(pushed.length, 1);
    });
    assert.equal(pushed[0], '/officer/drafts/need-ret-1');
    assert.equal(decisions[0].decision, 'returned_for_correction');
    assert.equal(screen.queryByTestId('confirm-approval-decision-btn'), null);
  });

  test('Change 2 & Change 3 in NeedDraftEditor: returned banner shown without reason, sensitivity policy updates cleanly', async () => {
    const returnedDraft: NeedDraftDetail = {
      id: 'need-ret-1',
      title: 'Critical Water Delivery',
      description: 'Clean drinking water needed urgently.',
      category: 'food_and_nutrition',
      urgency: 'critical',
      workflow_status: 'returned_for_correction',
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      pin_code: '743370',
      country_code: 'IN',
      required_skills: [],
      manpower_required: false,
      required_resources: [],
      is_sensitive_or_high_impact: false,
      required_approvals_count: 1,
      policy_label: 'Standard verification — one officer approval required.',
      fields_requiring_confirmation: [],
      source_submissions_count: 1,
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_by_name: 'Ananya Bose',
      missing_required_fields: [],
      rejection_or_return_reason: null,
      created_at: '2026-12-10T00:00:00Z',
      updated_at: '2026-12-10T00:00:00Z',
    };

    renderWithWorkspace(<NeedDraftEditor mode="edit" initialDraft={returnedDraft} />, {
      pathname: '/officer/drafts/need-ret-1',
    });

    assert.ok(
      screen
        .getByTestId('draft-returned-for-correction-banner')
        .textContent?.includes('Returned for correction — review and update the highlighted information.')
    );
    assert.equal((screen.getByTestId('draft-pin-code-input') as HTMLInputElement).value, '743370');
    assert.ok(
      screen
        .getByTestId('draft-approval-policy-label')
        .textContent?.includes('Standard verification — one officer approval required.')
    );

    fireEvent.click(screen.getByTestId('draft-sensitive-checkbox'));
    assert.ok(
      screen
        .getByTestId('draft-approval-policy-label')
        .textContent?.includes('Sensitive need — two independent officer approvals required.')
    );
  });

  test('Change 4: Field Submissions page defaults to active incoming queue and toggles to progressed history', async () => {
    const scopesRequested: Array<string | undefined> = [];
    apiClient.needsOfficer.listSubmissions = async (query) => {
      scopesRequested.push(query?.queue_scope);
      return { items: [], total: 0, skip: 0, limit: 20 };
    };

    renderWithWorkspace(<OfficerSubmissionsPage />, { pathname: '/officer/submissions' });

    await waitFor(() => {
      assert.ok(scopesRequested.includes('active'));
    });

    fireEvent.click(screen.getByTestId('submissions-queue-progressed-btn'));
    await waitFor(() => {
      assert.ok(scopesRequested.includes('progressed'));
    });
  });

  test('Change 5: Simplified NeedInvestigationWorkspace shows clear summary header, primary actions, and accessible secondary actions', async () => {
    const submission: FieldSubmissionDetail = {
      id: 'sub-ux-1',
      title: 'Gosaba Drinking Water Shortage',
      short_description: '40 families need clean drinking water.',
      description: '40 families in Gosaba Ward 4 need clean drinking water.',
      submitter_user_id: 'vol-1',
      submitter_name: 'Field Reporter',
      submitter_role: 'volunteer',
      organization_id: 'org-1',
      organization_name: 'Sundarban Relief',
      branch_id: 'branch-gosaba',
      branch_name: 'Gosaba Branch',
      locality: 'Gosaba Ward 4',
      pin_code: '743370',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      category: 'food_and_nutrition',
      urgency: 'high',
      verification_state: 'unverified',
      duplicate_review_state: 'pending_review',
      clinical_review_status: 'not_required',
      workflow_stage: 'verification',
      triage_priority_score: 70,
      triage_priority_label: 'High',
      triage_reasons: [],
      matching_status: 'completed',
      suggested_match_count: 0,
      similarity_matches: [],
      status: 'submitted',
      submitted_at: '2026-12-10T00:00:00Z',
      updated_at: '2026-12-10T00:00:00Z',
      attachment_count: 0,
      geo_attachment_count: 0,
      contact_log_count: 0,
      potential_duplicate_count: 0,
      is_follow_up: false,
      contact_verification_logs: [],
      duplicate_candidates: [],
      merged_duplicates: [],
      attachments: [],
      assessment_group_ids: [],
      audit_history: [],
    };

    renderWithWorkspace(
      <NeedInvestigationWorkspace
        submission={submission}
        activeTab="overview"
        onTabChange={() => {}}
        onUpdated={async () => {}}
      />,
      { pathname: '/officer/submissions/sub-ux-1' }
    );

    const header = screen.getByTestId('officer-submission-summary-header');
    assert.ok(header.textContent?.includes('Gosaba Drinking Water Shortage'));
    assert.ok(header.textContent?.includes('PIN 743370'));
    assert.ok(header.textContent?.includes('Field Reporter'));

    // Primary actions visible at top
    assert.ok(screen.getByTestId('officer-primary-actions-bar'));
    assert.ok(screen.getByTestId('action-start-review'));
    assert.ok(screen.getByTestId('action-create-need-draft'));
    assert.ok(screen.getByTestId('action-add-to-group'));

    // Secondary actions preserved cleanly inside progressive disclosure
    assert.ok(screen.getByTestId('officer-more-actions-disclosure'));
    assert.ok(screen.getByTestId('action-link-need'));
    assert.ok(screen.getByTestId('action-request-clarification'));
    assert.ok(screen.getByTestId('action-mark-duplicate'));
    assert.ok(screen.getByTestId('action-reject-submission'));
  });
});
