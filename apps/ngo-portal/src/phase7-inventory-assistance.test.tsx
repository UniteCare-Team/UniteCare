import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  InventoryAssistanceResponse,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';

import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { InventoryAssistancePanel } from '@/components/officer/InventoryAssistancePanel';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';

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
      <PathnameContext.Provider value="/officer/drafts/draft-1">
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

function makeInventoryResponse(
  overrides: Partial<InventoryAssistanceResponse> = {}
): InventoryAssistanceResponse {
  return {
    assistance_state: 'recommended_for_human_review',
    state_label: 'Catalog Suggestions Ready — Officer Review Required (Stock Not Checked)',
    ai_availability_state: 'ai_generated',
    external_ai_used: true,
    catalog_verified: true,
    stock_verified: false,
    stock_verification_note:
      'Availability has not been checked. No live warehouse stock ledger exists; verify physical stock manually.',
    human_review_required: true,
    catalog_version: '2026.12.v1',
    catalog_fingerprint: 'fp-cat-123',
    source_context_fingerprint: 'fp-ctx-123',
    recommendations: [
      {
        catalog_code: 'food_dry_ration_pack',
        kind: 'item',
        label: 'Dry Ration Staple Pack (Rice, Dal, Cooking Oil)',
        recommended_quantity: 25,
        unit: 'kits',
        reason: 'Matches 25 flood-affected households in Gosaba.',
        confidence_level: 'medium',
        kit_components: [],
        requires_cold_chain: false,
        requires_clinical_oversight: false,
        requires_human_confirmation: true,
        catalog_verified: true,
        stock_verified: false,
      },
    ],
    incompatible_items: [],
    commitment_snapshot: [],
    missing_context: [],
    warnings: ['Confirm physical stock availability manually.'],
    rationale: 'Catalog-grounded dry ration recommendation.',
    stale: false,
    stale_reason: null,
    provenance: { task_id: 'inventory_assistance' },
    ...overrides,
  };
}

describe('Phase 7 NGO Portal Inventory Assistance UI', () => {
  const origRecommend = apiClient.needsOfficer.recommendInventory;
  const origGetCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;

  beforeEach(() => {
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({
      categories: [],
      skill_catalog: [],
    });
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.recommendInventory = origRecommend;
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origGetCatalog;
  });

  test('displays catalog-verified recommendations with Stock Not Checked badge, never misleading labels, and requires human click to add', async () => {
    const added: Array<{ name: string; quantity: number; unit: string }> = [];
    let sentBranchId: string | null | undefined = null;

    apiClient.needsOfficer.recommendInventory = async (payload) => {
      sentBranchId = payload.branch_id;
      return makeInventoryResponse({
        incompatible_items: [
          {
            catalog_code: 'food_cooked_meal_box',
            label: 'Cooked Community Meal Box',
            reason: 'Do not double-count cooked meals with long-term dry ration packs.',
          },
        ],
        missing_context: ['storage_capacity'],
      });
    };

    render(
      <InventoryAssistancePanel
        needId="draft-1"
        branchId="branch-gosaba"
        category="food_and_nutrition"
        urgency="high"
        operationalSummary="25 flood-affected families need food supplies."
        aiAssistEnabled={true}
        onAddResource={(item) => added.push(item)}
      />
    );

    fireEvent.click(screen.getByTestId('inventory-assist-recommend-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('inventory-assist-result'));
    });

    assert.equal(sentBranchId, 'branch-gosaba');
    assert.ok(screen.getByTestId('inventory-catalog-verified-badge'));
    assert.ok(screen.getByTestId('inventory-stock-not-checked-badge'));
    assert.ok(screen.getByTestId('inventory-assist-incompatibilities'));
    assert.ok(screen.getByTestId('inventory-assist-missing-context'));

    // Never show misleading availability labels
    const containerText = screen.getByTestId('inventory-assistance-panel').textContent || '';
    assert.equal(/\bIn Stock\b/i.test(containerText), false);
    assert.equal(/\bVerified Stock\b/i.test(containerText), false);
    assert.equal(/\bGuaranteed\b/i.test(containerText), false);

    // No automatic mutation before human confirmation
    assert.equal(added.length, 0);

    fireEvent.click(screen.getByTestId('inventory-add-btn-food_dry_ration_pack'));
    assert.deepEqual(added, [
      {
        name: 'Dry Ration Staple Pack (Rice, Dal, Cooking Oil)',
        quantity: 25,
        unit: 'kits',
      },
    ]);
  });

  test('renders AI-disabled, empty/insufficient context, stale, and API error states honestly', async () => {
    const added: Array<{ name: string; quantity: number; unit: string }> = [];

    const { rerender } = render(
      <InventoryAssistancePanel
        branchId="branch-gosaba"
        category="food_and_nutrition"
        urgency="medium"
        operationalSummary="Field supplies needed."
        aiAssistEnabled={false}
        persistedStale={true}
        persistedStaleReason="verified_catalog_updated"
        onAddResource={(item) => added.push(item)}
      />
    );

    assert.ok(screen.getByTestId('inventory-assist-disabled-banner'));
    assert.ok(screen.getByTestId('inventory-assist-stale-banner'));
    assert.equal(
      (screen.getByTestId('inventory-assist-recommend-btn') as HTMLButtonElement).disabled,
      true
    );

    // Re-render enabled with insufficient_context empty recommendations
    apiClient.needsOfficer.recommendInventory = async () =>
      makeInventoryResponse({
        assistance_state: 'insufficient_context',
        state_label: 'Insufficient Context — Add Operational Details Manually',
        external_ai_used: false,
        ai_availability_state: 'insufficient_context',
        recommendations: [],
        missing_context: ['operational_summary_details'],
      });

    rerender(
      <InventoryAssistancePanel
        branchId="branch-gosaba"
        category="food_and_nutrition"
        urgency="medium"
        operationalSummary="help"
        aiAssistEnabled={true}
        onAddResource={(item) => added.push(item)}
      />
    );

    fireEvent.click(screen.getByTestId('inventory-assist-recommend-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('inventory-assist-empty'));
    });

    // API failure renders honest error banner
    apiClient.needsOfficer.recommendInventory = async () => {
      throw new Error('Gateway unavailable');
    };
    fireEvent.click(screen.getByTestId('inventory-assist-recommend-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('inventory-assist-error'));
    });
    assert.equal(added.length, 0);
  });

  test('NeedDraftEditor integrates InventoryAssistancePanel with branch scope and preserves human-only resource additions', async () => {
    const draft: NeedDraftDetail = {
      id: 'draft-branch-1',
      title: 'Gosaba Ward 2 Ration Draft',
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
      inventory_assistance_stale: true,
      inventory_assistance_stale_reason: 'need_draft_updated',
    };

    renderWithContexts(<NeedDraftEditor mode="edit" initialDraft={draft} />);

    await waitFor(() => {
      assert.ok(screen.getByTestId('inventory-assistance-panel'));
    });
    assert.ok(screen.getByTestId('inventory-assist-stale-banner'));
  });
});
