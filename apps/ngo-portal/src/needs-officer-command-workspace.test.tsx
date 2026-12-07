import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  FieldSubmissionDetail,
  FieldSubmissionListResponse,
  OfficerContextResponse,
  OfficerOverviewResponse,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { NeedsCommandWorkspace } from '@/components/officer/NeedsCommandWorkspace';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

const OFFICER_CONTEXT: OfficerContextResponse = {
  user_id: 'user-off-1',
  user_full_name: 'Ananya Bose',
  user_email: 'ananya@sundarban.org',
  primary_actor_role: 'needs_officer',
  roles: ['needs_officer'],
  organization_id: 'org-1',
  organization_name: 'Sundarban Relief',
  is_org_wide_scope: true,
  accessible_branches: [
    {
      id: 'branch-1',
      name: 'Kolkata HQ',
      branch_code: 'KOL-HQ',
      is_headquarters: true,
      city: 'Kolkata',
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

function renderWithWorkspace(node: React.ReactNode) {
  return render(
    <LanguageProvider>
      <AppRouterContext.Provider value={mockRouter}>
        <PathnameContext.Provider value="/officer/overview">
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <AuthContext.Provider
              value={{
                session: {
                  session_id: 'sess-1',
                  user_id: 'user-off-1',
                  client_type: 'web',
                  original_auth_method: 'password',
                  assurance_level: 'aal1',
                  mfa_verified: false,
                  created_at: '2026-12-07T08:00:00Z',
                  expires_at: '2026-12-14T08:00:00Z',
                },
                organization: null,
                dashboard: null,
                applications: [],
                applicationStatus: null,
                isLoading: false,
                error: null,
                isAuthenticated: true,
                isApprovedNgoUser: true,
                isPendingActivation: false,
                isApplicant: false,
                isSuspendedOrDeactivated: false,
                refreshOrganization: async () => {},
                refreshDashboard: async () => null,
                refreshSession: async () => ({
                  session: null,
                  organization: null,
                  dashboard: null,
                  applications: [],
                  applicationStatus: null,
                }),
                logout: async () => {},
              }}
            >
              <OfficerWorkspaceContext.Provider
                value={{
                  context: OFFICER_CONTEXT,
                  counts: null,
                  selectedBranchId: '',
                  setSelectedBranchId: () => {},
                  isLoading: false,
                  error: null,
                  refreshContext: async () => {},
                  refreshCounts: async () => {},
                }}
              >
                {node}
              </OfficerWorkspaceContext.Provider>
            </AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    </LanguageProvider>
  );
}

describe('Needs Officer Upgraded Three-Pane Command Workspace', () => {
  const origOfficer = { ...apiClient.needsOfficer };

  beforeEach(() => {
    Object.assign(apiClient.needsOfficer, origOfficer);
  });

  afterEach(() => {
    Object.assign(apiClient.needsOfficer, origOfficer);
    cleanup();
  });

  test('renders 3-pane command workspace, domain filters, AI review banner, duplicate review, clinical review, and locked vs unlocked Work Order', async () => {
    const overviewMock: OfficerOverviewResponse = {
      counts: {
        new_submissions_awaiting_review: 2,
        drafts_in_progress: 0,
        needs_awaiting_approval: 0,
        submissions_requiring_clarification: 0,
        total_open_queue: 2,
        food_nutrition_count: 1,
        healthcare_medical_count: 1,
        duplicate_review_pending_count: 2,
        work_order_ready_count: 0,
      },
      priority_items: [],
      recent_activity: [],
    };

    const foodListItem = {
      id: 'sub-food-1',
      title: 'Ward 14 Dry Ration Emergency',
      short_description: '45 families require emergency rice & dal ration kits.',
      submitter_user_id: 'u-vol-1',
      submitter_name: 'Sourav Roy',
      submitter_role: 'volunteer',
      branch_id: 'branch-1',
      branch_name: 'Kolkata HQ',
      locality: 'Ward 14',
      city: 'Kolkata',
      state_province: 'West Bengal',
      affected_families_count: 45,
      affected_people_count: 180,
      urgency: 'critical' as const,
      status: 'submitted' as const,
      category: 'food_and_nutrition' as const,
      verification_state: 'unverified' as const,
      duplicate_review_state: 'pending_review' as const,
      clinical_review_status: 'not_required' as const,
      workflow_stage: 'incoming_triage' as const,
      triage_priority_score: 82,
      triage_priority_label: 'Immediate',
      attachment_count: 1,
      geo_attachment_count: 1,
      contact_log_count: 0,
      potential_duplicate_count: 1,
      beneficiary_alias: 'Community Group #SUBFOOD1 (45 families)',
      is_follow_up: false,
      submitted_at: '2026-12-07T08:00:00Z',
      updated_at: '2026-12-07T08:00:00Z',
    };

    const medListItem = {
      ...foodListItem,
      id: 'sub-med-1',
      title: 'Behala Clinic Pediatric Nebulizer',
      short_description: 'Prescription antibiotics & nebulizer kits requested.',
      urgency: 'low' as const,
      category: 'healthcare' as const,
      triage_priority_score: 20,
      triage_priority_label: 'Routine',
      potential_duplicate_count: 0,
      beneficiary_alias: 'Beneficiary Group #SUBMED1 (6 people)',
    };

    const listMock: FieldSubmissionListResponse = {
      items: [foodListItem, medListItem],
      total: 2,
      skip: 0,
      limit: 15,
    };

    const baseFoodDetail: FieldSubmissionDetail = {
      ...foodListItem,
      description: 'Flooded camp houses 45 families needing dry ration kits.',
      country_code: 'IN',
      organization_id: 'org-1',
      organization_name: 'Sundarban Relief',
      ai_extraction_result: {
        extracted_ration_kits: 45,
      },
      domain_verification_data: {
        food_details: {
          distribution_mode: 'dry_ration',
          food_items_needed: [{ name: 'Dry Ration Kit', quantity: 45, unit: 'kits' }],
        },
        verification_gates: {
          admin_verified: false,
          evidence_verified: false,
          clinical_verified: false,
          contact_verified: false,
        },
        ai_field_decisions: {},
      },
      duplicate_candidates: [
        {
          id: 'sub-dup-99',
          title: 'Ward 14 Flood Camp Meal Request',
          status: 'submitted',
          category: 'food_and_nutrition',
          urgency: 'high',
          locality: 'Ward 14',
          city: 'Kolkata',
          affected_people_count: 170,
          affected_families_count: 42,
          submitter_name: 'Ravi Das',
          submitter_role: 'volunteer',
          submitted_at: '2026-12-07T07:00:00Z',
          match_reasons: ['Same city & locality (Ward 14)'],
        },
      ],
      work_order_readiness: {
        is_unlocked: false,
        blocking_reasons: ['Duplicate review must be completed'],
        checks: [
          {
            code: 'duplicate_reviewed',
            label: 'Duplicate review completed',
            passed: false,
            detail: 'Confirm Unique or Merge before approving Work Order.',
          },
        ],
      },
      attachments: [],
      assessment_group_ids: [],
      audit_history: [],
    };

    const medDetail: FieldSubmissionDetail = {
      ...medListItem,
      description: 'Clinic requires prescription verification and nebulizers.',
      country_code: 'IN',
      organization_id: 'org-1',
      organization_name: 'Sundarban Relief',
      domain_verification_data: {
        medical_details: {
          care_category: 'medicines',
          prescriptions_verified: false,
          transport_needed: false,
          medical_items_needed: [{ name: 'Nebulizer Kit', quantity: 6, unit: 'kits' }],
        },
        verification_gates: {
          admin_verified: true,
          evidence_verified: true,
          clinical_verified: false,
          contact_verified: true,
        },
        ai_field_decisions: {},
      },
      work_order_readiness: {
        is_unlocked: false,
        blocking_reasons: ['Medical & clinical verification pending'],
        checks: [],
      },
      attachments: [],
      assessment_group_ids: [],
      audit_history: [],
    };

    let lastCategoryFilter: string | undefined;
    let duplicateCleared = false;
    let clinicalRequested = false;
    let approvedWorkOrder = false;

    apiClient.needsOfficer.getOverview = async () => overviewMock;
    apiClient.needsOfficer.listSubmissions = async (q) => {
      lastCategoryFilter = q?.category;
      return listMock;
    };
    apiClient.needsOfficer.getSubmission = async (id) =>
      id === 'sub-med-1' ? medDetail : baseFoodDetail;
    apiClient.needsOfficer.reviewSubmissionDuplicates = async () => {
      duplicateCleared = true;
      return {
        ...baseFoodDetail,
        duplicate_review_state: 'cleared',
        work_order_readiness: {
          is_unlocked: true,
          blocking_reasons: [],
          checks: [
            {
              code: 'duplicate_reviewed',
              label: 'Duplicate review completed',
              passed: true,
              detail: 'Confirmed Unique',
            },
          ],
        },
      };
    };
    apiClient.needsOfficer.updateSubmissionClinicalReview = async () => {
      clinicalRequested = true;
      return {
        ...medDetail,
        clinical_review_status: 'requested',
      };
    };
    apiClient.needsOfficer.approveSubmissionWorkOrder = async () => {
      approvedWorkOrder = true;
      return {
        ...baseFoodDetail,
        status: 'processed',
        duplicate_review_state: 'cleared',
        verification_state: 'verified',
        work_order_readiness: { is_unlocked: true, blocking_reasons: [], checks: [] },
        linked_work_order: {
          need_id: 'need-wo-1',
          title: 'Ward 14 Dry Ration Emergency',
          category: 'food_and_nutrition',
          urgency: 'critical',
          workflow_status: 'approved',
          operational_status: 'partially_committed',
          required_resources: [{ name: 'Dry Ration Kit', quantity: 45, unit: 'kits' }],
          contributed_resources: [],
          unmet_resources: [{ name: 'Dry Ration Kit', quantity: 45, unit: 'kits' }],
          collaborations_count: 1,
        },
      };
    };

    renderWithWorkspace(<NeedsCommandWorkspace />);

    // Verify 3 panes mount & AI governance banner renders
    await waitFor(() => {
      assert.ok(screen.getByTestId('needs-command-workspace'));
      assert.ok(screen.getByTestId('officer-triage-queue-pane'));
      assert.ok(screen.getByTestId('officer-investigation-workspace'));
      assert.ok(screen.getByTestId('officer-work-order-pane'));
      assert.ok(screen.getByTestId('ai-suggestions-panel'));
      assert.ok(screen.getByText('AI Suggested — Requires Human Review'));
      assert.ok(screen.getByTestId('work-order-locked-banner'));
      assert.equal(
        (screen.getByTestId('approve-work-order-btn') as HTMLButtonElement).disabled,
        true
      );
    });

    // Click Food & Nutrition domain pill inside triage pane
    fireEvent.click(screen.getByTestId('queue-domain-pill-food_and_nutrition'));
    await waitFor(() => {
      assert.equal(lastCategoryFilter, 'food_and_nutrition');
    });

    // Switch to Duplicate Review tab -> Confirm Unique -> Work Order unlocks!
    fireEvent.click(screen.getByTestId('investigation-tab-duplicates'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('duplicate-candidate-sub-dup-99'));
    });
    fireEvent.click(screen.getByTestId('confirm-unique-btn'));
    await waitFor(() => {
      assert.equal(duplicateCleared, true);
      assert.equal(
        (screen.getByTestId('approve-work-order-btn') as HTMLButtonElement).disabled,
        false
      );
    });

    // Approve Work Order
    fireEvent.click(screen.getByTestId('approve-work-order-btn'));
    await waitFor(() => {
      assert.equal(approvedWorkOrder, true);
      assert.ok(screen.getByTestId('existing-work-order-summary'));
    });

    // Select Healthcare item -> check Domain Verification -> Request Clinical Review
    fireEvent.click(screen.getByTestId('queue-card-sub-med-1'));
    await waitFor(() => {
      assert.ok(screen.getByText('Beneficiary Group #SUBMED1 (6 people) • Healthcare'));
    });
    fireEvent.click(screen.getByTestId('investigation-tab-verification'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('medical-verification-fields'));
    });
    fireEvent.click(screen.getByTestId('request-clinical-review-btn'));
    await waitFor(() => {
      assert.equal(clinicalRequested, true);
    });
  });
});
