import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  MultilingualTranslateResponse,
  NeedDraftAiAssistResponse,
  NeedDraftCreateInput,
  NeedDraftDetail,
  NeedDraftUpdateInput,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';
import { MultilingualTranslationPanel } from '@/components/officer/MultilingualTranslationPanel';

const OFFICER_CONTEXT: OfficerContextResponse = {
  user_id: 'user-mt05',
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
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      contact_email: 'gosaba@sundarban.org',
      contact_phone: '+919800001122',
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

function renderEditor(ui: React.ReactNode) {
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

function makeDeterministicFallbackAssist(
  overrides: Partial<NeedDraftAiAssistResponse> = {}
): NeedDraftAiAssistResponse {
  return {
    suggested_title: 'Gosaba Ward 2 Dry Food Rations',
    problem_summary:
      '- Gosaba Ward 2 Flood Ration Request (Gosaba Ward 2, South 24 Parganas): 35 families need dry rice and lentils.',
    category: 'food_and_nutrition',
    urgency: 'high',
    locality: 'Gosaba Ward 2',
    city: 'South 24 Parganas',
    district: 'South 24 Parganas',
    state_province: 'West Bengal',
    pin_code: '743370',
    country_code: 'IN',
    recommended_resources: [
      { name: 'Emergency Food Ration Kits', quantity: 35, unit: 'kits' },
    ],
    evidence_summary: 'Synthesized from 1 non-PII field report(s).',
    source_report_references: [],
    uncertain_fields: ['required_resources'],
    verification_warnings: [],
    ai_provenance: {
      task_id: 'need_draft_assistance',
      mode: 'assistive_local_synthesis',
      external_ai_used: false,
      ai_availability_state: 'ai_disabled',
      readiness_state: 'ai_unavailable',
      suggested_fields: [
        'title',
        'description',
        'category',
        'urgency',
        'locality',
        'city',
        'district',
        'state_province',
        'pin_code',
        'required_resources',
      ],
    },
    readiness_state: 'ai_unavailable',
    readiness_label: 'AI Assistance Unavailable — Deterministic Baseline Only',
    ai_availability_state: 'ai_disabled',
    external_ai_used: false,
    human_review_required: true,
    missing_information: [],
    ambiguities: [],
    conflicting_evidence: [],
    source_context_fingerprint: 'fp-mt05',
    ...overrides,
  };
}

describe('Post-MT-05 Stabilization UI Regression Tests (BUG-MT05-01 through BUG-MT05-05)', () => {
  let origAssist: typeof apiClient.needsOfficer.assistDraftWithAi;
  let origCreate: typeof apiClient.needsOfficer.createDraft;
  let origUpdate: typeof apiClient.needsOfficer.updateDraft;
  let origTranslate: typeof apiClient.needsOfficer.translateOperationalText;
  let origCatalog: typeof apiClient.needsOfficer.getCategoriesSkillsCatalog;
  let origGetProfile: typeof apiClient.members.getMyProfile;

  beforeEach(() => {
    origAssist = apiClient.needsOfficer.assistDraftWithAi;
    origCreate = apiClient.needsOfficer.createDraft;
    origUpdate = apiClient.needsOfficer.updateDraft;
    origTranslate = apiClient.needsOfficer.translateOperationalText;
    origCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
    origGetProfile = apiClient.members.getMyProfile;

    window.localStorage.clear();
    window.localStorage.setItem('unitecare.ngo_portal.ai_assist_enabled.v1', 'true');
    apiClient.members.getMyProfile = async () =>
      ({
        user_id: 'user-mt05',
        full_name: 'Ananya Bose',
        ai_assist_enabled: true,
      }) as never;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({
      categories: [],
    });
  });

  afterEach(() => {
    apiClient.needsOfficer.assistDraftWithAi = origAssist;
    apiClient.needsOfficer.createDraft = origCreate;
    apiClient.needsOfficer.updateDraft = origUpdate;
    apiClient.needsOfficer.translateOperationalText = origTranslate;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origCatalog;
    apiClient.members.getMyProfile = origGetProfile;
    window.localStorage.clear();
    cleanup();
  });

  test('BUG-MT05-01 & BUG-MT05-05: fallback keeps description clean, shows separate notice, marks suggested fields, and protects human edits', async () => {
    apiClient.needsOfficer.assistDraftWithAi = async () => makeDeterministicFallbackAssist();

    renderEditor(
      <NeedDraftEditor mode="create" initialSubmissionIds={['sub-mt05-1']} />
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-ai-assist-btn'));
    });

    fireEvent.click(screen.getByTestId('draft-ai-assist-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-deterministic-fallback-notice'));
    });

    // BUG-MT05-01: Description textarea has clean operational text only (no AI review notice)
    const descEl = screen.getByTestId('draft-description-input') as HTMLTextAreaElement;
    assert.ok(descEl.value.includes('35 families need dry rice and lentils.'));
    assert.ok(!descEl.value.includes('[AI-suggested draft summary'));
    assert.ok(!descEl.value.includes('AI assistance is unavailable'));

    // Separate non-content fallback notice is rendered in AI Assist section
    assert.ok(
      screen
        .getByTestId('draft-deterministic-fallback-notice')
        .textContent?.includes('deterministic fallback')
    );

    // BUG-MT05-05: Populated fields show clear "Suggested — Review Required" indicators
    assert.ok(screen.getByTestId('field-suggested-badge-title'));
    assert.ok(screen.getByTestId('field-suggested-badge-description'));
    assert.ok(screen.getByTestId('field-suggested-badge-pin_code'));
    assert.ok(screen.getByTestId('field-suggested-badge-urgency'));
    assert.ok(screen.getByTestId('field-suggested-badge-category'));

    // Editing a suggested field transitions it to "Edited by Officer"
    fireEvent.change(descEl, {
      target: { value: 'Officer verified: 35 households need 35 dry ration kits.' },
    });
    assert.equal(screen.queryByTestId('field-suggested-badge-description'), null);
    assert.ok(screen.getByTestId('field-edited-badge-description'));

    // Subsequent assist does NOT silently overwrite officer edits — shows compare panel
    apiClient.needsOfficer.assistDraftWithAi = async () =>
      makeDeterministicFallbackAssist({
        problem_summary: 'Regenerated fallback description that must not overwrite.',
        locality: 'Updated Ward',
      });
    fireEvent.click(screen.getByTestId('draft-ai-assist-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-ai-compare-panel'));
    });
    assert.equal(
      descEl.value,
      'Officer verified: 35 households need 35 dry ration kits.'
    );

    // Clicking "Fill Empty Fields Only" keeps officer-edited description intact
    fireEvent.click(screen.getByTestId('draft-ai-apply-empty-btn'));
    assert.equal(
      descEl.value,
      'Officer verified: 35 households need 35 dry ration kits.'
    );
  });

  test('BUG-MT05-04: PIN code field validates Indian 6-digit format, persists on create/update, shows in preview, and hydrates on reopen', async () => {
    const createdPayloads: NeedDraftCreateInput[] = [];
    const updatedPayloads: NeedDraftUpdateInput[] = [];

    apiClient.needsOfficer.createDraft = async (input) => {
      createdPayloads.push(input);
      return {
        id: 'draft-created-1',
        title: input.title,
        description: input.description || '',
        category: input.category || 'healthcare',
        urgency: input.urgency || 'medium',
        workflow_status: 'draft',
        locality: input.locality || null,
        city: input.city || '',
        district: input.district || null,
        state_province: input.state_province || '',
        pin_code: input.pin_code || null,
        country_code: input.country_code || 'IN',
        required_skills: [],
        manpower_required: false,
        required_resources: [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard',
        fields_requiring_confirmation: [],
        source_submissions_count: 0,
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_by_name: 'Ananya Bose',
        missing_required_fields: [],
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:00:00Z',
      };
    };

    renderEditor(<NeedDraftEditor mode="create" />);

    fireEvent.change(screen.getByTestId('draft-title-input'), {
      target: { value: 'Gosaba Drinking Water Supply' },
    });
    fireEvent.change(screen.getByTestId('draft-description-input'), {
      target: { value: '40 families urgently require clean drinking water.' },
    });
    fireEvent.change(screen.getByTestId('draft-address-input'), {
      target: { value: 'Near Gosaba Jetty' },
    });
    fireEvent.change(screen.getByTestId('draft-city-input'), {
      target: { value: 'South 24 Parganas' },
    });
    fireEvent.change(screen.getByTestId('draft-state-input'), {
      target: { value: 'West Bengal' },
    });

    // Invalid Indian PIN is rejected before save
    const pinInput = screen.getByTestId('draft-pin-code-input') as HTMLInputElement;
    fireEvent.change(pinInput, { target: { value: '01234' } });
    fireEvent.click(screen.getByTestId('save-draft-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('draft-pin-code-error'));
    });
    assert.equal(createdPayloads.length, 0);

    // Valid 6-digit Indian PIN persists cleanly and renders in Preview modal
    fireEvent.change(pinInput, { target: { value: '743370' } });
    fireEvent.click(screen.getByTestId('preview-need-draft-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('preview-location-text'));
    });
    assert.ok(
      screen.getByTestId('preview-location-text').textContent?.includes('PIN 743370')
    );

    // Close preview and save draft
    fireEvent.click(screen.getByLabelText('Close review modal'));
    fireEvent.click(screen.getByTestId('save-draft-btn'));
    await waitFor(() => {
      assert.equal(createdPayloads.length, 1);
    });
    assert.equal(createdPayloads[0].pin_code, '743370');

    // Reopen existing draft hydrates pin_code and updates cleanly
    cleanup();
    const reopenedDraft: NeedDraftDetail = {
      id: 'draft-reopen-1',
      title: 'Gosaba Drinking Water Supply',
      description: '40 families urgently require clean drinking water.',
      category: 'disaster_relief',
      urgency: 'high',
      workflow_status: 'draft',
      address_line: 'Near Gosaba Jetty',
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      district: 'South 24 Parganas',
      state_province: 'West Bengal',
      pin_code: '743370',
      country_code: 'IN',
      required_skills: [],
      manpower_required: false,
      required_resources: [],
      is_sensitive_or_high_impact: false,
      required_approvals_count: 1,
      policy_label: 'Standard',
      fields_requiring_confirmation: [],
      source_submissions_count: 1,
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_by_name: 'Ananya Bose',
      missing_required_fields: [],
      created_at: '2026-12-10T00:00:00Z',
      updated_at: '2026-12-10T00:00:00Z',
    };
    apiClient.needsOfficer.updateDraft = async (_id, input) => {
      updatedPayloads.push(input);
      return { ...reopenedDraft, pin_code: input.pin_code || null };
    };

    renderEditor(<NeedDraftEditor mode="edit" initialDraft={reopenedDraft} />);
    const reopenedPin = screen.getByTestId('draft-pin-code-input') as HTMLInputElement;
    assert.equal(reopenedPin.value, '743370');

    fireEvent.change(reopenedPin, { target: { value: '743371' } });
    fireEvent.click(screen.getByTestId('save-draft-btn'));
    await waitFor(() => {
      assert.equal(updatedPayloads.length, 1);
    });
    assert.equal(updatedPayloads[0].pin_code, '743371');
  });

  test('BUG-MT05-02 & BUG-MT05-03: unavailable translation shows honest heading, preserves original verbatim, and permits manual human translation', async () => {
    const appliedTexts: string[] = [];
    const originalText = '35 families in Gosaba Ward 4 need clean drinking water.';

    const unavailableResp: MultilingualTranslateResponse = {
      translation_state: 'ai_unavailable',
      state_label: 'AI Translation Unavailable — Original Text Preserved',
      ai_availability_state: 'disabled',
      external_ai_used: false,
      human_review_required: true,
      auto_applied: false,
      original_text: originalText,
      minimized_source_text: originalText,
      translated_text: null,
      requested_source_language: 'en',
      detected_source_language: 'en',
      target_language: 'bn',
      confidence_level: 'low',
      preserved_tokens: ['35'],
      redacted_fields: [],
      warnings: [
        'AI multilingual translation is disabled by backend configuration. Original text remains intact.',
      ],
      missing_context: [],
      source_context_fingerprint: 'fp-disabled-1',
      stale: false,
      stale_reason: null,
      provenance: { task_id: 'multilingual_translation', mode: 'ai_disabled' },
    };
    apiClient.needsOfficer.translateOperationalText = async () => unavailableResp;

    render(
      <MultilingualTranslationPanel
        needId="draft-1"
        sourceText={originalText}
        aiAssistEnabled={true}
        onCopyOrUseTranslation={(t) => appliedTexts.push(t)}
      />
    );

    fireEvent.change(screen.getByTestId('translation-target-language-select'), {
      target: { value: 'bn' },
    });
    fireEvent.click(screen.getByTestId('translate-operational-text-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('translation-unavailable-text'));
    });

    // BUG-MT05-03: Heading MUST say Translation Unavailable — NEVER AI-Assisted Translation
    const headingText = screen.getByTestId('translation-result-heading').textContent || '';
    assert.ok(headingText.includes('Translation Unavailable'));
    assert.ok(!headingText.includes('AI-Assisted Translation'));
    assert.equal(screen.queryByTestId('translation-translated-text'), null);
    assert.equal(screen.queryByTestId('use-translation-btn'), null);

    // BUG-MT05-02: Original text preserved verbatim with zero notices appended
    assert.equal(
      screen.getByTestId('translation-original-text').textContent,
      originalText
    );

    // Manual translation textarea starts empty (never pre-filled with status notices or original text)
    const manualInput = screen.getByTestId('manual-translation-input') as HTMLTextAreaElement;
    assert.equal(manualInput.value, '');

    // Officer enters a clean human translation and explicitly applies it
    const humanBengali = 'গোসাবা ওয়ার্ড ৪-এর ৩৫টি পরিবারের পরিষ্কার পানীয় জল প্রয়োজন।';
    fireEvent.change(manualInput, { target: { value: humanBengali } });
    fireEvent.click(screen.getByTestId('use-manual-translation-btn'));

    assert.equal(appliedTexts.length, 1);
    assert.equal(appliedTexts[0], humanBengali);
    assert.equal(
      screen.getByTestId('translation-original-text').textContent,
      originalText
    );
  });
});
