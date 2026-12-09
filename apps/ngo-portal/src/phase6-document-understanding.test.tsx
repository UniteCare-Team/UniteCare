import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type { FieldSubmissionDetail, OfficerContextResponse } from '@unitecare/api-client';

import { apiClient } from '@/lib/api';
import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { getUnderstandingStateBadge } from '@/components/officer/officer-utils';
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

function renderWorkspace(ui: React.ReactNode) {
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
      <PathnameContext.Provider value="/officer/submissions/sub-p6">
        <OfficerWorkspaceContext.Provider
          value={{
            context: OFFICER_CONTEXT,
            counts: {
              new_submissions_awaiting_review: 1,
              drafts_in_progress: 0,
              needs_awaiting_approval: 0,
              submissions_requiring_clarification: 0,
              total_open_queue: 1,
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

function makeSubmission(overrides: Partial<FieldSubmissionDetail> = {}): FieldSubmissionDetail {
  return {
    id: 'sub-p6',
    title: 'Flood Dry Ration Request — Gosaba Block',
    short_description: '35 households need ration kits.',
    description: 'Heavy flooding affected 35 families in Gosaba Block; ration kits requested.',
    submitter_user_id: 'rep-1',
    submitter_name: 'Field Worker A',
    submitter_role: 'field_reporter',
    organization_id: 'org-1',
    organization_name: 'Sundarban Relief',
    branch_id: 'br-1',
    branch_name: 'Gosaba Branch',
    locality: 'Gosaba Block',
    city: 'South 24 Parganas',
    district: 'South 24 Parganas',
    state_province: 'West Bengal',
    country_code: 'IN',
    address_line: null,
    affected_people_count: 140,
    affected_families_count: 35,
    urgency: 'high',
    category: 'food_and_nutrition',
    status: 'submitted',
    verification_state: 'unverified',
    duplicate_review_state: 'pending_review',
    clinical_review_status: 'not_required',
    workflow_stage: 'incoming_triage',
    is_follow_up: false,
    attachment_count: 0,
    submitted_at: '2026-07-12T09:00:00Z',
    updated_at: '2026-07-12T09:00:00Z',
    attachments: [],
    assessment_group_ids: [],
    audit_history: [],
    ai_extraction_result: null,
    ai_understanding_state: null,
    ai_understanding_stale: false,
    ai_understanding_stale_reason: null,
    ai_understanding_provenance: null,
    ...overrides,
  };
}

describe('Phase 6 NGO Document & Field-Report Understanding UI', () => {
  let originalUnderstand: typeof apiClient.needsOfficer.understandSubmission;

  beforeEach(() => {
    originalUnderstand = apiClient.needsOfficer.understandSubmission;
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.understandSubmission = originalUnderstand;
  });

  test('getUnderstandingStateBadge returns honest human-review labels and never claims verified or approved', () => {
    const states = [
      'understood_for_human_review',
      'needs_clarification',
      'conflicting_information',
      'insufficient_or_unreadable',
      'ocr_unavailable',
      'privacy_blocked',
      'ai_unavailable',
      'stale_extraction',
      'human_reviewed',
    ] as const;

    for (const s of states) {
      const badge = getUnderstandingStateBadge({ state: s });
      assert.ok(badge.label.length > 0);
      assert.ok(badge.style.length > 0);
      assert.ok(
        !/officially\s+verified|already\s+approved|auto[-\s]?approved|guaranteed/i.test(
          badge.label
        ),
        `Badge label "${badge.label}" must not imply official verification or approval`
      );
    }
    const readyBadge = getUnderstandingStateBadge({ state: 'understood_for_human_review' });
    assert.match(readyBadge.label, /Not Verified or Approved/i);
  });

  test('NeedInvestigationWorkspace invokes understandSubmission on demand without altering manual review flow', async () => {
    const sub = makeSubmission();
    let calledWithId = '';
    let updatedSubmission: FieldSubmissionDetail | null = null;

    apiClient.needsOfficer.understandSubmission = async (id) => {
      calledWithId = id;
      return makeSubmission({
        ai_extraction_result: {
          summary: '35 households need dry food ration kits in Gosaba Block.',
          suggested_category: 'food_and_nutrition',
          _phase6_meta: { task_id: 'field_report_understanding' },
        },
        ai_understanding_state: 'understood_for_human_review',
        ai_understanding_stale: false,
        ai_understanding_provenance: {
          task_id: 'field_report_understanding',
          human_review_required: true,
          missing_fields: [],
          conflicting_statements: [],
        },
      });
    };

    renderWorkspace(
      <NeedInvestigationWorkspace
        submission={sub}
        activeTab="overview"
        onTabChange={() => {}}
        onUpdated={(next) => {
          updatedSubmission = next;
        }}
      />
    );

    const btn = screen.getByTestId('submission-run-understanding-btn');
    assert.ok(btn);
    fireEvent.click(btn);

    await waitFor(() => {
      assert.equal(calledWithId, 'sub-p6');
      assert.ok(updatedSubmission);
      assert.equal(updatedSubmission?.ai_understanding_state, 'understood_for_human_review');
    });
  });

  test('renders stale warning, conflicts, missing fields, hides _phase6_meta key, and preserves Accept/Edit/Reject controls', () => {
    const sub = makeSubmission({
      ai_extraction_result: {
        summary: '35 households need dry food ration kits.',
        _phase6_meta: {
          task_id: 'field_report_understanding',
          stale: true,
        },
      },
      ai_understanding_state: 'conflicting_information',
      ai_understanding_stale: true,
      ai_understanding_stale_reason: 'source_or_attachment_changed',
      ai_understanding_provenance: {
        task_id: 'field_report_understanding',
        human_review_required: true,
        conflicting_statements: ['Report mentions 35 kits while sheet states 50 kits.'],
        missing_fields: ['storage_capacity'],
      },
    });

    renderWorkspace(
      <NeedInvestigationWorkspace
        submission={sub}
        activeTab="overview"
        onTabChange={() => {}}
        onUpdated={() => {}}
      />
    );

    assert.ok(screen.getByTestId('ai-suggestions-panel'));
    assert.ok(screen.getByTestId('understanding-state-badge'));
    assert.ok(screen.getByTestId('understanding-stale-warning'));
    assert.ok(screen.getByTestId('understanding-conflicts-box'));
    assert.ok(screen.getByTestId('understanding-missing-box'));
    assert.ok(screen.getByText(/35 kits while sheet states 50 kits/));
    assert.ok(screen.getByText(/storage_capacity/));

    // Internal _phase6_meta metadata key must NEVER be rendered as an editable field row
    assert.equal(screen.queryByText(/phase6 meta/i), null);
    assert.equal(screen.queryByTestId('ai-accept-_phase6_meta'), null);

    // Per-field officer review buttons remain intact for actual extracted fields
    assert.ok(screen.getByRole('button', { name: /Accept/i }));
    assert.ok(screen.getByRole('button', { name: /Save Edit/i }));
    assert.ok(screen.getAllByRole('button', { name: /Reject/i }).length >= 1);
  });

  test('displays honest unavailable state banner when AI is disabled or privacy-blocked', () => {
    const sub = makeSubmission({
      ai_extraction_result: {
        summary: 'Automatic AI understanding did not run; review the original source submission manually.',
        _phase6_meta: {
          task_id: 'field_report_understanding',
          understanding_state: 'privacy_blocked',
        },
      },
      ai_understanding_state: 'privacy_blocked',
      ai_understanding_stale: false,
      ai_understanding_provenance: {
        task_id: 'field_report_understanding',
        ai_availability_state: 'privacy_blocked',
        human_review_required: true,
      },
    });

    renderWorkspace(
      <NeedInvestigationWorkspace
        submission={sub}
        activeTab="overview"
        onTabChange={() => {}}
        onUpdated={() => {}}
      />
    );

    const badge = screen.getByTestId('understanding-state-badge');
    assert.match(badge.textContent || '', /Privacy-Restricted.*Blocked/i);
  });
});
