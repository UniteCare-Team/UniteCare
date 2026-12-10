import assert from 'node:assert/strict';
import test from 'node:test';
import { ApiClient } from '@unitecare/api-client';
import { MOBILE_ONBOARDING_PROFILES } from '../services/onboardingProfiles';
import {
  getMobileDisplayRoles,
  resolveUserCapabilities,
  selectAuthorizedCapability,
} from '../services/capabilities';
import { MobileAuthService } from '../services/auth';
import { MemorySecureSessionStorage } from '../storage/secureSessionStorage';
import {
  buildVolunteerSubmissionPayload,
  mergeAiExtractedFields,
  OfflineReportStore,
  SUPPORTING_EVIDENCE_EXAMPLES,
  validateDraftForSubmission,
} from '../services/offlineReports';
import { MemoryKeyValueStorage } from '../storage/keyValueStorage';
import { MOBILE_URGENCY_SCALE } from '../services/urgencyScale';

test('Mobile role selection includes all 5 agreed profiles and never exposes NGO Owner', () => {
  const keys = MOBILE_ONBOARDING_PROFILES.map((p) => p.key);
  assert.deepEqual(keys, [
    'ngo_volunteer',
    'ngo_field_worker',
    'independent_field_reporter',
    'independent_social_worker',
    'donor',
  ]);
  const labels = MOBILE_ONBOARDING_PROFILES.map((p) => p.label.toLowerCase());
  assert.equal(
    labels.some((l) => l.includes('owner')),
    false
  );
});

test('Capability resolution supports Independent Social Worker and Donor without mandatory NGO membership and hides NGO Owner from mobile UI display', () => {
  const donorCaps = resolveUserCapabilities({
    session: {
      session_id: 's-donor-1',
      user_id: 'u-donor-1',
      client_type: 'android',
      original_auth_method: 'otp',
      assurance_level: 'aal1',
      mfa_verified: false,
      created_at: '2026-12-08T00:00:00Z',
      expires_at: '2026-12-15T00:00:00Z',
    },
    officerContext: {
      user_id: 'u-donor-1',
      user_full_name: 'Arjun Mehta',
      roles: ['donor'],
      primary_actor_role: 'donor',
      organization_id: null,
      organization_name: null,
      is_org_wide_scope: false,
      accessible_branches: [],
      can_access_workspace: false,
      can_review_submissions: false,
      can_manage_groups: false,
      can_manage_drafts: false,
      can_approve_ordinary_needs: false,
      can_additional_approve: false,
      can_access_approval_queue: false,
      can_manage_collaborations: false,
      can_manage_approval_policy: false,
      can_submit_field_report: false,
    },
    dashboard: null,
    membershipRequests: [],
    userProfile: {
      user_id: 'u-donor-1',
      full_name: 'Arjun Mehta',
      phone: '+919830011122',
      email: 'arjun@example.org',
      account_status: 'active',
      roles: ['donor'],
      skills: [],
      languages: ['English'],
      memberships: [],
    },
  });

  assert.equal(donorCaps.standing, 'active');
  assert.deepEqual(donorCaps.availableCapabilities, ['donor']);
  assert.equal(donorCaps.defaultCapability, 'donor');
  assert.equal(donorCaps.canSubmitVolunteerFieldReport, false);
  assert.equal(donorCaps.canViewNeedsPool, false);

  // Dual role NGO Owner + Volunteer hides ngo_owner in volunteer-facing mobile display
  const filtered = getMobileDisplayRoles(['ngo_owner', 'volunteer', 'donor']);
  assert.deepEqual(filtered, ['volunteer', 'donor']);
  assert.equal(
    selectAuthorizedCapability(donorCaps, 'volunteer'),
    'donor'
  );
});

test('MobileAuthService supports Donor OTP registration, Profile editing, Assignments accept/complete, and Availability updates', async () => {
  const calls: Array<{ url: string; method: string; body: unknown }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const method = init?.method || 'GET';
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ url, method, body });

    if (url.endsWith('/auth/otp/register')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          user_id: 'u-donor-9',
          identifier_id: 'id-1',
          phone: '+919800011223',
          role_code: 'donor',
          scope_type: 'platform',
          session: { session_id: 'sess-d9' },
          access_token: 'tok-donor-9',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/me/profile') && method === 'PATCH') {
      return new Response(
        JSON.stringify({
          user_id: 'u-donor-9',
          full_name: 'Arjun Updated',
          contact_email: 'arjun@example.org',
          account_status: 'active',
          roles: ['donor'],
          skills: [],
          languages: ['English', 'Hindi'],
          memberships: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/me/volunteer-assignments/a-1/accept')) {
      return new Response(
        JSON.stringify({
          assignment: {
            id: 'a-1',
            organization_id: 'org-1',
            assigned_user_id: 'u-vol-1',
            title: 'Medical Camp Triage',
            description: 'Assist triage desk',
            required_skills: ['First Aid'],
            urgency: 'high',
            status: 'accepted',
            progress_percent: 0,
            completion_evidence: [],
            created_at: '2026-12-08T00:00:00Z',
            updated_at: '2026-12-08T00:00:00Z',
          },
          availability: {
            is_available: false,
            is_locked: true,
            lock_reason:
              'Availability is temporarily locked while you complete an accepted assignment.',
            active_assignments_count: 1,
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/me/volunteer-assignments/a-1/progress')) {
      return new Response(
        JSON.stringify({
          assignment: {
            id: 'a-1',
            organization_id: 'org-1',
            assigned_user_id: 'u-vol-1',
            collaboration_id: 'collab-1',
            title: 'Medical Camp Triage',
            description: 'Assist triage desk',
            required_skills: ['First Aid'],
            urgency: 'high',
            status: 'in_progress',
            progress_percent: 10,
            progress_notes: 'Started field assignment execution.',
            reassignment_reason: 'Covered shift for unavailable volunteer',
            completion_evidence: [],
            created_at: '2026-12-08T00:00:00Z',
            updated_at: '2026-12-08T00:00:00Z',
          },
          availability: {
            is_available: false,
            is_locked: true,
            lock_reason: 'Active assignment',
            active_assignments_count: 1,
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/me/volunteer-assignments/a-1/complete')) {
      return new Response(
        JSON.stringify({
          assignment: {
            id: 'a-1',
            organization_id: 'org-1',
            assigned_user_id: 'u-vol-1',
            title: 'Medical Camp Triage',
            description: 'Assist triage desk',
            required_skills: ['First Aid'],
            urgency: 'high',
            status: 'completed',
            progress_percent: 100,
            completion_evidence: [],
            created_at: '2026-12-08T00:00:00Z',
            updated_at: '2026-12-08T00:00:00Z',
          },
          availability: {
            is_available: true,
            is_locked: false,
            lock_reason: null,
            active_assignments_count: 0,
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(JSON.stringify({}), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const storage = new MemorySecureSessionStorage();
  const auth = new MobileAuthService({
    baseUrl: 'https://api.unitecare.test/api/v1',
    secureStorage: storage,
    fetchFn: mockFetch,
  });

  const reg = await auth.registerIndependentWithOtp('ch-1', '123456', 'donor');
  assert.equal(reg.role_code, 'donor');
  assert.equal((await storage.getMetadata())?.lastCapability, 'donor');

  const updated = await auth.updateMyProfile({
    full_name: 'Arjun Updated',
    contact_email: 'arjun@example.org',
    languages: ['English', 'Hindi'],
  });
  assert.equal(updated.full_name, 'Arjun Updated');

  const accepted = await auth.acceptMyAssignment('a-1');
  assert.equal(accepted.availability.is_available, false);
  assert.equal(accepted.availability.is_locked, true);

  const started = await auth.updateMyAssignmentProgress('a-1', {
    status: 'in_progress',
    progress_percent: 10,
    progress_notes: 'Started field assignment execution.',
  });
  assert.equal(started.assignment.status, 'in_progress');
  assert.equal(started.assignment.collaboration_id, 'collab-1');
  assert.equal(
    started.assignment.reassignment_reason,
    'Covered shift for unavailable volunteer'
  );

  const completed = await auth.completeMyAssignment('a-1', {
    completion_notes: 'Completed triage shift',
    completion_evidence: [],
  });
  assert.equal(completed.availability.is_available, true);
  assert.equal(completed.availability.is_locked, false);
  assert.ok(calls.some((c) => c.url.endsWith('/me/profile') && c.method === 'PATCH'));
});

test('Urgency slider scale maps 1:1 to backend enums, AI extraction never overwrites manual entries without consent, and offline draft preserves GPS, optional families, and evidence', async () => {
  // 1. Urgency scale matches Need Draft form & backend enum contract
  assert.deepEqual(
    MOBILE_URGENCY_SCALE.map((u) => [u.value, u.label]),
    [
      ['low', 'Low'],
      ['medium', 'Moderate'],
      ['high', 'High'],
      ['critical', 'Critical'],
    ]
  );

  // 2. Supporting evidence guidance includes optional real-world examples
  assert.ok(SUPPORTING_EVIDENCE_EXAMPLES.length >= 6);

  // 3. AI extraction merge preserves manual values unless allowOverwriteManual = true
  const baseForm = {
    title: 'Volunteer Typed Title',
    description: '',
    locality: 'Ward 5',
    pinCode: '',
    wardOrGp: '',
    landmark: '',
    addressLine: '',
    city: 'Kolkata',
    district: '',
    stateProvince: 'West Bengal',
    contactName: '',
    contactPhone: '',
    contactEmail: '',
    peopleCount: '',
    familiesCount: '',
    beneficiaryFamilyInfo: '',
    additionalFeedback: '',
    category: 'healthcare' as const,
    urgency: 'medium' as const,
  };
  const extracted = {
    title: 'AI Suggested Title',
    description: 'Extracted field observation for flood clinic.',
    pin_code: '700091',
    affected_people_count: 28,
    urgency: 'high',
  };

  const safeMerge = mergeAiExtractedFields(baseForm, extracted, false);
  assert.equal(safeMerge.nextState.title, 'Volunteer Typed Title');
  assert.equal(safeMerge.nextState.description, 'Extracted field observation for flood clinic.');
  assert.equal(safeMerge.nextState.pinCode, '700091');
  assert.equal(safeMerge.nextState.peopleCount, '28');
  assert.equal(safeMerge.nextState.familiesCount, ''); // Never invented!
  assert.deepEqual(safeMerge.skippedManualFields, ['title']);

  const overwriteMerge = mergeAiExtractedFields(baseForm, extracted, true);
  assert.equal(overwriteMerge.nextState.title, 'AI Suggested Title');

  // 4. Offline draft preserves GPS, additional categories, optional affected families, and observation timestamp
  const store = new OfflineReportStore(new MemoryKeyValueStorage());
  const draft = await store.saveDraft('u-vol-1', {
    track: 'volunteer_field_submission',
    title: 'Ward 9 Medical & Ration Support',
    description: 'Verified clinic & food shortage after heavy rain.',
    category: 'healthcare',
    additionalCategories: ['food_and_nutrition'],
    urgency: 'critical',
    locality: 'Ward 9',
    city: 'Kolkata',
    stateProvince: 'West Bengal',
    affectedPeopleCount: 42,
    affectedFamiliesCount: null, // Optional & unknown
    geoLatitude: 22.5726,
    geoLongitude: 88.3639,
    geoAccuracyMeters: 15,
    geoCapturedAt: '2026-12-08T10:00:00Z',
    observedAt: '2026-12-08T09:30:00Z',
  });

  // Optional families = null passes validation; negative counts fail validation
  assert.deepEqual(validateDraftForSubmission(draft), []);
  const invalidIssues = validateDraftForSubmission({
    ...draft,
    affectedPeopleCount: -5,
    affectedFamiliesCount: -1,
  });
  assert.equal(invalidIssues.length, 2);

  const payload = buildVolunteerSubmissionPayload(draft);
  assert.equal(payload.affected_people_count, 42);
  assert.equal(payload.affected_families_count, null);
  assert.deepEqual(payload.additional_categories, ['food_and_nutrition']);
  assert.equal(payload.geo_latitude, 22.5726);
  assert.equal(payload.geo_longitude, 88.3639);
  assert.equal(payload.geo_accuracy_meters, 15);
  assert.equal(payload.observed_at, '2026-12-08T09:30:00Z');
  assert.ok(ApiClient);
});

test('Volunteer mobile service lists assigned deliveries, reports partial/failed outcomes, and uploads private evidence without self-verifying', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const body = typeof init?.body === 'string' ? init.body : undefined;
    calls.push({ url, method: init?.method || 'GET', body });

    if (url.endsWith('/me/deliveries')) {
      return new Response(
        JSON.stringify({
          items: [
            {
              id: 'dlv-m1',
              delivery_code: 'DLV-20261210-MOB1',
              need_id: 'need-1',
              collaboration_id: 'collab-1',
              organization_id: 'org-1',
              category: 'disaster_relief',
              resource_name: 'Clean Water Kits',
              unit: 'kits',
              expected_quantity: 50,
              dispatched_quantity: 50,
              verified_delivered_quantity: 0,
              status: 'dispatched',
              additional_evidence_requested: false,
              created_by_user_id: 'coord-1',
              version: 2,
              created_at: '2026-12-10T00:00:00Z',
              updated_at: '2026-12-10T00:00:00Z',
              evidence_count: 0,
              evidence_items: [],
              can_dispatch: false,
              can_report: true,
              can_verify: false,
              can_reverse: false,
              can_cancel: false,
              can_upload_evidence: true,
            },
          ],
          total: 1,
          counts_by_status: { dispatched: 1 },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (url.endsWith('/deliveries/dlv-m1/evidence')) {
      return new Response(
        JSON.stringify({
          id: 'ev-1',
          delivery_id: 'dlv-m1',
          uploaded_by_user_id: 'u-vol-1',
          evidence_kind: 'receipt_acknowledgement',
          file_name: 'receipt.pdf',
          mime_type: 'application/pdf',
          file_size_bytes: 128,
          checksum_sha256: 'abc123',
          review_status: 'pending',
          created_at: '2026-12-10T00:10:00Z',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }

    const parsed = body ? (JSON.parse(body) as { outcome?: string; reported_delivered_quantity?: number }) : {};
    return new Response(
      JSON.stringify({
        id: 'dlv-m1',
        delivery_code: 'DLV-20261210-MOB1',
        need_id: 'need-1',
        collaboration_id: 'collab-1',
        organization_id: 'org-1',
        category: 'disaster_relief',
        resource_name: 'Clean Water Kits',
        unit: 'kits',
        expected_quantity: 50,
        dispatched_quantity: 50,
        reported_delivered_quantity: parsed.reported_delivered_quantity ?? 30,
        verified_delivered_quantity: 0,
        reported_outcome: parsed.outcome ?? 'partial',
        status: parsed.outcome === 'failed' ? 'failed' : 'delivered_awaiting_verification',
        additional_evidence_requested: false,
        created_by_user_id: 'coord-1',
        version: 3,
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:20:00Z',
        evidence_count: 1,
        evidence_items: [],
        can_dispatch: false,
        can_report: false,
        can_verify: false,
        can_reverse: false,
        can_cancel: false,
        can_upload_evidence: false,
        verifications: [],
        audit_logs: [],
        impact_records: [],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const auth = new MobileAuthService({
    baseUrl: 'https://api.unitecare.test/api/v1',
    secureStorage: new MemorySecureSessionStorage(),
    fetchFn: mockFetch,
  });

  const listed = await auth.listMyDeliveries();
  assert.equal(listed.items.length, 1);
  assert.equal(listed.items[0].can_verify, false);

  const ev = await auth.uploadMyDeliveryEvidence('dlv-m1', {
    evidence_kind: 'receipt_acknowledgement',
    file_name: 'receipt.pdf',
    mime_type: 'application/pdf',
    content_base64: 'JVBERi0xLjQK',
  });
  assert.equal(ev.review_status, 'pending');

  const partial = await auth.reportMyDelivery('dlv-m1', {
    outcome: 'partial',
    reported_delivered_quantity: 30,
    report_notes: 'Remaining 20 held due to flooded bridge.',
    expected_version: 2,
  });
  assert.equal(partial.status, 'delivered_awaiting_verification');
  assert.equal(partial.verified_delivered_quantity, 0);
  assert.equal(partial.can_verify, false);

  const failed = await auth.reportMyDelivery('dlv-m1', {
    outcome: 'failed',
    reported_delivered_quantity: 0,
    report_notes: 'Site evacuated prior to arrival.',
    expected_version: 2,
  });
  assert.equal(failed.status, 'failed');
  assert.equal(failed.verified_delivered_quantity, 0);
});
