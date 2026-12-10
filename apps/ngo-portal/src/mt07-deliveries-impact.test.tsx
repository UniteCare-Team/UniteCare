import assert from 'node:assert/strict';
import test, { afterEach, describe } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  AssistanceDeliveryDTO,
  AssistanceDeliveryDetailDTO,
  DeliveryListResponse,
  ImpactAISummaryResponse,
  NeedImpactSummaryResponse,
} from '@unitecare/api-client';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import { isRouteAuthorizedForRoles } from '@/lib/route-policy';
import DeliveriesPage from '@/app/(workspace)/deliveries/page';

function renderDeliveriesPage() {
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
      <PathnameContext.Provider value="/deliveries">
        <SearchParamsContext.Provider value={new URLSearchParams() as never}>
          <AuthContext.Provider
            value={
              {
                organization: {
                  id: 'org-1',
                  name: 'Sundarban Relief',
                  display_name: 'Sundarban Relief',
                },
                refreshDashboard: async () => null,
              } as never
            }
          >
            <DeliveriesPage />
          </AuthContext.Provider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('MT-07 Increment 3: NGO Portal Deliveries, Verification & Impact UI', () => {
  const origListDeliveries = apiClient.deliveries.listOrganizationDeliveries;
  const origGetDetail = apiClient.deliveries.getDetail;
  const origCreateDelivery = apiClient.deliveries.createOrganizationDelivery;
  const origVerifyDelivery = apiClient.deliveries.verify;
  const origGetImpact = apiClient.deliveries.getImpactSummary;
  const origSummarizeImpact = apiClient.deliveries.summarizeImpact;
  const origListActiveNeeds = apiClient.needs.listActive;
  const origListBranches = apiClient.branches.list;

  afterEach(() => {
    cleanup();
    apiClient.deliveries.listOrganizationDeliveries = origListDeliveries;
    apiClient.deliveries.getDetail = origGetDetail;
    apiClient.deliveries.createOrganizationDelivery = origCreateDelivery;
    apiClient.deliveries.verify = origVerifyDelivery;
    apiClient.deliveries.getImpactSummary = origGetImpact;
    apiClient.deliveries.summarizeImpact = origSummarizeImpact;
    apiClient.needs.listActive = origListActiveNeeds;
    apiClient.branches.list = origListBranches;
  });

  test('route policy permits operational staff on /deliveries and blocks volunteer role', () => {
    assert.equal(isRouteAuthorizedForRoles('/deliveries', ['needs_officer']), true);
    assert.equal(isRouteAuthorizedForRoles('/deliveries', ['finance_manager']), true);
    assert.equal(isRouteAuthorizedForRoles('/deliveries', ['ngo_hq_admin']), true);
    assert.equal(isRouteAuthorizedForRoles('/deliveries', ['volunteer']), false);
  });

  test('displays reported vs verified distinction, verifies reported delivery, and shows impact + disabled AI fallback', async () => {
    let items: AssistanceDeliveryDTO[] = [
      {
        id: 'dlv-1',
        delivery_code: 'DLV-20261210-WATER1',
        need_id: 'need-1',
        need_title: 'Clean Drinking Water Supply',
        collaboration_id: 'collab-1',
        organization_id: 'org-1',
        organization_name: 'Sundarban Relief',
        branch_id: 'branch-1',
        branch_name: 'Gosaba HQ',
        category: 'disaster_relief',
        resource_name: 'Water Kits',
        unit: 'kits',
        expected_quantity: 50,
        dispatched_quantity: 50,
        reported_delivered_quantity: 45,
        verified_delivered_quantity: 0,
        reported_outcome: 'partial',
        status: 'delivered_awaiting_verification',
        additional_evidence_requested: false,
        created_by_user_id: 'coord-1',
        dispatched_by_user_id: 'coord-1',
        reported_by_user_id: 'vol-1',
        version: 3,
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T01:00:00Z',
        evidence_count: 1,
        evidence_items: [],
        can_dispatch: false,
        can_report: false,
        can_verify: true,
        can_reverse: false,
        can_cancel: true,
        can_upload_evidence: true,
      },
    ];

    let impactState: NeedImpactSummaryResponse = {
      total_verified_deliveries_count: 0,
      partial_verified_deliveries_count: 0,
      total_verified_quantity: 0,
      excluded_counts: {
        draft: 0,
        dispatched: 0,
        delivered_awaiting_verification: 1,
        failed: 0,
        disputed: 0,
        cancelled: 0,
        reversed: 0,
      },
      need_affected_counts_note:
        'Verified impact excludes unverified deliveries and separates affected_people_count estimates.',
      by_need: [],
      by_organization: [],
      by_branch: [],
      by_contribution: [],
      by_category: [],
      by_period: [],
      records: [],
    };

    apiClient.deliveries.listOrganizationDeliveries = async (): Promise<DeliveryListResponse> => ({
      items,
      total: items.length,
      counts_by_status: {
        delivered_awaiting_verification: items.filter(
          (i) => i.status === 'delivered_awaiting_verification'
        ).length,
        partially_delivered: items.filter((i) => i.status === 'partially_delivered').length,
      },
    });
    apiClient.needs.listActive = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
      counts_by_status: {},
      capabilities: {
        can_view_needs: true,
        can_create_need: true,
        can_request_collaboration: true,
        can_update_collaboration: true,
      },
    });
    apiClient.branches.list = async () => ({ items: [], total: 0, skip: 0, limit: 100 });
    apiClient.deliveries.getImpactSummary = async () => impactState;
    apiClient.deliveries.getDetail = async (): Promise<AssistanceDeliveryDetailDTO> => ({
      ...items[0],
      verifications: [],
      audit_logs: [],
      impact_records: [],
    });
    apiClient.deliveries.verify = async (): Promise<AssistanceDeliveryDetailDTO> => {
      items = [
        {
          ...items[0],
          status: 'partially_delivered',
          verified_delivered_quantity: 45,
          can_verify: false,
          can_reverse: true,
          version: 4,
        },
      ];
      impactState = {
        ...impactState,
        total_verified_deliveries_count: 1,
        partial_verified_deliveries_count: 1,
        total_verified_quantity: 45,
        excluded_counts: { ...impactState.excluded_counts, delivered_awaiting_verification: 0 },
        records: [
          {
            id: 'imp-1',
            need_id: 'need-1',
            need_title: 'Clean Drinking Water Supply',
            collaboration_id: 'collab-1',
            delivery_id: 'dlv-1',
            delivery_code: 'DLV-20261210-WATER1',
            verification_id: 'ver-1',
            organization_id: 'org-1',
            organization_name: 'Sundarban Relief',
            branch_id: 'branch-1',
            branch_name: 'Gosaba HQ',
            category: 'disaster_relief',
            resource_name: 'Water Kits',
            unit: 'kits',
            verified_quantity: 45,
            is_partial: true,
            delivered_at: '2026-12-10T01:00:00Z',
            verified_at: '2026-12-10T02:00:00Z',
            verified_by_user_id: 'off-1',
            verified_by_name: 'Officer Two',
            is_reversed: false,
            created_at: '2026-12-10T02:00:00Z',
          },
        ],
      };
      return {
        ...items[0],
        verifications: [],
        audit_logs: [],
        impact_records: impactState.records,
      };
    };
    apiClient.deliveries.summarizeImpact = async (): Promise<ImpactAISummaryResponse> => ({
      ai_generated: false,
      fallback_used: true,
      ai_enabled: false,
      provider_id: 'local',
      state: 'ai_disabled_deterministic_fallback',
      human_review_required: true,
      publishable_without_review: false,
      summary: 'Verified operational impact across 1 verified delivery totaling 45 kits.',
      key_points: ['Verified deliveries included: 1'],
      source_impact_record_ids: ['imp-1'],
      verified_deliveries_count: 1,
      excluded_unverified_count: 0,
      privacy_redactions_applied: [],
      warnings: ['AI disabled; deterministic fallback returned.'],
    });

    renderDeliveriesPage();

    await waitFor(() => {
      assert.ok(screen.getByText('DLV-20261210-WATER1'));
    });
    assert.ok(screen.getByTestId('reported-vs-verified-notice'));

    fireEvent.click(screen.getByTestId('verify-btn-dlv-1'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('verify-delivery-form'));
    });
    fireEvent.click(screen.getByTestId('submit-verify-delivery-btn'));

    await waitFor(() => {
      assert.ok(screen.getByText('Partially Delivered (Verified)'));
    });

    fireEvent.click(screen.getByTestId('tab-impact-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('impact-summary-panel'));
    });
    fireEvent.click(screen.getByTestId('generate-impact-summary-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('ai-impact-summary-result'));
      assert.ok(screen.getByText(/Deterministic Verified Fallback/i));
    });
  });
});
