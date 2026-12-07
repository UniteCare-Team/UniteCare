import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiClient, TimeoutError } from '@unitecare/api-client';
import type {
  OfficerContextResponse,
  SessionMetadata,
} from '@unitecare/api-client';
import {
  resolveUserCapabilities,
  selectAuthorizedCapability,
} from '../services/capabilities';
import {
  buildVolunteerSubmissionPayload,
  detectPotentialBeneficiaryPii,
  OfflineReportStore,
} from '../services/offlineReports';
import { validateAttachmentCandidate } from '../services/attachments';
import { MemoryKeyValueStorage } from '../storage/keyValueStorage';

const BASE_SESSION: SessionMetadata = {
  session_id: 'sess-1',
  user_id: 'user-1',
  client_type: 'android',
  original_auth_method: 'otp',
  assurance_level: 'aal1',
  mfa_verified: false,
  created_at: '2026-12-05T10:00:00Z',
  expires_at: '2026-12-06T10:00:00Z',
};

function makeOfficerContext(
  overrides: Partial<OfficerContextResponse> = {}
): OfficerContextResponse {
  return {
    user_id: 'user-1',
    user_full_name: 'Asha Sen',
    user_email: 'asha@example.org',
    user_phone: '+919876543210',
    primary_actor_role: 'volunteer',
    roles: ['volunteer'],
    organization_id: 'org-1',
    organization_name: 'Seva Relief Foundation',
    organization_city: 'Kolkata',
    organization_state: 'West Bengal',
    is_org_wide_scope: false,
    accessible_branches: [
      {
        id: 'branch-1',
        name: 'South Kolkata Branch',
        branch_code: 'SKOL',
        is_headquarters: false,
        city: 'Kolkata',
        state_province: 'West Bengal',
      },
    ],
    can_access_workspace: false,
    can_review_submissions: false,
    can_manage_groups: false,
    can_manage_drafts: false,
    can_approve_ordinary_needs: false,
    can_additional_approve: false,
    can_access_approval_queue: false,
    can_manage_collaborations: false,
    can_manage_approval_policy: false,
    can_submit_field_report: true,
    ...overrides,
  };
}

test('Capability Resolution: approved volunteer, independent reporter, dual-capability switcher, and no public account', () => {
  // 1. Pure approved volunteer
  const vol = resolveUserCapabilities({
    session: BASE_SESSION,
    officerContext: makeOfficerContext(),
    dashboard: null,
    membershipRequests: [],
  });
  assert.deepEqual(vol.availableCapabilities, ['volunteer']);
  assert.equal(vol.canSwitchCapabilities, false);
  assert.equal(vol.canSubmitVolunteerFieldReport, true);
  assert.equal(vol.membership.homeBranch?.branch_code, 'SKOL');
  // Client cannot switch to unauthorized independent capability
  assert.equal(selectAuthorizedCapability(vol, 'independent'), 'volunteer');

  // 2. Dual-capability canonical identity
  const dual = resolveUserCapabilities({
    session: BASE_SESSION,
    officerContext: makeOfficerContext({
      roles: ['volunteer', 'independent_social_worker'],
    }),
    dashboard: null,
    membershipRequests: [],
  });
  assert.deepEqual(dual.availableCapabilities, ['volunteer', 'independent']);
  assert.equal(dual.canSwitchCapabilities, true);
  assert.equal(selectAuthorizedCapability(dual, 'independent'), 'independent');

  // 3. Restricted account cannot mutate/submit
  const restricted = resolveUserCapabilities({
    session: BASE_SESSION,
    officerContext: makeOfficerContext({ can_submit_field_report: false }),
    dashboard: null,
    membershipRequests: [],
    loginHintRestricted: true,
  });
  assert.equal(restricted.isRestricted, true);
  assert.equal(restricted.standing, 'restricted');
  assert.equal(restricted.canSubmitVolunteerFieldReport, false);

  // 4. Unapproved user with pending membership request gets pending_ngo_approval (NO public account)
  const pending = resolveUserCapabilities({
    session: BASE_SESSION,
    officerContext: makeOfficerContext({
      organization_id: null,
      organization_name: null,
      roles: [],
      accessible_branches: [],
      can_submit_field_report: false,
    }),
    dashboard: null,
    membershipRequests: [
      {
        id: 'req-1',
        organization_id: 'org-1',
        organization_name: 'Seva Relief Foundation',
        applicant_user_id: 'user-1',
        applicant_full_name: 'Asha Sen',
        applicant_email: 'asha@example.org',
        requested_role: 'volunteer',
        scope_type: 'organization',
        status: 'pending',
        created_at: '2026-12-05T09:00:00Z',
        updated_at: '2026-12-05T09:00:00Z',
      },
    ],
  });
  assert.deepEqual(pending.availableCapabilities, []);
  assert.equal(pending.standing, 'pending_ngo_approval');
  assert.equal(pending.defaultCapability, null);
});

test('OfflineReportStore: requires human confirmation, preserves drafts on network failure, and avoids duplicate parent submissions when retrying attachment upload', async () => {
  const kv = new MemoryKeyValueStorage();
  const store = new OfflineReportStore(kv, {
    readBase64: async () => 'JVBERi0xLjQK',
  });

  const draft = await store.saveDraft('user-1', {
    track: 'volunteer_field_submission',
    title: 'Waterlogging in Ward 12',
    description: 'About 25 households need dry rations and clean drinking water.',
    category: 'disaster_relief',
    urgency: 'high',
    locality: 'Ward 12',
    city: 'Kolkata',
    stateProvince: 'West Bengal',
    branchId: 'branch-1',
    attachments: [
      {
        localId: 'att-1',
        uri: 'file:///tmp/photo1.jpg',
        fileName: 'photo1.jpg',
        mimeType: 'image/jpeg',
        fileSizeBytes: 12000,
        attachmentKind: 'photograph',
        uploadStatus: 'pending',
      },
    ],
  });
  assert.equal(draft.syncState, 'draft');

  // Rejects without explicit human confirmation
  const noopApi = new ApiClient({ baseUrl: 'https://api.unitecare.test' });
  await assert.rejects(
    () => store.submitReport(noopApi, 'user-1', draft.localId, { humanConfirmed: false }),
    /human confirmation/i
  );

  // Simulate parent POST succeeding (201) while attachment POST fails (503) on attempt 1,
  // then succeeding on retry WITHOUT calling parent POST again!
  let parentPostCalls = 0;
  let attachmentPostCalls = 0;

  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const method = init?.method ?? 'GET';

    if (url.endsWith('/api/v1/needs-officer/submissions') && method === 'POST') {
      parentPostCalls += 1;
      const body = JSON.parse(String(init?.body));
      // Verify category & new agreed form fields are sent cleanly to FieldSubmissionCreateRequest
      assert.equal(body.category, 'disaster_relief');
      assert.ok(String(body.additional_notes).includes('[Need Category: Disaster Relief]'));
      return new Response(
        JSON.stringify({
          id: 'sub-999',
          title: body.title,
          short_description: body.description,
          description: body.description,
          submitter_user_id: 'user-1',
          submitter_name: 'Asha Sen',
          submitter_role: 'volunteer',
          organization_id: 'org-1',
          organization_name: 'Seva Relief Foundation',
          city: body.city,
          state_province: body.state_province,
          country_code: 'IN',
          urgency: body.urgency,
          status: 'submitted',
          attachment_count: 0,
          is_follow_up: false,
          attachments: [],
          assessment_group_ids: [],
          audit_history: [],
          submitted_at: '2026-12-05T11:00:00Z',
          updated_at: '2026-12-05T11:00:00Z',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (url.endsWith('/api/v1/needs-officer/submissions/sub-999/attachments') && method === 'POST') {
      attachmentPostCalls += 1;
      if (attachmentPostCalls === 1) {
        return new Response(JSON.stringify({ detail: 'Storage busy' }), {
          status: 503,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(
        JSON.stringify({
          id: 'att-server-1',
          submission_id: 'sub-999',
          attachment_kind: 'photograph',
          file_name: 'photo1.jpg',
          mime_type: 'image/jpeg',
          file_size_bytes: 12000,
          checksum_sha256: 'abc',
          is_private: true,
          download_url: '/api/v1/needs-officer/submissions/sub-999/attachments/att-server-1/download',
          preview_url: '/api/v1/needs-officer/submissions/sub-999/attachments/att-server-1/download?inline=true',
          created_at: '2026-12-05T11:01:00Z',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (url.endsWith('/api/v1/needs-officer/submissions/sub-999') && method === 'GET') {
      return new Response(
        JSON.stringify({
          id: 'sub-999',
          title: 'Waterlogging in Ward 12',
          short_description: 'About 25 households need dry rations and clean drinking water.',
          description: 'About 25 households need dry rations and clean drinking water.',
          submitter_user_id: 'user-1',
          submitter_name: 'Asha Sen',
          submitter_role: 'volunteer',
          organization_id: 'org-1',
          organization_name: 'Seva Relief Foundation',
          city: 'Kolkata',
          state_province: 'West Bengal',
          country_code: 'IN',
          urgency: 'high',
          status: 'submitted',
          attachment_count: 1,
          is_follow_up: false,
          attachments: [],
          assessment_group_ids: [],
          audit_history: [],
          submitted_at: '2026-12-05T11:00:00Z',
          updated_at: '2026-12-05T11:01:00Z',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    return new Response(JSON.stringify({ detail: 'Not found' }), {
      status: 404,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const api = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    bearerToken: 'token',
    fetchFn: mockFetch,
  });

  // Attempt 1: fails on attachment upload -> state must be failed_retry (NEVER submitted!)
  await assert.rejects(() =>
    store.submitReport(api, 'user-1', draft.localId, { humanConfirmed: true })
  );
  const afterFail = await store.getReport('user-1', draft.localId);
  assert.equal(afterFail?.syncState, 'failed_retry');
  assert.equal(afterFail?.backendRecordId, 'sub-999');
  assert.equal(afterFail?.title, 'Waterlogging in Ward 12'); // Content preserved!

  // Attempt 2: retries ONLY the failed attachment, does NOT re-create parent submission!
  const afterRetry = await store.submitReport(api, 'user-1', draft.localId, {
    humanConfirmed: true,
  });
  assert.equal(afterRetry.syncState, 'submitted');
  assert.equal(parentPostCalls, 1);
  assert.equal(attachmentPostCalls, 2);
  assert.equal(afterRetry.attachments[0].uploadStatus, 'uploaded');
  assert.equal(afterRetry.attachments[0].uploadedAttachmentId, 'att-server-1');

  // Verify user isolation: user-2 cannot see user-1's drafts
  assert.equal((await store.listReports('user-2')).length, 0);
});

test('OfflineReportStore: preserves all 8 agreed form sections and AI intake provenance across save/resume and payload build', async () => {
  const storage = new MemoryKeyValueStorage();
  const store = new OfflineReportStore(storage);

  const saved = await store.saveDraft('user-8sec', {
    track: 'volunteer_field_submission',
    title: 'Insulin shortage near Park Circus Clinic',
    description: '14 elderly diabetic patients require insulin vials and strips.',
    category: 'healthcare',
    urgency: 'critical',
    locality: 'Park Circus',
    pinCode: '700017',
    wardOrGp: 'Ward 64',
    landmark: 'Park Circus Clinic Gate 2',
    addressLine: 'Near Park Circus 7-Point Crossing',
    city: 'Kolkata',
    district: 'Kolkata',
    stateProvince: 'West Bengal',
    countryCode: 'IN',
    beneficiaryContactName: 'Clinic Coordinator',
    beneficiaryContactPhone: '+919830011223',
    beneficiaryContactEmail: 'clinic@example.org',
    affectedFamiliesCount: 14,
    affectedPeopleCount: 22,
    beneficiaryFamilyInfo: 'Elderly diabetic residents in low-income lane',
    additionalFeedback: 'Best visited between 9 AM and 12 PM',
    intakeProvenance: {
      extraction_mode: 'deterministic_text_parser',
      volunteer_reviewed: true,
    },
  });

  // Reload from persistent storage to verify offline resume
  const restored = await store.getReport('user-8sec', saved.localId);
  assert.ok(restored);
  assert.equal(restored.pinCode, '700017');
  assert.equal(restored.wardOrGp, 'Ward 64');
  assert.equal(restored.landmark, 'Park Circus Clinic Gate 2');
  assert.equal(restored.beneficiaryContactPhone, '+919830011223');
  assert.equal(restored.beneficiaryFamilyInfo, 'Elderly diabetic residents in low-income lane');
  assert.equal(restored.additionalFeedback, 'Best visited between 9 AM and 12 PM');

  const payload = buildVolunteerSubmissionPayload(restored);
  assert.equal(payload.pin_code, '700017');
  assert.equal(payload.ward_or_gp, 'Ward 64');
  assert.equal(payload.landmark, 'Park Circus Clinic Gate 2');
  assert.equal(payload.category, 'healthcare');
  assert.equal(payload.beneficiary_contact_name, 'Clinic Coordinator');
  assert.equal(payload.beneficiary_contact_phone, '+919830011223');
  assert.equal(payload.beneficiary_family_info, 'Elderly diabetic residents in low-income lane');
  assert.equal(payload.additional_feedback, 'Best visited between 9 AM and 12 PM');
  assert.equal(payload.intake_provenance?.volunteer_reviewed, true);
});

test('OfflineReportStore: guards uncertain timeout retries against blind duplication and validates PII/attachments', async () => {
  const kv = new MemoryKeyValueStorage();
  const store = new OfflineReportStore(kv);

  const draft = await store.saveDraft('user-1', {
    track: 'independent_need_report',
    title: 'Community clinic medicine shortage',
    description: 'Local primary health clinic needs oral rehydration packets for families.',
    category: 'healthcare',
    urgency: 'high',
    city: 'Howrah',
    stateProvince: 'West Bengal',
    discloseSource: false,
  });

  const timeoutApi = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: async () => {
      const err = new Error('Aborted');
      err.name = 'AbortError';
      throw err;
    },
  });

  await assert.rejects(
    () => store.submitReport(timeoutApi, 'user-1', draft.localId, { humanConfirmed: true }),
    (err: unknown) => err instanceof TimeoutError
  );

  const failed = await store.getReport('user-1', draft.localId);
  assert.equal(failed?.syncState, 'failed_retry');
  assert.equal(failed?.deliveryUncertain, true);

  // Must refuse blind resend without explicit acknowledgePossibleDuplicate
  await assert.rejects(
    () => store.submitReport(timeoutApi, 'user-1', draft.localId, { humanConfirmed: true }),
    /timed out/i
  );

  // Beneficiary PII guardrail
  assert.equal(
    detectPotentialBeneficiaryPii('Contact 9876543210 or Aadhaar 1234 5678 9012').detected,
    true
  );
  assert.equal(
    detectPotentialBeneficiaryPii('About 18 families in North Ward need blankets.').detected,
    false
  );

  // Attachment validation
  assert.equal(
    validateAttachmentCandidate({
      fileName: 'evidence.jpg',
      mimeType: 'image/jpeg',
      fileSizeBytes: 50000,
    }).valid,
    true
  );
  assert.equal(
    validateAttachmentCandidate({
      fileName: 'script.exe',
      mimeType: 'application/x-msdownload',
      fileSizeBytes: 500,
    }).valid,
    false
  );
  assert.equal(
    validateAttachmentCandidate({
      fileName: 'huge.pdf',
      mimeType: 'application/pdf',
      fileSizeBytes: 15 * 1024 * 1024,
    }).valid,
    false
  );
});
