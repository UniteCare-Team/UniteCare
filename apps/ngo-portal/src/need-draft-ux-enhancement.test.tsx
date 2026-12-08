import assert from 'node:assert/strict';
import { afterEach, beforeEach, describe, test } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  CategorySkillsCatalogResponse,
  NeedDraftDetail,
  OfficerContextResponse,
} from '@unitecare/api-client';
import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext } from '@/lib/auth-context';
import { OfficerWorkspaceContext } from '@/lib/officer-context';
import { apiClient } from '@/lib/api';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';
import { DEFAULT_SKILL_CATALOG } from '@/components/officer/skill-catalog-config';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

const MOCK_CONTEXT: OfficerContextResponse = {
  user_id: 'usr-ux-1',
  user_full_name: 'Dr. Meera Das',
  user_email: 'meera@hopeaid.org',
  primary_actor_role: 'needs_officer',
  roles: ['needs_officer'],
  organization_id: 'org-ux-1',
  organization_name: 'Hope Aid India',
  organization_contact_email: 'ops@hopeaid.org',
  organization_contact_phone: '+919830001122',
  is_org_wide_scope: true,
  accessible_branches: [
    {
      id: 'br-ux-1',
      name: 'Kolkata Central Branch',
      branch_code: 'KOL-01',
      is_headquarters: true,
      city: 'Kolkata',
      state_province: 'West Bengal',
      contact_email: 'kolkata@hopeaid.org',
      contact_phone: '+919830001199',
    },
  ],
  can_access_workspace: true,
  can_review_submissions: true,
  can_manage_groups: true,
  can_manage_drafts: true,
  can_approve_ordinary_needs: true,
  can_additional_approve: false,
  can_access_approval_queue: true,
  can_manage_collaborations: true,
  can_manage_approval_policy: true,
  can_submit_field_report: true,
};

const FULL_CATALOG_RESPONSE: CategorySkillsCatalogResponse = {
  categories: [
    {
      category: 'healthcare',
      label: 'Medical & Healthcare',
      skills: DEFAULT_SKILL_CATALOG[0].skills,
    },
    {
      category: 'food_and_nutrition',
      label: 'Food & Nutrition',
      skills: DEFAULT_SKILL_CATALOG[1].skills,
    },
  ],
  skill_catalog: [...DEFAULT_SKILL_CATALOG],
};

function renderEditor(ui: React.ReactElement, pathname = '/officer/drafts/new') {
  return render(
    <LanguageProvider>
      <AppRouterContext.Provider value={mockRouter as never}>
        <PathnameContext.Provider value={pathname}>
          <SearchParamsContext.Provider value={new URLSearchParams()}>
            <AuthContext.Provider
              value={{
                session: {
                  session_id: 'sess-ux-1',
                  user_id: 'usr-ux-1',
                  client_type: 'web',
                  original_auth_method: 'password',
                  assurance_level: 'aal1',
                  mfa_verified: false,
                  created_at: '2026-12-08T00:00:00Z',
                  expires_at: '2026-12-15T00:00:00Z',
                },
                organization: {
                  id: 'org-ux-1',
                  name: 'Hope Aid India',
                  display_name: 'Hope Aid India',
                } as never,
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
                  context: MOCK_CONTEXT,
                  counts: null,
                  selectedBranchId: '',
                  setSelectedBranchId: () => {},
                  refreshContext: async () => {},
                  refreshCounts: async () => {},
                  isLoading: false,
                  error: null,
                }}
              >
                {ui}
              </OfficerWorkspaceContext.Provider>
            </AuthContext.Provider>
          </SearchParamsContext.Provider>
        </PathnameContext.Provider>
      </AppRouterContext.Provider>
    </LanguageProvider>
  );
}

const origGetCatalog = apiClient.needsOfficer.getCategoriesSkillsCatalog;
const origCreateDraft = apiClient.needsOfficer.createDraft;
const origUpdateDraft = apiClient.needsOfficer.updateDraft;
const origSubmitDraft = apiClient.needsOfficer.submitDraft;

describe('Need Draft Final Form UX Enhancement', () => {
  beforeEach(() => {
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => FULL_CATALOG_RESPONSE;
  });

  afterEach(() => {
    cleanup();
    apiClient.needsOfficer.getCategoriesSkillsCatalog = origGetCatalog;
    apiClient.needsOfficer.createDraft = origCreateDraft;
    apiClient.needsOfficer.updateDraft = origUpdateDraft;
    apiClient.needsOfficer.submitDraft = origSubmitDraft;
  });

  test('Urgency slider maps Low/Moderate/High/Critical to backend enum values with accessible state', async () => {
    let capturedPayload: Record<string, unknown> | null = null;
    apiClient.needsOfficer.createDraft = async (payload) => {
      capturedPayload = payload as unknown as Record<string, unknown>;
      return {
        id: 'draft-urg-1',
        title: payload.title,
        description: payload.description || '',
        city: payload.city || '',
        state_province: payload.state_province || '',
        country_code: 'IN',
        category: payload.category || 'healthcare',
        urgency: payload.urgency || 'medium',
        workflow_status: 'draft',
        source_submissions_count: 0,
        created_by_name: 'Dr. Meera Das',
        missing_required_fields: [],
        required_skills: payload.required_skills || [],
        manpower_required: false,
        required_resources: [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard',
        fields_requiring_confirmation: [],
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_at: '2026-12-08T09:00:00Z',
        updated_at: '2026-12-08T09:00:00Z',
      };
    };

    renderEditor(<NeedDraftEditor mode="create" />);

    const slider = (await screen.findByTestId('draft-urgency-slider')) as HTMLInputElement;
    assert.equal(slider.getAttribute('aria-valuemin'), '0');
    assert.equal(slider.getAttribute('aria-valuemax'), '3');
    // Default is medium -> Moderate (index 1)
    assert.equal(slider.value, '1');
    assert.match(screen.getByTestId('urgency-current-label').textContent || '', /Moderate/i);

    // Move slider to Critical (index 3)
    fireEvent.change(slider, { target: { value: '3' } });
    assert.equal(slider.value, '3');
    assert.match(screen.getByTestId('urgency-current-label').textContent || '', /Critical/i);

    // Click Low stop directly
    fireEvent.click(screen.getByTestId('urgency-stop-low'));
    assert.equal(slider.value, '0');
    assert.match(screen.getByTestId('urgency-current-label').textContent || '', /Low/i);

    // Click High stop directly and save draft -> verify backend enum 'high'
    fireEvent.click(screen.getByTestId('urgency-stop-high'));
    assert.equal(slider.value, '2');
    assert.match(screen.getByTestId('urgency-current-label').textContent || '', /High/i);

    fireEvent.change(screen.getByTestId('draft-title-input'), {
      target: { value: 'Urgent Medical Camp' },
    });
    fireEvent.click(screen.getByTestId('save-draft-btn'));

    await waitFor(() => {
      assert.ok(capturedPayload);
      assert.equal(capturedPayload.urgency, 'high');
    });
  });

  test('Two-panel Required Categories & Skills supports multi-category selection, explicit counts, validation, removal, and Preview round-trip', async () => {
    let submittedPayload: Record<string, unknown> | null = null;
    let submittedId: string | null = null;

    apiClient.needsOfficer.createDraft = async (payload) => {
      submittedPayload = payload as unknown as Record<string, unknown>;
      return {
        id: 'draft-multi-1',
        title: payload.title,
        description: payload.description || '',
        city: payload.city || '',
        state_province: payload.state_province || '',
        country_code: 'IN',
        category: payload.category || 'healthcare',
        urgency: payload.urgency || 'critical',
        workflow_status: 'draft',
        source_submissions_count: 1,
        created_by_name: 'Dr. Meera Das',
        missing_required_fields: [],
        required_skills: payload.required_skills || [],
        manpower_required: false,
        required_resources: payload.required_resources || [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard',
        fields_requiring_confirmation: [],
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_at: '2026-12-08T09:00:00Z',
        updated_at: '2026-12-08T09:00:00Z',
      };
    };
    apiClient.needsOfficer.submitDraft = async (id) => {
      submittedId = id;
      return {} as never;
    };

    renderEditor(
      <NeedDraftEditor
        mode="create"
        initialSourceSubmissions={[
          {
            id: 'sub-101',
            title: 'Ward 5 Health & Kitchen Report',
            submitter_name: 'Riya Roy',
            submitter_role: 'volunteer',
            locality: 'Ward 5',
            city: 'Kolkata',
            urgency: 'critical',
            status: 'under_review',
            link_type: 'source_evidence',
            affected_families_count: 40,
            affected_people_count: 165,
            attachment_count: 2,
            submitted_at: '2026-12-08T07:30:00Z',
          },
        ]}
      />
    );

    // Verify all 3 primary categories appear and Medical & Healthcare skills show descriptions
    await waitFor(() => {
      assert.ok(screen.getByTestId('skill-category-tab-healthcare'));
      assert.ok(screen.getByTestId('skill-category-tab-food_and_nutrition'));
      assert.ok(screen.getByTestId('skill-category-tab-field_and_operations'));
      assert.ok(screen.getByText('First Aid & Emergency Response'));
      assert.ok(screen.getByText('CPR, triage, disaster care'));
    });

    // Fill basic need fields
    fireEvent.change(screen.getByTestId('draft-title-input'), {
      target: { value: 'Ward 5 Flood Medical & Meal Response' },
    });
    fireEvent.change(screen.getByTestId('draft-description-input'), {
      target: {
        value:
          'Mobile clinical care, community kitchen meals, and supply transport for 40 flood-hit families.',
      },
    });
    fireEvent.change(screen.getByTestId('draft-address-input'), {
      target: { value: 'Ward 5 Relief Camp, School Road' },
    });
    fireEvent.change(screen.getByTestId('draft-city-input'), {
      target: { value: 'Kolkata' },
    });
    fireEvent.change(screen.getByTestId('draft-state-input'), {
      target: { value: 'West Bengal' },
    });
    fireEvent.change(screen.getByTestId('draft-contact-name'), {
      target: { value: 'Dr. Meera Das' },
    });
    fireEvent.change(screen.getByTestId('draft-contact-phone'), {
      target: { value: '+919830001122' },
    });
    fireEvent.click(screen.getByTestId('urgency-stop-critical'));

    // Select a Medical & Healthcare skill -> count input MUST start blank (no arbitrary default)
    fireEvent.click(screen.getByTestId('skill-toggle-first_aid_emergency_response'));
    const firstAidInput = screen.getByTestId(
      'skill-count-input-first_aid_emergency_response'
    ) as HTMLInputElement;
    assert.equal(firstAidInput.value, '');

    // Reject negative count with inline error
    fireEvent.change(firstAidInput, { target: { value: '-3' } });
    assert.ok(screen.getByTestId('skill-count-error-first_aid_emergency_response'));

    // Reject zero count with inline error
    fireEvent.change(firstAidInput, { target: { value: '0' } });
    assert.ok(screen.getByTestId('skill-count-error-first_aid_emergency_response'));

    // Enter valid count = 3
    fireEvent.change(firstAidInput, { target: { value: '3' } });
    assert.equal(screen.queryByTestId('skill-count-error-first_aid_emergency_response'), null);

    // Switch to Food & Nutrition category -> select Cooking & Meal Prep (leave blank initially)
    fireEvent.click(screen.getByTestId('skill-category-tab-food_and_nutrition'));
    assert.ok(screen.getByText('Cooking & Meal Prep'));
    assert.ok(screen.getByText('Bulk kitchen operations, packaging'));
    fireEvent.click(screen.getByTestId('skill-toggle-cooking_and_meal_prep'));
    assert.equal(
      (screen.getByTestId('skill-count-input-cooking_and_meal_prep') as HTMLInputElement).value,
      ''
    );

    // Attempt Submit for Approval while Cooking & Meal Prep count is blank -> blocked!
    fireEvent.click(screen.getByTestId('submit-for-approval-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('skills-section-error'));
      assert.equal(screen.queryByTestId('final-review-modal'), null);
    });

    // Enter count = 5 for Cooking & Meal Prep
    fireEvent.change(screen.getByTestId('skill-count-input-cooking_and_meal_prep'), {
      target: { value: '5' },
    });

    // Switch to Field & Operations -> select Logistics & Driving (count = 2) and Crowd & Camp Management (count = 4)
    fireEvent.click(screen.getByTestId('skill-category-tab-field_and_operations'));
    fireEvent.click(screen.getByTestId('skill-toggle-logistics_and_driving'));
    fireEvent.change(screen.getByTestId('skill-count-input-logistics_and_driving'), {
      target: { value: '2' },
    });
    fireEvent.click(screen.getByTestId('skill-toggle-crowd_and_camp_management'));
    fireEvent.change(screen.getByTestId('skill-count-input-crowd_and_camp_management'), {
      target: { value: '4' },
    });

    // Verify all 3 categories have active selections and total = 3 + 5 + 2 + 4 = 14
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '14');
    assert.ok(screen.getByTestId('selected-category-chip-healthcare'));
    assert.ok(screen.getByTestId('selected-category-chip-food_and_nutrition'));
    assert.ok(screen.getByTestId('selected-category-chip-field_and_operations'));

    // Remove Crowd & Camp Management -> total updates to 10 (3 + 5 + 2)
    fireEvent.click(screen.getByTestId('summary-skill-remove-crowd_and_camp_management'));
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '10');

    // Add a supply item (100 Dry Ration Kits) to confirm supply quantities stay distinct from skilled people (10)
    fireEvent.change(screen.getByTestId('draft-resource-name-input'), {
      target: { value: 'Dry Ration Kits' },
    });
    fireEvent.change(screen.getByTestId('draft-resource-qty-input'), {
      target: { value: '100' },
    });
    fireEvent.click(screen.getByTestId('draft-add-resource-btn'));

    // Open Preview Draft modal -> verify urgency, categories, individual skills, total skilled people, beneficiaries
    fireEvent.click(screen.getByTestId('preview-need-draft-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('final-review-modal'));
      assert.match(screen.getByTestId('preview-urgency-badge').textContent || '', /Critical/i);
      assert.equal(screen.getByTestId('preview-total-skilled-people').textContent?.trim(), '10');
      assert.match(
        screen.getByTestId('preview-beneficiaries-summary').textContent || '',
        /40 families.*165 people/i
      );
    });

    // Click Back to Edit -> all values preserved cleanly!
    fireEvent.click(screen.getByTestId('preview-back-to-edit-btn'));
    await waitFor(() => {
      assert.equal(screen.queryByTestId('final-review-modal'), null);
    });
    assert.equal(
      (screen.getByTestId('draft-title-input') as HTMLInputElement).value,
      'Ward 5 Flood Medical & Meal Response'
    );
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '10');

    // Submit for Approval -> requires explicit human confirmation checkbox -> sends structured multi-category payload
    fireEvent.click(screen.getByTestId('submit-for-approval-btn'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('final-review-modal'));
      assert.equal(
        (screen.getByTestId('confirm-final-submit-btn') as HTMLButtonElement).disabled,
        true
      );
    });

    fireEvent.click(screen.getByTestId('final-review-confirm-checkbox'));
    fireEvent.click(screen.getByTestId('confirm-final-submit-btn'));

    await waitFor(() => {
      assert.equal(submittedId, 'draft-multi-1');
      assert.ok(submittedPayload);
      assert.equal(submittedPayload.urgency, 'critical');
      assert.deepEqual(submittedPayload.required_skills, [
        {
          category_code: 'healthcare',
          category_label: 'Medical & Healthcare',
          skill_code: 'first_aid_emergency_response',
          skill_label: 'First Aid & Emergency Response',
          min_people: 3,
        },
        {
          category_code: 'food_and_nutrition',
          category_label: 'Food & Nutrition',
          skill_code: 'cooking_and_meal_prep',
          skill_label: 'Cooking & Meal Prep',
          min_people: 5,
        },
        {
          category_code: 'field_and_operations',
          category_label: 'Field & Operations',
          skill_code: 'logistics_and_driving',
          skill_label: 'Logistics & Driving',
          min_people: 2,
        },
      ]);
    });
  });

  test('Restoring an existing saved draft hydrates urgency, multi-category skills, and dynamic future catalog categories', async () => {
    apiClient.needsOfficer.getCategoriesSkillsCatalog = async () => ({
      categories: FULL_CATALOG_RESPONSE.categories,
      skill_catalog: [
        ...DEFAULT_SKILL_CATALOG,
        {
          code: 'water_sanitation_future',
          label: 'Water & Sanitation Engineering',
          description: 'Future extensible category added purely via backend configuration.',
          need_category: 'environment',
          is_primary: true,
          is_cross_cutting: false,
          skills: [
            {
              code: 'mobile_water_filtration',
              label: 'Mobile Water Filtration Setup',
              description: 'RO plant setup, chlorination testing',
            },
          ],
        },
      ],
    });

    const existingDraft: NeedDraftDetail = {
      id: 'draft-existing-9',
      title: 'Existing Multi-Skill Health Draft',
      description: 'Restored draft with previously saved multi-category skills.',
      address_line: 'Sector 4 Clinic',
      city: 'Kolkata',
      state_province: 'West Bengal',
      country_code: 'IN',
      category: 'healthcare',
      urgency: 'low',
      workflow_status: 'draft',
      source_submissions_count: 0,
      created_by_name: 'Dr. Meera Das',
      missing_required_fields: [],
      required_skills: [
        {
          category_code: 'healthcare',
          category_label: 'Medical & Healthcare',
          skill_code: 'clinical_and_nursing_care',
          skill_label: 'Clinical & Nursing Care',
          min_people: 4,
        },
        {
          category_code: 'field_and_operations',
          category_label: 'Field & Operations',
          skill_code: 'translation_and_local_outreach',
          skill_label: 'Translation & Local Outreach',
          min_people: 0, // Incomplete saved count restores blank so officer is prompted
        },
      ],
      manpower_required: false,
      required_resources: [],
      is_sensitive_or_high_impact: false,
      required_approvals_count: 1,
      policy_label: 'Standard',
      fields_requiring_confirmation: [],
      source_submissions: [],
      approval_history: [],
      audit_history: [],
      created_at: '2026-12-08T08:00:00Z',
      updated_at: '2026-12-08T08:30:00Z',
    };

    renderEditor(<NeedDraftEditor mode="edit" initialDraft={existingDraft} />);

    // Urgency restores as Low (index 0)
    const slider = (await screen.findByTestId('draft-urgency-slider')) as HTMLInputElement;
    assert.equal(slider.value, '0');
    assert.match(screen.getByTestId('urgency-current-label').textContent || '', /Low/i);

    // Restored skills hydrate accurately (4 for clinical, blank for incomplete translation)
    assert.equal(
      (screen.getByTestId('summary-skill-count-clinical_and_nursing_care') as HTMLInputElement).value,
      '4'
    );
    assert.equal(
      (screen.getByTestId('summary-skill-count-translation_and_local_outreach') as HTMLInputElement)
        .value,
      ''
    );
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '4');

    // Dynamic future category from backend config renders and is selectable without UI changes
    await waitFor(() => {
      assert.ok(screen.getByTestId('skill-category-tab-water_sanitation_future'));
    });
    fireEvent.click(screen.getByTestId('skill-category-tab-water_sanitation_future'));
    assert.ok(screen.getByText('Mobile Water Filtration Setup'));
    fireEvent.click(screen.getByTestId('skill-toggle-mobile_water_filtration'));
    fireEvent.change(screen.getByTestId('skill-count-input-mobile_water_filtration'), {
      target: { value: '2' },
    });
    assert.equal(screen.getByTestId('total-skilled-people-count').textContent, '6');
  });
});
