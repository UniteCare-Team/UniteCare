import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  NeedDraftDetail,
  NeedIntakeAiExtractResponse,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';

const OFFICER_CONTEXT: OfficerContextResponse = {
  user_id: 'user-off-showcase',
  user_full_name: 'Ananya Bose',
  user_email: 'ananya@reliefkolkata.org',
  primary_actor_role: 'needs_officer',
  roles: ['needs_officer'],
  organization_id: 'org-1',
  organization_name: 'Kolkata Flood Relief NGO',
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
              new_submissions_awaiting_review: 0,
              drafts_in_progress: 0,
              needs_awaiting_approval: 0,
              submissions_requiring_clarification: 0,
              total_open_queue: 0,
              food_nutrition_count: 0,
              healthcare_medical_count: 0,
              critical_high_count: 0,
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

function makeExtractionResponse(
  overrides: Partial<NeedIntakeAiExtractResponse> = {}
): NeedIntakeAiExtractResponse {
  return {
    success: true,
    ai_availability_state: 'ai_generated',
    external_ai_used: true,
    human_review_required: true,
    provider_id: 'gemini',
    model_id: 'gemini-3.5-flash-lite',
    gateway_request_id: 'req-showcase-1',
    error_category: null,
    error_message: null,
    title: 'Flood Relief Food Packets — Kolkata Community Centre',
    category: 'food_and_nutrition',
    subcategory: 'Flood Food Relief',
    description:
      'Community centre in Kolkata requests 200 food packets for families affected by flooding within two days.',
    required_resources: [{ name: 'Food Packets', quantity: 200, unit: 'packets' }],
    address_line: 'Community centre',
    locality: null,
    city: 'Kolkata',
    district: null,
    state_province: null,
    pin_code: null,
    country_code: null,
    urgency: 'high',
    requested_deadline_text: 'within two days',
    target_date: null,
    beneficiary_description: 'Families affected by flooding',
    supporting_information: 'Requested via local community centre',
    missing_information: [
      'State / Province',
      'PIN / Postal code (if known)',
      'NGO coordination contact details (name & phone/email)',
    ],
    ambiguities: ["Exact calendar target date requires confirmation for 'within two days'"],
    validation_warnings: ['Verify dietary contents and exact family count.'],
    suggested_fields: [
      'title',
      'description',
      'category',
      'urgency',
      'address_line',
      'city',
      'required_resources',
      'timeframe_label',
    ],
    redacted_fields: [],
    ai_provenance: {
      task_id: 'need_intake_extraction',
      mode: 'gateway_ai_need_intake',
      external_ai_used: true,
      provider_id: 'gemini',
      model_id: 'gemini-3.5-flash-lite',
      requires_human_review: true,
    },
    ...overrides,
  };
}

describe('AI-Assisted NGO Need Intake Showcase UI', () => {
  const originalCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
  const originalExtract = apiClient.needsOfficer.extractNeedIntakeWithAi;
  const originalCreateDraft = apiClient.needsOfficer.createDraft;
  const originalSubmitDraft = apiClient.needsOfficer.submitDraft;
  const originalGetProfile = apiClient.members.getMyProfile;

  beforeEach(() => {
    window.localStorage.clear();
    apiClient.members.getMyProfile = async () =>
      ({ ai_assist_enabled: true }) as unknown as Awaited<
        ReturnType<typeof apiClient.members.getMyProfile>
      >;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({
      categories: [],
      skills: [],
    });
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.getCategoriesSkillsCatalog = originalCatalog;
    apiClient.needsOfficer.extractNeedIntakeWithAi = originalExtract;
    apiClient.needsOfficer.createDraft = originalCreateDraft;
    apiClient.needsOfficer.submitDraft = originalSubmitDraft;
    apiClient.members.getMyProfile = originalGetProfile;
  });

  test('extracts unstructured Kolkata requirement via AI, flags missing fields, lets officer edit, and requires explicit submit', async () => {
    const createPayloads: Array<Record<string, unknown>> = [];
    const submittedIds: string[] = [];

    apiClient.needsOfficer.extractNeedIntakeWithAi = async () => makeExtractionResponse();
    apiClient.needsOfficer.createDraft = async (payload) => {
      createPayloads.push(payload as unknown as Record<string, unknown>);
      return {
        id: 'need-showcase-1',
        title: payload.title,
        description: payload.description,
        category: payload.category || 'food_and_nutrition',
        urgency: payload.urgency || 'high',
        workflow_status: 'draft',
        branch_id: null,
        branch_name: null,
        locality: payload.locality || null,
        city: payload.city,
        district: payload.district || null,
        state_province: payload.state_province,
        country_code: payload.country_code || 'IN',
        assessment_group_id: null,
        assessment_group_title: null,
        source_submissions_count: 0,
        created_by_name: 'Ananya Bose',
        missing_required_fields: [],
        rejection_or_return_reason: null,
        created_at: '2026-12-10T20:30:00Z',
        updated_at: '2026-12-10T20:30:00Z',
        address_line: payload.address_line || null,
        pin_code: payload.pin_code || null,
        required_skills: [],
        manpower_required: false,
        min_manpower_required: null,
        required_resources: payload.required_resources || [],
        target_date: payload.target_date || null,
        timeframe_label: payload.timeframe_label || null,
        contact_name: payload.contact_name || null,
        contact_phone: payload.contact_phone || null,
        contact_email: payload.contact_email || null,
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard verification — one officer approval required.',
        fields_requiring_confirmation: [],
        ai_provenance: payload.ai_provenance || null,
        source_submissions: [],
        approval_history: [],
        audit_history: [],
      } as NeedDraftDetail;
    };
    apiClient.needsOfficer.submitDraft = async (id) => {
      submittedIds.push(id);
      return { id, workflow_status: 'pending_approval' } as NeedDraftDetail;
    };

    await act(async () => {
      renderEditor(<NeedDraftEditor mode="create" focusAiIntake />);
    });

    const intakeBox = screen.getByTestId('ai-need-intake-panel');
    assert.ok(intakeBox);

    fireEvent.change(screen.getByTestId('ai-intake-textarea'), {
      target: {
        value:
          'Our community centre in Kolkata needs 200 food packets for families affected by flooding. We need delivery within two days. Please arrange assistance.',
      },
    });
    fireEvent.click(screen.getByTestId('extract-with-ai-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('intake-ai-result-summary'));
    });

    assert.equal(
      (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
      'Flood Relief Food Packets — Kolkata Community Centre'
    );
    assert.equal((screen.getByTestId('draft-city-input') as HTMLInputElement).value, 'Kolkata');
    assert.ok(screen.getByTestId('intake-missing-info-box'));
    assert.ok(screen.getByTestId('intake-ambiguities-box'));
    assert.ok(screen.getByTestId('field-suggested-badge-title'));
    assert.equal(submittedIds.length, 0);

    // Officer reviews & overrides Title, completes State & Contact details
    fireEvent.change(screen.getByTestId('draft-title-input'), {
      target: { value: 'Confirmed Flood Food Packets — Ward 12 Kolkata' },
    });
    await waitFor(() => {
      assert.ok(screen.getByTestId('field-edited-badge-title'));
    });

    fireEvent.change(screen.getByTestId('draft-address-input'), {
      target: { value: 'Community Centre Hall B, Ward 12, Kolkata' },
    });
    fireEvent.change(screen.getByTestId('draft-state-input'), {
      target: { value: 'West Bengal' },
    });
    fireEvent.change(screen.getByTestId('draft-contact-name'), {
      target: { value: 'Ananya Bose' },
    });
    fireEvent.change(screen.getByTestId('draft-contact-phone'), {
      target: { value: '+919876543210' },
    });

    // Click Submit for Approval -> must require explicit confirmation modal checkbox first
    fireEvent.click(screen.getByTestId('submit-for-approval-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('final-review-modal'));
    });
    const confirmBtn = screen.getByTestId('confirm-final-submit-btn') as HTMLButtonElement;
    assert.equal(confirmBtn.disabled, true);
    fireEvent.click(screen.getByTestId('final-review-confirm-checkbox'));
    assert.equal(confirmBtn.disabled, false);
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      assert.equal(submittedIds.length, 1);
    });
    assert.equal(createPayloads.length, 1);
    assert.equal(createPayloads[0].title, 'Confirmed Flood Food Packets — Ward 12 Kolkata');
  });

  test('displays helpful error when AI quota is exhausted or unavailable without blocking manual form', async () => {
    apiClient.needsOfficer.extractNeedIntakeWithAi = async () =>
      makeExtractionResponse({
        success: false,
        external_ai_used: false,
        ai_availability_state: 'quota_exhausted',
        error_category: 'quota_exhausted',
        error_message:
          'Daily AI free-tier request quota is exhausted. Complete or edit the draft manually.',
      });

    await act(async () => {
      renderEditor(<NeedDraftEditor mode="create" />);
    });

    fireEvent.change(screen.getByTestId('ai-intake-textarea'), {
      target: {
        value: 'Community centre needs urgent medical kits and clean water packets.',
      },
    });
    fireEvent.click(screen.getByTestId('extract-with-ai-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('intake-ai-error'));
    });
    assert.match(screen.getByTestId('intake-ai-error').textContent || '', /quota/i);
    // Manual fields remain interactive
    assert.equal((screen.getByTestId('draft-title-input') as HTMLInputElement).disabled, false);
  });
});
