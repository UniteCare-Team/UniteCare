import assert from 'node:assert/strict';
import { afterEach, describe, test } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { NeedPoolItem } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DEFAULT_PORTAL_AI_ASSIST_ENABLED,
  readPortalAiPreference,
  writePortalAiPreference,
} from '@/lib/ai-preferences';
import { ReporterReviewPanel } from '@/components/needs/ReporterReviewPanel';

const BASE_NEED: NeedPoolItem = {
  id: 'need-rep-1',
  title: 'Emergency drinking water for riverside shelter',
  description: '25 households need safe drinking water and ORS packets immediately.',
  category: 'food_and_nutrition',
  urgency: 'high',
  locality: 'Ward 5 Embankment',
  city: 'Kolkata',
  district: 'Kolkata',
  state_province: 'West Bengal',
  country_code: 'IN',
  required_resources: [],
  status: 'open',
  source_disclosed: true,
  source_type: 'field_reporter',
  source_label: 'Independent Field Reporter',
  distribution_mode: 'all_eligible_ngos',
  verification_status: 'unverified',
  occupancy_status: 'unclaimed',
  occupancy_label: 'Pending NGO Verification',
  claimed_by_my_organization: false,
  is_occupied_by_other_ngo: false,
  geo_latitude: 22.572646,
  geo_longitude: 88.363895,
  geo_accuracy_meters: 14,
  ai_assisted: true,
  evidence_count: 2,
  review_flags: [
    {
      code: 'possible_duplicate',
      severity: 'warning',
      label: 'Similar Recent Report Detected',
      detail: 'Shares locality and category with a recent report.',
    },
  ],
  can_verify: true,
  can_accept_responsibility: false,
  can_release_to_pool: false,
  active_collaborators_count: 0,
  active_collaborators: [],
  can_request_collaboration: false,
  created_at: '2026-12-08T12:00:00Z',
  updated_at: '2026-12-08T12:00:00Z',
};

describe('NGO Portal AI Preferences & Independent Reporter Verification Workflow', () => {
  afterEach(() => {
    cleanup();
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.clear();
    }
  });

  test('AI assistance defaults to ON and preserves explicit opt-out', () => {
    assert.equal(DEFAULT_PORTAL_AI_ASSIST_ENABLED, true);
    assert.equal(readPortalAiPreference(), true);

    writePortalAiPreference(false);
    assert.equal(readPortalAiPreference(), false);

    writePortalAiPreference(true);
    assert.equal(readPortalAiPreference(), true);
  });

  test('ReporterReviewPanel displays provenance, advisory flags, and separates Verify from Accept', async () => {
    const origVerify = apiClient.needs.verify;
    const verifyCalls: Array<{ id: string; decision: string }> = [];
    apiClient.needs.verify = async (needId, payload) => {
      verifyCalls.push({ id: needId, decision: payload.decision });
      return {
        ...BASE_NEED,
        verification_status: 'verified',
        can_verify: false,
        can_accept_responsibility: true,
        can_release_to_pool: true,
        can_review_collaborations: false,
        incoming_collaboration_requests: [],
      };
    };

    let successMsg = '';
    let refreshed = 0;

    try {
      render(
        <ReporterReviewPanel
          items={[BASE_NEED]}
          loading={false}
          error={null}
          onRefresh={async () => {
            refreshed += 1;
          }}
          onActionSuccess={(msg) => {
            successMsg = msg;
          }}
        />
      );

      assert.ok(screen.getByText('Independent Field Reporter'));
      assert.ok(screen.getByText('Unverified — Needs Review'));
      assert.ok(screen.getByTestId('reporter-review-flags-need-rep-1'));
      assert.ok(screen.getByTestId('verify-need-btn-need-rep-1'));
      assert.ok(screen.getByTestId('reject-need-btn-need-rep-1'));
      // Cannot accept responsibility before verifying legitimacy
      assert.equal(screen.queryByTestId('accept-need-btn-need-rep-1'), null);

      fireEvent.click(screen.getByTestId('verify-need-btn-need-rep-1'));
      fireEvent.change(screen.getByTestId('reporter-action-notes-input'), {
        target: { value: 'Confirmed with shelter volunteer on phone.' },
      });
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.equal(verifyCalls.length, 1);
      });
      assert.equal(verifyCalls[0].decision, 'verify');
      assert.equal(refreshed, 1);
      assert.match(successMsg, /Verified/);
    } finally {
      apiClient.needs.verify = origVerify;
    }
  });

  test('ReporterReviewPanel handles concurrent acceptance 409 conflict cleanly', async () => {
    const verifiedItem: NeedPoolItem = {
      ...BASE_NEED,
      id: 'need-rep-2',
      verification_status: 'verified',
      occupancy_status: 'unclaimed',
      occupancy_label: 'Available — Verified',
      can_verify: false,
      can_accept_responsibility: true,
      can_release_to_pool: true,
    };

    const origAccept = apiClient.needs.accept;
    apiClient.needs.accept = async () => {
      throw new Error('This verified need has already been accepted by another NGO.');
    };

    let refreshed = 0;
    try {
      render(
        <ReporterReviewPanel
          items={[verifiedItem]}
          loading={false}
          error={null}
          onRefresh={async () => {
            refreshed += 1;
          }}
          onActionSuccess={() => {}}
        />
      );

      fireEvent.click(screen.getByTestId('accept-need-btn-need-rep-2'));
      fireEvent.click(screen.getByTestId('reporter-action-confirm-btn'));

      await waitFor(() => {
        assert.ok(screen.getByTestId('reporter-action-modal-error'));
      });
      assert.match(
        screen.getByTestId('reporter-action-modal-error').textContent || '',
        /already been accepted by another NGO/
      );
      assert.equal(refreshed, 1);
    } finally {
      apiClient.needs.accept = origAccept;
    }
  });
});
