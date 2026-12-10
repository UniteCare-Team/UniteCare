import assert from 'node:assert/strict';
import test, { afterEach, describe } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathParamsContext,
  PathnameContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type { NeedDetailResponse, CollaborationUpdateInput } from '@unitecare/api-client';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import NeedDetailPage from '@/app/(workspace)/needs/[id]/page';

function renderNeedDetail(needId: string) {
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
      <PathnameContext.Provider value={`/needs/${needId}`}>
        <PathParamsContext.Provider value={{ id: needId }}>
          <AuthContext.Provider
            value={
              {
                refreshDashboard: async () => {},
              } as never
            }
          >
            <NeedDetailPage />
          </AuthContext.Provider>
        </PathParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('MT-07 Increment 1: Multi-NGO Contribution Coverage, Modification & Cancellation UI', () => {
  const origGet = apiClient.needs.get;
  const origListAudit = apiClient.needs.listAudit;
  const origUpdateCollab = apiClient.needs.updateCollaboration;

  afterEach(() => {
    cleanup();
    apiClient.needs.get = origGet;
    apiClient.needs.listAudit = origListAudit;
    apiClient.needs.updateCollaboration = origUpdateCollab;
  });

  test('displays consolidated coverage and supports modifying and cancelling accepted commitment', async () => {
    const updates: CollaborationUpdateInput[] = [];
    let detailState: NeedDetailResponse = {
      id: 'need-mt07-1',
      title: 'Sundarban Cyclone Shelter Supplies',
      description: 'Blankets and water filters needed.',
      category: 'disaster_relief',
      urgency: 'high',
      locality: 'Gosaba',
      city: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      required_resources: [
        { name: 'Blankets', quantity: 100, unit: 'units' },
        { name: 'Water Filters', quantity: 50, unit: 'units' },
      ],
      status: 'partially_committed',
      source_disclosed: true,
      source_type: 'ngo',
      distribution_mode: 'ngo_direct',
      verification_status: 'verified',
      occupancy_status: 'unclaimed',
      occupancy_label: 'Shared Multi-NGO Need',
      claimed_by_my_organization: false,
      is_occupied_by_other_ngo: false,
      active_collaborators_count: 1,
      active_collaborators: [
        {
          organization_id: 'org-b',
          organization_name: 'Partner Relief B',
          status: 'accepted',
          committed_at: '2026-12-10T10:00:00Z',
        },
      ],
      my_collaboration: {
        id: 'collab-b-1',
        need_id: 'need-mt07-1',
        organization_id: 'org-b',
        organization_name: 'Partner Relief B',
        status: 'accepted',
        proposed_contribution: 'Supplying 60 blankets.',
        contributed_resources: [{ name: 'Blankets', quantity: 60, unit: 'units' }],
        progress_percent: 0,
        created_at: '2026-12-10T09:00:00Z',
        updated_at: '2026-12-10T10:00:00Z',
      },
      can_request_collaboration: false,
      can_review_collaborations: false,
      incoming_collaboration_requests: [],
      contribution_summary: {
        requested_count: 1,
        accepted_count: 1,
        in_progress_count: 0,
        completed_count: 0,
        cancelled_or_declined_count: 0,
        resource_coverage: [
          {
            name: 'Blankets',
            unit: 'units',
            required_quantity: 100,
            committed_quantity: 60,
            completed_quantity: 0,
            pending_requested_quantity: 30,
            remaining_quantity: 40,
          },
        ],
      },
      created_at: '2026-12-10T08:00:00Z',
      updated_at: '2026-12-10T10:00:00Z',
    };

    apiClient.needs.get = async () => detailState;
    apiClient.needs.listAudit = async () => ({ items: [], total: 0 });
    apiClient.needs.updateCollaboration = async (_needId, _collabId, payload) => {
      updates.push(payload);
      if (payload.status === 'cancelled') {
        detailState = {
          ...detailState,
          status: 'open',
          my_collaboration: {
            ...detailState.my_collaboration!,
            status: 'cancelled',
            cancellation_reason: payload.reason || null,
          },
        };
      } else {
        detailState = {
          ...detailState,
          my_collaboration: {
            ...detailState.my_collaboration!,
            proposed_contribution:
              payload.proposed_contribution ||
              detailState.my_collaboration!.proposed_contribution,
            contributed_resources:
              payload.contributed_resources ||
              detailState.my_collaboration!.contributed_resources,
          },
        };
      }
      return detailState.my_collaboration!;
    };

    renderNeedDetail('need-mt07-1');

    await waitFor(() => {
      assert.ok(screen.getByTestId('detail-contribution-summary'));
    });
    assert.ok(
      screen.getByTestId('detail-contribution-summary').textContent?.includes('Blankets (units)')
    );

    // Modify contribution details
    fireEvent.click(screen.getByTestId('detail-edit-collab-btn'));
    const editText = screen.getByDisplayValue('Supplying 60 blankets.');
    fireEvent.change(editText, { target: { value: 'Supplying 70 blankets via boat.' } });
    fireEvent.click(screen.getByText('Save Changes'));

    await waitFor(() => {
      assert.equal(updates.length, 1);
    });
    assert.equal(updates[0].proposed_contribution, 'Supplying 70 blankets via boat.');

    // Cancel accepted commitment with required reason
    fireEvent.click(screen.getByTestId('detail-cancel-collab-btn'));
    const reasonInput = screen.getByPlaceholderText(
      'Explain why your NGO is cancelling this commitment...'
    );
    fireEvent.change(reasonInput, {
      target: { value: 'Boat unavailable due to tidal surge' },
    });
    fireEvent.click(screen.getByTestId('detail-confirm-cancel-collab-btn'));

    await waitFor(() => {
      assert.equal(updates.length, 2);
    });
    assert.equal(updates[1].status, 'cancelled');
    assert.equal(updates[1].reason, 'Boat unavailable due to tidal surge');
    await waitFor(() => {
      assert.equal(screen.getByTestId('detail-my-collab-status').textContent, 'Cancelled');
    });
  });
});
