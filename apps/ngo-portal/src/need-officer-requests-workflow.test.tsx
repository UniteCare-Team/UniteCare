import React from 'react';
import { describe, test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
import {
  AppRouterContext,
  type AppRouterInstance,
} from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import { AuthContext } from './lib/auth-context';
import { LanguageProvider } from './context/LanguageContext';
import {
  OfficerWorkspaceContext,
  type OfficerWorkspaceContextValue,
} from './lib/officer-context';
import { apiClient } from './lib/api';
import type {
  FieldSubmissionDetail,
  OfficerContextResponse,
  OfficerNeedRequestDetail,
  OfficerNeedRequestListItem,
} from '@unitecare/api-client';
import PublicLayout from './app/(public)/layout';
import PublicHomePage from './app/(public)/page';
import OfficerNeedRequestsPage from './app/(workspace)/officer/requests/page';
import OfficerNeedRequestDetailPage from './app/(workspace)/officer/requests/[id]/page';
import { NeedInvestigationWorkspace } from './components/officer/NeedInvestigationWorkspace';

const pushedUrls: string[] = [];

const mockRouter: AppRouterInstance = {
  push: (url: string) => {
    pushedUrls.push(url);
  },
  replace: () => {},
  refresh: () => {},
  prefetch: async () => {},
  back: () => {},
  forward: () => {},
};

function makeOfficerContext(
  overrides: Partial<OfficerContextResponse> = {}
): OfficerContextResponse {
  return {
    user_id: 'u-off-1',
    user_full_name: 'Officer One',
    user_email: 'off@unitecare.org',
    user_phone: '+919830000101',
    primary_actor_role: 'needs_officer',
    roles: ['needs_officer'],
    organization_id: 'org-1',
    organization_name: 'Janaseva Relief Trust',
    organization_contact_email: 'hq@janaseva.org',
    organization_contact_phone: '+919830000100',
    organization_city: 'Kolkata',
    organization_state: 'West Bengal',
    is_org_wide_scope: true,
    accessible_branches: [
      {
        id: 'branch-hq',
        name: 'Kolkata HQ',
        branch_code: 'JAN-HQ',
        is_headquarters: true,
        city: 'Kolkata',
        state_province: 'West Bengal',
        contact_email: 'hq@janaseva.org',
        contact_phone: '+919830000100',
      },
      {
        id: 'branch-south',
        name: 'South 24 Parganas',
        branch_code: 'JAN-S2',
        is_headquarters: false,
        city: 'Baruipur',
        state_province: 'West Bengal',
        contact_email: 'south@janaseva.org',
        contact_phone: '+919830000102',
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
    ...overrides,
  };
}

function makeRequestItem(
  overrides: Partial<OfficerNeedRequestListItem> = {}
): OfficerNeedRequestListItem {
  return {
    id: 'req-crit-1',
    title: 'Critical Flood Ration Shortage — Sundarbans Ward 4',
    description: '42 families cut off by embankment breach need clean drinking water and dry rations.',
    short_description: '42 families cut off by embankment breach need clean drinking water.',
    category: 'food_and_nutrition',
    additional_categories: [],
    urgency: 'critical',
    verification_status: 'unverified',
    occupancy_status: 'unclaimed',
    occupancy_label: 'Open for NGO Intake',
    claimed_by_my_organization: false,
    is_occupied_by_other_ngo: false,
    claimed_by_organization_name: null,
    claimed_at: null,
    accepted_field_submission_id: null,
    inquiry_message: null,
    inquiry_requested_at: null,
    inquiry_requested_by_organization_name: null,
    inquiry_response: null,
    inquiry_responded_at: null,
    invalid_category: null,
    rejection_reason: null,
    evidence_count: 1,
    has_gps: true,
    geo_latitude: 22.165,
    geo_longitude: 88.812,
    locality: 'Gosaba Ward 4',
    city: 'Kolkata',
    district: 'South 24 Parganas',
    state_province: 'West Bengal',
    country_code: 'IN',
    affected_families_count: 42,
    affected_people_count: 168,
    required_resources: [],
    distribution_mode: 'all_eligible_ngos',
    target_organization_id: null,
    target_organization_name: null,
    reporter_reference: 'REP-A1B2C3',
    source_type: 'field_reporter',
    source_label: 'Independent Field Reporter',
    ai_assisted: false,
    review_flags: [],
    created_at: '2026-12-08T08:00:00Z',
    updated_at: '2026-12-08T08:00:00Z',
    can_accept: true,
    can_inquire: true,
    can_mark_invalid: true,
    ...overrides,
  };
}

function Wrapper({
  pathname = '/officer/requests',
  children,
}: {
  pathname?: string;
  children: React.ReactNode;
}) {
  const officerCtx: OfficerWorkspaceContextValue = {
    context: makeOfficerContext(),
    counts: {
      new_submissions_awaiting_review: 3,
      drafts_in_progress: 1,
      needs_awaiting_approval: 1,
      submissions_requiring_clarification: 0,
      need_requests_pending_count: 2,
      need_requests_inquiry_count: 1,
    },
    isLoading: false,
    error: null,
    selectedBranchId: '',
    setSelectedBranchId: () => {},
    refreshContext: async () => {},
    refreshCounts: async () => {},
  };

  return (
    <AppRouterContext.Provider value={mockRouter}>
      <PathnameContext.Provider value={pathname}>
        <SearchParamsContext.Provider value={new URLSearchParams()}>
          <LanguageProvider>
            <AuthContext.Provider
              value={{
                session: {
                  session_id: 'sess-off-1',
                  user_id: 'u-off-1',
                  client_type: 'web',
                  original_auth_method: 'password',
                  assurance_level: 'aal1',
                  mfa_verified: false,
                  created_at: '2026-12-08T08:00:00Z',
                  expires_at: '2026-12-15T08:00:00Z',
                },
                organization: { id: 'org-1', name: 'Janaseva Relief Trust' } as any,
                dashboard: {
                  dashboard_mode: 'verified_operational',
                  user: {
                    user_id: 'u-off-1',
                    full_name: 'Officer One',
                    email: 'off@unitecare.org',
                    roles: ['needs_officer'],
                  },
                } as any,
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
              <OfficerWorkspaceContext.Provider value={officerCtx}>
                {children}
              </OfficerWorkspaceContext.Provider>
            </AuthContext.Provider>
          </LanguageProvider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('Homepage Polish & Need Officer Requests Workflow', () => {
  const origListRequests = apiClient.needsOfficer.listRequests;
  const origGetRequest = apiClient.needsOfficer.getRequest;
  const origAcceptRequest = apiClient.needsOfficer.acceptRequest;
  const origInquireRequest = apiClient.needsOfficer.inquireRequest;
  const origMarkInvalid = apiClient.needsOfficer.markRequestInvalid;
  const origCorrectSubmission = apiClient.needsOfficer.correctSubmission;

  afterEach(() => {
    cleanup();
    pushedUrls.length = 0;
    apiClient.needsOfficer.listRequests = origListRequests;
    apiClient.needsOfficer.getRequest = origGetRequest;
    apiClient.needsOfficer.acceptRequest = origAcceptRequest;
    apiClient.needsOfficer.inquireRequest = origInquireRequest;
    apiClient.needsOfficer.markRequestInvalid = origMarkInvalid;
    apiClient.needsOfficer.correctSubmission = origCorrectSubmission;
  });

  test('Public header is compact single-line without duplicate hero CTAs and mobile menu toggles cleanly', () => {
    const { container } = render(
      <Wrapper pathname="/">
        <PublicLayout>
          <PublicHomePage />
        </PublicLayout>
      </Wrapper>
    );

    const header = container.querySelector('header');
    assert.ok(header, 'Expected public header');
    // Header must keep Sign In & navigation links, without repeating Apply as a New NGO / Volunteer CTA buttons inside header
    assert.equal(header.querySelector('a[href="/register"]'), null);
    assert.equal(header.querySelector('a[href="/login"]')?.getAttribute('href'), '/login');
    assert.ok(screen.getByRole('banner'));

    // Dark lockup must not wrap inside bg-white pill container in public header
    const lockupImg = header.querySelector('img[src*="unitecare-logo-lockup-dark.png"]');
    assert.ok(lockupImg, 'Expected transparent dark logo lockup in dark header');

    // Mobile drawer hidden initially, toggles open on click
    assert.equal(screen.queryByTestId('public-mobile-menu'), null);
    fireEvent.click(screen.getByTestId('public-mobile-menu-btn'));
    assert.ok(screen.getByTestId('public-mobile-menu'));

    // Hero owns Primary (NGO), Secondary (Volunteer), Tertiary (Existing User Sign In), plus slogan and footer download link
    const main = container.querySelector('main');
    assert.ok(main?.querySelector('a[href="/register"]'));
    assert.ok(main?.querySelector('a[href="/volunteer/apply"]'));
    assert.ok(main?.querySelector('a[href="/login"]'));
    assert.ok(container.querySelector('footer a[href="/download"]'));
    assert.ok(screen.getByText(/Connecting Needs\. United Care\./i));
  });

  test('OfficerNeedRequestsPage renders urgency-ordered requests, filter tabs, Inquiry, Invalid, and Accept -> Field Submission navigation', async () => {
    const critReq = makeRequestItem({
      id: 'req-crit-1',
      title: 'Critical Flood Ration Shortage',
      urgency: 'critical',
    });
    const highReq = makeRequestItem({
      id: 'req-high-2',
      title: 'High Medical Clinic Tents Needed',
      urgency: 'high',
    });

    let acceptedPayload: any = null;
    let inquiredPayload: any = null;
    let invalidPayload: any = null;

    apiClient.needsOfficer.listRequests = async () => ({
      items: [critReq, highReq],
      total: 2,
      skip: 0,
      limit: 20,
      pending_review_count: 2,
      inquiry_requested_count: 0,
      accepted_count: 0,
      invalid_count: 0,
    });
    apiClient.needsOfficer.inquireRequest = async (_id, payload) => {
      inquiredPayload = payload;
      return { ...critReq, verification_status: 'inquiry_requested', inquiry_message: payload.message, evidence_attachments: [], audit_history: [] } as OfficerNeedRequestDetail;
    };
    apiClient.needsOfficer.markRequestInvalid = async (_id, payload) => {
      invalidPayload = payload;
      return { ...highReq, verification_status: 'rejected', invalid_category: payload.invalid_category, rejection_reason: payload.reason, evidence_attachments: [], audit_history: [] } as OfficerNeedRequestDetail;
    };
    apiClient.needsOfficer.acceptRequest = async (_id, payload) => {
      acceptedPayload = payload;
      return {
        request: { ...critReq, claimed_by_my_organization: true, occupancy_status: 'claimed', accepted_field_submission_id: 'sub-901' },
        field_submission_id: 'sub-901',
        submission_title: critReq.title,
        message: 'Accepted into Field Submissions',
      } as any;
    };

    render(
      <Wrapper pathname="/officer/requests">
        <OfficerNeedRequestsPage />
      </Wrapper>
    );

    await waitFor(() => {
      assert.ok(screen.getByTestId('need-request-card-req-crit-1'));
      assert.ok(screen.getByTestId('need-request-card-req-high-2'));
    });

    // Inquiry flow
    fireEvent.click(screen.getByTestId('inquire-need-request-btn-req-crit-1'));
    fireEvent.change(screen.getByTestId('need-request-action-notes-input'), {
      target: { value: 'Confirm exact boat landing landmark and infant count.' },
    });
    fireEvent.click(screen.getByTestId('need-request-confirm-btn'));
    await waitFor(() => {
      assert.equal(inquiredPayload?.message, 'Confirm exact boat landing landmark and infant count.');
    });

    // Mark Invalid flow
    fireEvent.click(screen.getByTestId('invalid-need-request-btn-req-high-2'));
    fireEvent.change(screen.getByTestId('need-request-invalid-category-select'), {
      target: { value: 'fabricated' },
    });
    fireEvent.change(screen.getByTestId('need-request-action-notes-input'), {
      target: { value: 'Verified with local block medical officer that clinic already closed cleanly.' },
    });
    fireEvent.click(screen.getByTestId('need-request-confirm-btn'));
    await waitFor(() => {
      assert.equal(invalidPayload?.invalid_category, 'fabricated');
    });

    // Accept flow -> navigates directly to Field Submission (/officer/submissions/sub-901)
    fireEvent.click(screen.getByTestId('accept-need-request-btn-req-crit-1'));
    fireEvent.change(screen.getByTestId('need-request-action-notes-input'), {
      target: { value: 'Assigning Ward 4 intake team immediately.' },
    });
    fireEvent.click(screen.getByTestId('need-request-confirm-btn'));
    await waitFor(() => {
      assert.equal(acceptedPayload?.notes, 'Assigning Ward 4 intake team immediately.');
      assert.ok(pushedUrls.includes('/officer/submissions/sub-901'));
    });
  });

  test('OfficerNeedRequestsPage handles 409 conflict on concurrent accept without navigating away', async () => {
    const reqItem = makeRequestItem({ id: 'req-race-1' });
    let listCalls = 0;

    apiClient.needsOfficer.listRequests = async () => {
      listCalls += 1;
      return {
        items: [reqItem],
        total: 1,
        skip: 0,
        limit: 20,
        pending_review_count: 1,
        inquiry_requested_count: 0,
        accepted_count: 0,
        invalid_count: 0,
      };
    };
    apiClient.needsOfficer.acceptRequest = async () => {
      throw new Error('This reporter need has already been accepted by another NGO.');
    };

    render(
      <Wrapper pathname="/officer/requests">
        <OfficerNeedRequestsPage />
      </Wrapper>
    );

    await waitFor(() => assert.ok(screen.getByTestId('accept-need-request-btn-req-race-1')));
    fireEvent.click(screen.getByTestId('accept-need-request-btn-req-race-1'));
    fireEvent.click(screen.getByTestId('need-request-confirm-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('need-request-modal-error'));
      assert.equal(pushedUrls.length, 0);
      assert.ok(listCalls >= 2);
    });
  });

  test('OfficerNeedRequestDetailPage shows immutable details, inquiry Q&A, evidence, and audit timeline', async () => {
    const detail: OfficerNeedRequestDetail = {
      ...makeRequestItem({
        id: 'req-detail-1',
        verification_status: 'inquiry_requested',
        inquiry_message: 'Please share exact school gate landmark.',
        inquiry_response: 'East gate of Netaji School.',
      }),
      evidence_attachments: [
        {
          id: 'ev-1',
          file_name: 'camp-photo.png',
          mime_type: 'image/png',
          file_size_bytes: 2048,
          attachment_kind: 'photograph',
          caption: 'Ward 4 camp',
        } as any,
      ],
      audit_history: [
        {
          id: 'aud-1',
          need_id: 'req-detail-1',
          action: 'officer_inquiry_requested',
          from_status: 'pending',
          to_status: 'inquiry_requested',
          reason: 'Asked for school gate landmark.',
          actor_name: 'Officer One',
          actor_role: 'needs_officer',
          created_at: '2026-12-08T09:00:00Z',
        } as any,
      ],
    };

    apiClient.needsOfficer.getRequest = async () => detail;
    const paramsPromise = Promise.resolve({ id: 'req-detail-1' });
    await paramsPromise;

    await act(async () => {
      render(
        <Wrapper pathname="/officer/requests/req-detail-1">
          <React.Suspense fallback={<div>Loading...</div>}>
            <OfficerNeedRequestDetailPage params={paramsPromise} />
          </React.Suspense>
        </Wrapper>
      );
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('officer-need-request-detail-page'));
      assert.ok(screen.getByText('Please share exact school gate landmark.'));
      assert.ok(screen.getByText('East gate of Netaji School.'));
      assert.ok(screen.getByText('camp-photo.png'));
      assert.ok(screen.getByText('Asked for school gate landmark.'));
    });
  });

  test('NeedInvestigationWorkspace displays Reporter Provenance, Snapshot comparison, From Reporter tags, and unified edit form', async () => {
    const sub: FieldSubmissionDetail = {
      id: 'sub-901',
      source_community_need_id: 'req-crit-1',
      title: 'Critical Flood Ration Shortage',
      short_description: '42 families need rations.',
      description: '42 families cut off by embankment breach.',
      submitter_user_id: 'rep-1',
      submitter_name: 'Anita Devi',
      submitter_role: 'field_reporter',
      organization_id: 'org-1',
      organization_name: 'Janaseva Relief Trust',
      branch_id: 'branch-hq',
      branch_name: 'Kolkata HQ',
      locality: 'Gosaba Ward 4',
      city: 'Kolkata',
      district: 'South 24 Parganas',
      state_province: 'West Bengal',
      country_code: 'IN',
      address_line: null,
      affected_people_count: 168,
      affected_families_count: 42,
      urgency: 'critical',
      category: 'food_and_nutrition',
      status: 'submitted',
      verification_state: 'unverified',
      duplicate_review_state: 'pending_review',
      clinical_review_status: 'not_required',
      workflow_stage: 'incoming_triage',
      is_follow_up: false,
      attachment_count: 0,
      submitted_at: '2026-12-08T08:30:00Z',
      updated_at: '2026-12-08T08:30:00Z',
      intake_provenance: {
        origin: 'independent_reporter_request',
        source_community_need_id: 'req-crit-1',
      },
      original_submission_snapshot: {
        title: 'Critical Flood Ration Shortage',
        description: '42 families cut off by embankment breach.',
        city: 'Kolkata',
        locality: 'Gosaba Ward 4',
        affected_families_count: 42,
        submitted_at: '2026-12-08T08:00:00Z',
      },
      attachments: [],
      assessment_group_ids: [],
      audit_history: [],
    };

    let capturedCorrection: any = null;
    apiClient.needsOfficer.correctSubmission = async (_id, payload) => {
      capturedCorrection = payload;
      return { ...sub, landmark: payload.landmark || 'Netaji School Gate' };
    };

    render(
      <Wrapper pathname="/officer/submissions/sub-901">
        <NeedInvestigationWorkspace
          submission={sub}
          activeTab="overview"
          onTabChange={() => {}}
          onUpdated={() => {}}
        />
      </Wrapper>
    );

    // Provenance banner + View Need Request link + From Reporter tags + Original Snapshot toggle
    assert.ok(screen.getByTestId('submission-reporter-provenance'));
    assert.equal(
      screen.getByTestId('link-source-need-request').getAttribute('href'),
      '/officer/requests/req-crit-1'
    );
    assert.ok(screen.getAllByText('From Reporter').length >= 1);

    fireEvent.click(screen.getByTestId('toggle-original-snapshot-btn'));
    assert.ok(screen.getByTestId('original-reporter-snapshot-panel'));

    // Edit / Complete Field Details using the shared FieldSubmissionFormFields component
    fireEvent.click(screen.getByTestId('toggle-edit-field-details-btn'));
    assert.ok(screen.getByTestId('field-submission-edit-form'));
    fireEvent.change(screen.getByLabelText('Landmark'), {
      target: { value: 'Netaji School Gate' },
    });
    fireEvent.change(screen.getByTestId('field-correction-reason-input'), {
      target: { value: 'Completed landmark during phone verification.' },
    });
    fireEvent.click(screen.getByTestId('save-field-details-btn'));

    await waitFor(() => {
      assert.equal(capturedCorrection?.landmark, 'Netaji School Gate');
      assert.equal(
        capturedCorrection?.correction_reason,
        'Completed landmark during phone verification.'
      );
    });
  });
});
