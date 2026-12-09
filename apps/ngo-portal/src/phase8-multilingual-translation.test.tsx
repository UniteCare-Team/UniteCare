import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  FieldSubmissionDetail,
  MultilingualTranslateResponse,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { MultilingualTranslationPanel } from '@/components/officer/MultilingualTranslationPanel';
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
  is_org_wide_scope: false,
  accessible_branches: [
    {
      id: 'branch-gosaba',
      name: 'Gosaba Branch',
      branch_code: 'GOS',
      is_headquarters: false,
      city: 'Gosaba',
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

function renderWithContexts(ui: React.ReactNode, pathname = '/officer/drafts/draft-1') {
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
      <PathnameContext.Provider value={pathname}>
        <OfficerWorkspaceContext.Provider
          value={{
            context: OFFICER_CONTEXT,
            counts: {
              new_submissions_awaiting_review: 1,
              drafts_in_progress: 1,
              needs_awaiting_approval: 0,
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
            selectedBranchId: 'branch-gosaba',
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

function makeTranslateResponse(
  overrides: Partial<MultilingualTranslateResponse> = {}
): MultilingualTranslateResponse {
  return {
    translation_state: 'translated_for_human_review',
    state_label: 'AI-Assisted Translation Ready — Human Review Required',
    ai_availability_state: 'available',
    external_ai_used: false,
    human_review_required: true,
    auto_applied: false,
    original_text: '60 families in Gosaba need 120 liters of clean drinking water.',
    minimized_source_text: '60 families in Gosaba need 120 liters of clean drinking water.',
    translated_text: 'গোসাবা ব্লকে 60 টি পরিবার 120 লিটার পরিষ্কার পানীয় জল চাইছে।',
    requested_source_language: 'en',
    detected_source_language: 'en',
    target_language: 'bn',
    confidence_level: 'high',
    preserved_tokens: ['60', '120'],
    redacted_fields: [],
    warnings: ['Verify translated terms, units, and quantities manually.'],
    missing_context: [],
    source_context_fingerprint: 'fp-phase8-1',
    stale: false,
    stale_reason: null,
    provenance: { task_id: 'multilingual_translation' },
    ...overrides,
  };
}

describe('Phase 8 Multilingual Translation UI Safeguards', () => {
  let originalTranslate: typeof apiClient.needsOfficer.translateOperationalText;

  beforeEach(() => {
    originalTranslate = apiClient.needsOfficer.translateOperationalText;
    window.localStorage.clear();
    window.localStorage.setItem('unitecare_ngo_portal_ai_assist_enabled', 'true');
  });

  afterEach(() => {
    apiClient.needsOfficer.translateOperationalText = originalTranslate;
    window.localStorage.clear();
    cleanup();
  });

  test('displays original and translated text separately and requires human confirmation before copying', async () => {
    const applied: string[] = [];
    apiClient.needsOfficer.translateOperationalText = async () => makeTranslateResponse();

    render(
      <MultilingualTranslationPanel
        needId="draft-1"
        branchId="branch-gosaba"
        sourceText="60 families in Gosaba need 120 liters of clean drinking water."
        aiAssistEnabled={true}
        onCopyOrUseTranslation={(t) => applied.push(t)}
      />
    );

    fireEvent.change(screen.getByTestId('translation-target-language-select'), {
      target: { value: 'bn' },
    });
    fireEvent.click(screen.getByTestId('translate-operational-text-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('translation-translated-text'));
    });

    assert.equal(
      screen.getByTestId('translation-original-text').textContent,
      '60 families in Gosaba need 120 liters of clean drinking water.'
    );
    assert.ok(
      screen
        .getByTestId('translation-translated-text')
        .textContent?.includes('গোসাবা ব্লকে 60 টি পরিবার')
    );
    assert.ok(
      screen
        .getByTestId('translation-state-badge')
        .textContent?.includes('Human Review Required')
    );

    // Original text is NEVER auto-replaced
    assert.equal(applied.length, 0);

    fireEvent.click(screen.getByTestId('use-translation-btn'));
    assert.equal(applied.length, 1);
    assert.ok(applied[0].includes('গোসাবা ব্লকে 60 টি পরিবার'));
  });

  test('handles AI-disabled, unavailable, authorization error, and live source edit staleness cleanly', async () => {
    const { rerender } = render(
      <MultilingualTranslationPanel
        needId="draft-1"
        sourceText="Need 25 ration kits."
        aiAssistEnabled={false}
        persistedStale={true}
        persistedStaleReason="need_draft_updated"
      />
    );

    assert.equal(
      (screen.getByTestId('translate-operational-text-btn') as HTMLButtonElement).disabled,
      true
    );
    assert.ok(screen.getByTestId('translation-persisted-stale-banner'));

    // Unavailable state from gateway
    apiClient.needsOfficer.translateOperationalText = async () =>
      makeTranslateResponse({
        translation_state: 'ai_unavailable',
        state_label: 'AI Translation Unavailable — Original Text Preserved',
        ai_availability_state: 'quota_exhausted',
        translated_text: null,
        warnings: ['Free-tier daily quota exhausted.'],
      });

    rerender(
      <MultilingualTranslationPanel
        needId="draft-1"
        sourceText="Need 25 ration kits."
        aiAssistEnabled={true}
      />
    );
    fireEvent.click(screen.getByTestId('translate-operational-text-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('translation-unavailable-text'));
    });

    // Successful translation then live edit to sourceText marks result stale without overwriting
    apiClient.needsOfficer.translateOperationalText = async () =>
      makeTranslateResponse({
        original_text: 'Need 25 ration kits.',
      });
    fireEvent.click(screen.getByTestId('translate-operational-text-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('translation-translated-text'));
    });

    rerender(
      <MultilingualTranslationPanel
        needId="draft-1"
        sourceText="Need 40 ration kits updated."
        aiAssistEnabled={true}
      />
    );
    assert.ok(screen.getByTestId('translation-stale-warning'));

    // Authorization / network failure displays safe error banner
    apiClient.needsOfficer.translateOperationalText = async () => {
      throw new Error('Forbidden branch access');
    };
    fireEvent.click(screen.getByTestId('translate-operational-text-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('translation-error-banner'));
    });
  });

  test('NeedDraftEditor and NeedInvestigationWorkspace mount MultilingualTranslationPanel without auto-replacing text', async () => {
    const draft: NeedDraftDetail = {
      id: 'draft-branch-1',
      title: 'Gosaba Ration Draft',
      description: '30 households need dry food rations.',
      category: 'food_and_nutrition',
      urgency: 'high',
      workflow_status: 'draft',
      missing_required_fields: [],
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      branch_id: 'branch-gosaba',
      branch_name: 'Gosaba Branch',
      required_skills: [],
      manpower_required: false,
      required_resources: [],
      is_sensitive_or_high_impact: false,
      required_approvals_count: 1,
      policy_label: 'Standard single approval',
      fields_requiring_confirmation: [],
      source_submissions_count: 1,
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_by_name: 'Ananya Bose',
      created_at: '2026-12-09T10:00:00Z',
      updated_at: '2026-12-09T10:05:00Z',
      translation_stale: true,
      translation_stale_reason: 'need_draft_updated',
    };

    renderWithContexts(<NeedDraftEditor mode="edit" initialDraft={draft} />);

    await waitFor(() => {
      assert.ok(screen.getByTestId('multilingual-translation-panel'));
    });
    assert.ok(screen.getByTestId('translation-persisted-stale-banner'));
    cleanup();

    const submission: FieldSubmissionDetail = {
      id: 'sub-branch-1',
      title: 'গোসাবা রিপোর্ট',
      short_description: '60 families need water.',
      description: 'গোসাবা ব্লকে 60 টি পরিবার পরিষ্কার পানীয় জল চাইছে।',
      submitter_user_id: 'vol-1',
      submitter_name: 'Field Worker',
      submitter_role: 'volunteer',
      organization_id: 'org-1',
      organization_name: 'Sundarban Relief',
      branch_id: 'branch-gosaba',
      branch_name: 'Gosaba Branch',
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      category: 'disaster_relief',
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
      status: 'under_review',
      submitted_at: '2026-12-09T10:00:00Z',
      updated_at: '2026-12-09T10:05:00Z',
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
      translation_stale: false,
    };

    renderWithContexts(
      <NeedInvestigationWorkspace
        submission={submission}
        activeTab="overview"
        onTabChange={() => {}}
        onUpdated={async () => {}}
      />,
      '/officer/submissions/sub-branch-1'
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('multilingual-translation-panel'));
    });
  });
});
