import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  AssessmentGroupDetail,
  MatchingEngineStatusResponse,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { OfficerWorkflowBar } from '@/components/officer/OfficerWorkflowBar';
import OfficerAssessmentGroupDetailPage from '@/app/(workspace)/officer/groups/[id]/page';

const OFFICER_CONTEXT: OfficerContextResponse = {
  user_id: 'user-off-1',
  user_full_name: 'Ananya Bose',
  user_email: 'ananya@sundarban.org',
  primary_actor_role: 'needs_officer',
  roles: ['needs_officer'],
  organization_id: 'org-1',
  organization_name: 'Sundarban Relief',
  is_org_wide_scope: true,
  accessible_branches: [],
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

function renderWithContexts(
  ui: React.ReactNode,
  pathname = '/officer/groups/grp-1',
  pushFn: (url: string) => void = () => {}
) {
  const router = {
    push: pushFn,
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
              new_submissions_awaiting_review: 3,
              drafts_in_progress: 1,
              needs_awaiting_approval: 0,
              submissions_requiring_clarification: 0,
              total_open_queue: 4,
              food_nutrition_count: 2,
              healthcare_medical_count: 2,
              critical_high_count: 2,
              duplicate_review_pending_count: 1,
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

describe('Unified NGO Portal 3-Stage Similarity & Finalized Group Workflow', () => {
  const origGetMatchingStatus = apiClient.needsOfficer.getMatchingStatus;
  const origGetGroup = apiClient.needsOfficer.getGroup;
  const origFinalizeGroup = apiClient.needsOfficer.finalizeGroup;
  const origGenerateDraft = apiClient.needsOfficer.generateDraftFromGroup;
  const origDecideMatch = apiClient.needsOfficer.decideSimilarityMatch;

  beforeEach(() => {
    apiClient.needsOfficer.getMatchingStatus = origGetMatchingStatus;
    apiClient.needsOfficer.getGroup = origGetGroup;
    apiClient.needsOfficer.finalizeGroup = origFinalizeGroup;
    apiClient.needsOfficer.generateDraftFromGroup = origGenerateDraft;
    apiClient.needsOfficer.decideSimilarityMatch = origDecideMatch;
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.getMatchingStatus = origGetMatchingStatus;
    apiClient.needsOfficer.getGroup = origGetGroup;
    apiClient.needsOfficer.finalizeGroup = origFinalizeGroup;
    apiClient.needsOfficer.generateDraftFromGroup = origGenerateDraft;
    apiClient.needsOfficer.decideSimilarityMatch = origDecideMatch;
  });

  test('OfficerWorkflowBar renders 3-stage pipeline and live background matching status', async () => {
    const statusPayload: MatchingEngineStatusResponse = {
      queued_jobs: 0,
      running_jobs: 0,
      failed_jobs: 0,
      completed_jobs: 5,
      pending_submissions: 0,
      suggested_clusters_count: 2,
      finalized_group_alerts_count: 1,
      last_completed_at: '2026-12-07T19:00:00Z',
      semantic_matching_enabled: false,
      ai_provider: 'local',
    };
    apiClient.needsOfficer.getMatchingStatus = async () => statusPayload;

    renderWithContexts(<OfficerWorkflowBar />, '/officer/groups');

    assert.ok(screen.getByTestId('workflow-stage-incoming'));
    assert.ok(screen.getByTestId('workflow-stage-groups'));
    assert.ok(screen.getByTestId('workflow-stage-drafts'));

    await waitFor(() => {
      assert.ok(screen.getByText(/Matches updated/i));
      assert.ok(screen.getByText(/2 suggested clusters/i));
      assert.ok(screen.getByText(/1 new related report found/i));
    });
  });

  test('Assessment Group finalization locks group, renders finalized alerts, and triggers 1-to-1 AI Need Draft generation', async () => {
    let pushedUrl = '';
    const openGroup: AssessmentGroupDetail = {
      id: 'grp-1',
      title: 'Suggested: Healthcare — Park Circus',
      locality: 'Park Circus',
      primary_pin_code: '700017',
      primary_landmark: 'Park Circus Clinic',
      status: 'suggested',
      group_origin: 'system_suggested',
      is_finalized: false,
      cluster_version: 1,
      submission_count: 1,
      distinct_volunteer_count: 1,
      primary_category: 'healthcare',
      categories: ['healthcare'],
      highest_urgency: 'critical',
      has_conflicts: false,
      created_by_name: 'Volunteer A',
      created_at: '2026-12-07T18:00:00Z',
      updated_at: '2026-12-07T18:05:00Z',
      notes: null,
      submissions: [
        {
          link_id: 'lnk-1',
          relation_type: 'primary',
          notes: null,
          added_at: '2026-12-07T18:00:00Z',
          submission: {
            id: 'sub-1',
            title: 'Insulin shortage Park Circus',
            short_description: 'Elderly patients need insulin.',
            submitter_user_id: 'vol-1',
            submitter_name: 'Asha Sen',
            submitter_role: 'volunteer',
            locality: 'Park Circus',
            pin_code: '700017',
            landmark: 'Park Circus Clinic',
            city: 'Kolkata',
            state_province: 'West Bengal',
            affected_families_count: 14,
            affected_people_count: 22,
            urgency: 'critical',
            status: 'submitted',
            category: 'healthcare',
            attachment_count: 0,
            is_follow_up: false,
            submitted_at: '2026-12-07T18:00:00Z',
            updated_at: '2026-12-07T18:00:00Z',
          },
        },
      ],
      conflicts: [],
      finalized_group_alerts: [],
      audit_history: [],
    };

    const finalizedGroup: AssessmentGroupDetail = {
      ...openGroup,
      status: 'finalized',
      group_origin: 'officer_reviewed',
      is_finalized: true,
      finalized_group_alerts: [
        {
          id: 'match-alert-1',
          source_submission_id: 'sub-1',
          target_submission_id: 'sub-new',
          other_submission_id: 'sub-new',
          other_submission_title: 'New Insulin Report Park Circus',
          other_submission_category: 'healthcare',
          other_submission_urgency: 'high',
          other_submission_status: 'submitted',
          target_group_id: 'grp-1',
          similarity_score: 0.78,
          confidence_band: 'high_similarity',
          layer_scores: {},
          explanations: ['Same PIN code (700017)', 'Similar landmark'],
          conflicts: [],
          decision_state: 'suggested',
        },
      ],
    };

    let finalizeCalled = false;
    let generateDraftCalled = false;

    apiClient.needsOfficer.getGroup = async () => openGroup;
    apiClient.needsOfficer.finalizeGroup = async () => {
      finalizeCalled = true;
      return finalizedGroup;
    };
    apiClient.needsOfficer.generateDraftFromGroup = async () => {
      generateDraftCalled = true;
      return { id: 'draft-101' } as unknown as NeedDraftDetail;
    };

    const paramsPromise = Promise.resolve({ id: 'grp-1' });
    await act(async () => {
      renderWithContexts(
        <React.Suspense fallback={<div>loading</div>}>
          <OfficerAssessmentGroupDetailPage params={paramsPromise} />
        </React.Suspense>,
        '/officer/groups/grp-1',
        (url: string) => {
          pushedUrl = url;
        }
      );
    });

    const finalizeBtn = await screen.findByTestId('group-finalize-btn');
    fireEvent.click(finalizeBtn);

    await waitFor(() => {
      assert.equal(finalizeCalled, true);
      assert.ok(screen.getByTestId('group-detail-finalized-badge'));
      assert.ok(screen.getByTestId('finalized-group-alerts-panel'));
      assert.ok(screen.getByTestId('group-generate-ai-draft-btn'));
    });

    fireEvent.click(screen.getByTestId('group-generate-ai-draft-btn'));
    await waitFor(() => {
      assert.equal(generateDraftCalled, true);
      assert.equal(pushedUrl, '/officer/drafts/draft-101');
    });
  });
});
