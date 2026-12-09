import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type { AssessmentGroupDetail, OfficerContextResponse } from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { getClusterEligibilityBadge } from '@/components/officer/officer-utils';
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

function renderWithContexts(ui: React.ReactNode) {
  const router = {
    push: () => {},
    replace: () => {},
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
  };
  return render(
    <AppRouterContext.Provider value={router as never}>
      <PathnameContext.Provider value="/officer/groups/grp-p4">
        <OfficerWorkspaceContext.Provider
          value={{
            context: OFFICER_CONTEXT,
            counts: {
              new_submissions_awaiting_review: 2,
              drafts_in_progress: 0,
              needs_awaiting_approval: 0,
              submissions_requiring_clarification: 0,
              total_open_queue: 2,
              food_nutrition_count: 2,
              healthcare_medical_count: 0,
              critical_high_count: 2,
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

function makeGroupDetail(overrides: Partial<AssessmentGroupDetail> = {}): AssessmentGroupDetail {
  return {
    id: 'grp-p4',
    title: 'Suggested: Food & Nutrition — Gosaba Block',
    locality: 'Gosaba Block',
    primary_pin_code: '743370',
    status: 'suggested',
    group_origin: 'system_suggested',
    is_finalized: false,
    cluster_version: 1,
    submission_count: 2,
    distinct_volunteer_count: 2,
    primary_category: 'food_and_nutrition',
    categories: ['food_and_nutrition'],
    highest_urgency: 'high',
    priority_score: 75,
    has_conflicts: false,
    cluster_eligibility_state: 'candidate_cluster',
    is_ai_supported_cluster: false,
    cluster_presentation_label: 'Deterministic Candidate Cluster — Not AI Verified',
    human_review_required: true,
    ai_verification_status: null,
    ai_verification_stale: false,
    ai_verified_at: null,
    ai_verification_explanation: null,
    ai_supporting_factors: [],
    ai_conflicting_signals: [],
    ai_limitations: [],
    ai_missing_context: [],
    human_review_decision: null,
    created_by_name: 'Officer A',
    created_at: '2026-12-09T10:00:00Z',
    updated_at: '2026-12-09T10:00:00Z',
    submissions: [],
    conflicts: [],
    finalized_group_alerts: [],
    audit_history: [],
    ...overrides,
  };
}

describe('Phase 4 Cluster Context Verification UI', () => {
  const origGetGroup = apiClient.needsOfficer.getGroup;
  const origVerifyGroup = apiClient.needsOfficer.verifyAssessmentGroup;
  const origReviewGroup = apiClient.needsOfficer.reviewAssessmentGroup;

  beforeEach(() => {
    cleanup();
  });

  afterEach(() => {
    apiClient.needsOfficer.getGroup = origGetGroup;
    apiClient.needsOfficer.verifyAssessmentGroup = origVerifyGroup;
    apiClient.needsOfficer.reviewAssessmentGroup = origReviewGroup;
    cleanup();
  });

  test('getClusterEligibilityBadge never misrepresents stale or unverified clusters as AI-supported', () => {
    const unverified = getClusterEligibilityBadge({
      cluster_eligibility_state: 'candidate_cluster',
      is_ai_supported_cluster: false,
    });
    assert.equal(unverified.isAiSupported, false);
    assert.match(unverified.label, /Not AI Verified/i);

    const stale = getClusterEligibilityBadge({
      cluster_eligibility_state: 'verification_supported',
      is_ai_supported_cluster: true,
      ai_verification_stale: true,
    });
    assert.equal(stale.state, 'stale');
    assert.equal(stale.isAiSupported, false);

    const supported = getClusterEligibilityBadge({
      cluster_eligibility_state: 'verification_supported',
      is_ai_supported_cluster: true,
      ai_verification_stale: false,
    });
    assert.equal(supported.isAiSupported, true);
    assert.match(supported.label, /Human Review Required/i);
  });

  test('renders unverified deterministic cluster cleanly without misleading copy', async () => {
    apiClient.needsOfficer.getGroup = async () => makeGroupDetail();

    await act(async () => {
      renderWithContexts(
        <OfficerAssessmentGroupDetailPage params={Promise.resolve({ id: 'grp-p4' })} />
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('group-context-verification-panel'));
    });
    const badge = screen.getByTestId('group-detail-eligibility-badge');
    assert.match(badge.textContent || '', /Not AI Verified/i);
    assert.doesNotMatch(
      document.body.textContent || '',
      /Guaranteed match|Aid confirmed|Automatically approved|AI has decided|Verified delivery/i
    );
  });

  test('renders AI-supported evidence, stale warning, and human confirmation flow', async () => {
    apiClient.needsOfficer.getGroup = async () =>
      makeGroupDetail({
        cluster_eligibility_state: 'verification_supported',
        is_ai_supported_cluster: true,
        cluster_presentation_label: 'AI-Supported Candidate Cluster — Human Review Required',
        ai_verification_status: 'supported',
        ai_verified_at: '2026-12-09T11:00:00Z',
        ai_verification_explanation:
          'Both reports request food ration kits in Gosaba Block within 24 hours.',
        ai_supporting_factors: ['Matching food ration resource need'],
        ai_limitations: ['Confirm whether families overlap manually.'],
        ai_missing_context: ['Exact ward distribution point'],
        ai_recommended_action: 'keep_group',
      });

    apiClient.needsOfficer.reviewAssessmentGroup = async (_id, payload) =>
      makeGroupDetail({
        status: 'in_review',
        human_review_decision: payload.decision,
        cluster_eligibility_state:
          payload.decision === 'confirmed' ? 'human_confirmed' : 'human_rejected',
        cluster_presentation_label:
          payload.decision === 'confirmed' ? 'Human-Confirmed Cluster' : 'Human-Rejected Cluster',
        is_ai_supported_cluster: false,
        human_review_required: false,
      });

    await act(async () => {
      renderWithContexts(
        <OfficerAssessmentGroupDetailPage params={Promise.resolve({ id: 'grp-p4' })} />
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByText(/Both reports request food ration kits/i));
    });
    assert.ok(screen.getByText(/Matching food ration resource need/i));
    assert.ok(screen.getByText(/Confirm whether families overlap manually/i));

    fireEvent.click(screen.getByTestId('group-confirm-cluster-btn'));
    await waitFor(() => {
      assert.match(
        screen.getByTestId('group-detail-eligibility-badge').textContent || '',
        /Human-Confirmed Cluster/i
      );
    });
  });

  test('displays stale verification banner and keeps manual workflow intact on verification error', async () => {
    apiClient.needsOfficer.getGroup = async () =>
      makeGroupDetail({
        cluster_eligibility_state: 'stale',
        is_ai_supported_cluster: false,
        cluster_presentation_label: 'Stale Verification — Unverified Candidate Cluster',
        ai_verification_stale: true,
        ai_verification_explanation: 'Old explanation that must not display while stale.',
      });
    apiClient.needsOfficer.verifyAssessmentGroup = async () => {
      throw new Error('403 Forbidden: Branch scope restricted');
    };

    await act(async () => {
      renderWithContexts(
        <OfficerAssessmentGroupDetailPage params={Promise.resolve({ id: 'grp-p4' })} />
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('group-stale-warning'));
    });
    assert.equal(screen.queryByText(/Old explanation that must not display/i), null);

    fireEvent.click(screen.getByTestId('group-verify-context-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('group-inline-error'));
    });
    // Manual controls remain available even after verification error
    assert.ok(screen.getByTestId('group-confirm-cluster-btn'));
    assert.ok(screen.getByTestId('group-reject-cluster-btn'));
  });
});
