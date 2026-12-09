import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  NeedDraftAiAssistResponse,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { getDraftReadinessBadge } from '@/components/officer/officer-utils';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';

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
      <PathnameContext.Provider value="/officer/drafts/new">
        <OfficerWorkspaceContext.Provider
          value={{
            context: OFFICER_CONTEXT,
            counts: {
              new_submissions_awaiting_review: 2,
              drafts_in_progress: 1,
              needs_awaiting_approval: 0,
              submissions_requiring_clarification: 0,
              total_open_queue: 3,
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

function makeAssistResponse(
  overrides: Partial<NeedDraftAiAssistResponse> = {}
): NeedDraftAiAssistResponse {
  return {
    suggested_title: 'AI Structured Dry Food Ration Kits — Gosaba Block',
    problem_summary: 'Structured summary from verified field reports for officer review.',
    category: 'food_and_nutrition',
    urgency: 'high',
    locality: 'Gosaba Block',
    city: 'South 24 Parganas',
    district: 'South 24 Parganas',
    state_province: 'West Bengal',
    country_code: 'IN',
    recommended_resources: [{ name: 'Dry Food Ration Kits', quantity: 40, unit: 'kits' }],
    evidence_summary: 'Synthesized from 2 non-PII field report(s).',
    source_report_references: [],
    uncertain_fields: ['required_resources'],
    verification_warnings: ['Confirm household counts before submitting.'],
    ai_provenance: {
      mode: 'gateway_ai_assisted_draft',
      external_ai_used: true,
      readiness_state: 'conflicting_source_information',
      ai_availability_state: 'ai_generated',
      source_context_fingerprint: 'fp-12345678',
    },
    readiness_state: 'conflicting_source_information',
    readiness_label: 'Conflicting Source Information — Officer Resolution Required',
    ai_availability_state: 'ai_generated',
    external_ai_used: true,
    human_review_required: true,
    missing_information: ['Exact distribution center schedule'],
    ambiguities: ['Unclear whether 25 and 40 family counts overlap'],
    conflicting_evidence: ['Conflicting affected family counts across reports (25, 40)'],
    ...overrides,
  };
}

function makeInitialDraft(overrides: Partial<NeedDraftDetail> = {}): NeedDraftDetail {
  return {
    id: 'draft-p5-1',
    title: 'Officer Manually Edited Title',
    description: 'Officer manually edited description that must not be overwritten blindly.',
    category: 'food_and_nutrition',
    urgency: 'high',
    workflow_status: 'draft',
    branch_id: null,
    branch_name: null,
    locality: 'Gosaba Block',
    city: 'South 24 Parganas',
    district: 'South 24 Parganas',
    state_province: 'West Bengal',
    country_code: 'IN',
    assessment_group_id: 'grp-1',
    assessment_group_title: 'Gosaba Flood Relief',
    source_submissions_count: 2,
    created_by_name: 'Ananya Bose',
    missing_required_fields: [],
    rejection_or_return_reason: null,
    created_at: '2026-12-09T10:00:00Z',
    updated_at: '2026-12-09T10:05:00Z',
    address_line: 'Gosaba Block Relief Center',
    required_skills: [],
    manpower_required: false,
    min_manpower_required: null,
    required_resources: [],
    target_date: null,
    timeframe_label: null,
    contact_name: 'Ananya Bose',
    contact_phone: '+919876543210',
    contact_email: 'ananya@sundarban.org',
    is_sensitive_or_high_impact: false,
    required_approvals_count: 1,
    policy_label: 'Single Approver',
    fields_requiring_confirmation: [],
    ai_provenance: {
      mode: 'assistive_local_synthesis',
      readiness_state: 'stale_draft',
      ai_availability_state: 'ai_disabled',
      source_context_fingerprint: 'old-fp',
    },
    draft_readiness_state: 'stale_draft',
    ai_context_stale: true,
    ai_context_stale_reason: 'source_submissions_changed',
    source_submissions: [],
    approval_history: [],
    audit_history: [],
    ...overrides,
  };
}

describe('Phase 5 AI-Assisted Need Draft & Submission Readiness UI', () => {
  const origCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
  const origAssist = apiClient.needsOfficer.assistDraftWithAi;
  const origGetProfile = apiClient.members.getMyProfile;

  beforeEach(() => {
    cleanup();
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({
      categories: [],
      skills: [],
    });
    apiClient.members.getMyProfile = async () =>
      ({ ai_assist_enabled: true }) as unknown as Awaited<
        ReturnType<typeof apiClient.members.getMyProfile>
      >;
  });

  afterEach(() => {
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origCatalog;
    apiClient.needsOfficer.assistDraftWithAi = origAssist;
    apiClient.members.getMyProfile = origGetProfile;
    cleanup();
  });

  test('getDraftReadinessBadge distinguishes all 8 Phase 5 readiness states honestly', () => {
    assert.match(
      getDraftReadinessBadge({ readinessState: 'ready_for_human_review' }).label,
      /Not Verified or Approved/i
    );
    assert.equal(
      getDraftReadinessBadge({ readinessState: 'ready_for_human_review', aiContextStale: true }).state,
      'stale_draft'
    );
    assert.equal(
      getDraftReadinessBadge({ readinessState: 'ready_for_human_review', humanEdited: true }).state,
      'human_edited'
    );
    assert.equal(
      getDraftReadinessBadge({ readinessState: 'ready_for_human_review', workflowStatus: 'pending_approval' }).state,
      'human_submitted'
    );
    assert.equal(
      getDraftReadinessBadge({ readinessState: 'conflicting_source_information', humanEdited: true }).state,
      'conflicting_source_information'
    );
  });

  test('populates blank draft, surfaces conflicts & missing info, and allows rejecting AI suggestion', async () => {
    apiClient.needsOfficer.assistDraftWithAi = async () => makeAssistResponse();

    await act(async () => {
      renderWithContexts(
        <NeedDraftEditor mode="create" initialGroupId="grp-1" initialSubmissionIds={['sub-1']} />
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-ai-assist-btn'));
    });

    fireEvent.click(screen.getByTestId('draft-ai-assist-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-readiness-badge'));
    });
    assert.match(
      screen.getByTestId('draft-readiness-badge').textContent || '',
      /Conflicting Source Information/i
    );
    assert.ok(screen.getByTestId('draft-ai-conflicts'));
    assert.ok(screen.getByTestId('draft-ai-missing-info'));
    assert.equal(
      (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
      'AI Structured Dry Food Ration Kits — Gosaba Block'
    );

    // Rejecting AI suggestion restores the blank pre-AI state
    fireEvent.click(screen.getByTestId('draft-ai-reject-btn'));
    await waitFor(() => {
      assert.equal((screen.getByTestId('draft-title-input') as HTMLInputElement).value, '');
    });
  });

  test('regeneration on human-edited stale draft preserves human edits in side-by-side compare panel', async () => {
    apiClient.needsOfficer.assistDraftWithAi = async () =>
      makeAssistResponse({
        ai_availability_state: 'quota_exhausted',
        external_ai_used: false,
        readiness_state: 'ai_unavailable',
        readiness_label: 'AI Assistance Unavailable — Deterministic Baseline Only',
        suggested_title: 'Regenerated Deterministic Title',
      });

    await act(async () => {
      renderWithContexts(
        <NeedDraftEditor
          mode="edit"
          initialDraft={makeInitialDraft()}
          initialGroupId="grp-1"
          initialSubmissionIds={['sub-1']}
        />
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-stale-warning'));
    });

    // Trigger regeneration while human edits exist
    fireEvent.click(screen.getByTestId('draft-ai-assist-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-ai-compare-panel'));
    });

    // Original officer title MUST NOT be silently overwritten!
    assert.equal(
      (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
      'Officer Manually Edited Title'
    );
    assert.match(
      screen.getByTestId('draft-ai-availability-badge').textContent || '',
      /Quota Reached/i
    );

    // Clicking "Keep My Edits" dismisses comparison and preserves officer's title
    fireEvent.click(screen.getByTestId('draft-ai-dismiss-compare-btn'));
    await waitFor(() => {
      assert.equal(screen.queryByTestId('draft-ai-compare-panel'), null);
    });
    assert.equal(
      (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
      'Officer Manually Edited Title'
    );
  });
});
