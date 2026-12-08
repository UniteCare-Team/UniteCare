import assert from 'node:assert/strict';
import test from 'node:test';
import { ApiClient } from './client';

test('ApiClient members namespace supports profile editing, availability updates, and volunteer assignment actions', async () => {
  const requests: Array<{ url: string; method: string; body: unknown }> = [];
  const api = new ApiClient({
    baseUrl: 'https://api.unitecare.test/api/v1',
    fetchFn: async (input, init) => {
      requests.push({
        url: String(input),
        method: init?.method || 'GET',
        body: init?.body ? JSON.parse(String(init.body)) : null,
      });
      return new Response(JSON.stringify({ ok: true, items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    },
  });

  await api.members.updateMyProfile({
    full_name: 'Priya Das',
    location_locality: 'Salt Lake',
    skills: ['First Aid'],
  });
  await api.members.getMyAvailability();
  await api.members.updateMyAvailability({ is_available: false, unavailable_reason: 'Rest day' });
  await api.members.listMyVolunteerAssignments('pending_acceptance');
  await api.members.acceptMyAssignment('asgn-1');
  await api.members.declineMyAssignment('asgn-2', 'Busy');
  await api.members.updateMyAssignmentProgress('asgn-1', {
    status: 'in_progress',
    progress_percent: 50,
    progress_notes: 'Halfway done',
  });
  await api.members.completeMyAssignment('asgn-1', {
    completion_notes: 'All done',
    completion_evidence: [],
  });
  await api.members.createOrganizationAssignment('org-1', {
    assigned_user_id: 'usr-1',
    title: 'Relief Kit Delivery',
    description: 'Deliver 20 kits to Ward 4',
    urgency: 'high',
  });

  assert.deepEqual(
    requests.map((r) => `${r.method} ${r.url.replace('https://api.unitecare.test/api/v1', '')}`),
    [
      'PATCH /me/profile',
      'GET /me/availability',
      'PATCH /me/availability',
      'GET /me/volunteer-assignments?status=pending_acceptance',
      'POST /me/volunteer-assignments/asgn-1/accept',
      'POST /me/volunteer-assignments/asgn-2/decline',
      'PATCH /me/volunteer-assignments/asgn-1/progress',
      'POST /me/volunteer-assignments/asgn-1/complete',
      'POST /organizations/org-1/assignments',
    ]
  );
});

test('ApiClient needs namespace supports reporter distribution, verification, exclusive acceptance, release, evidence, and audit endpoints', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test/api/v1',
    fetchFn: (async (url: string | URL | Request, init?: RequestInit) => {
      calls.push({
        url: String(url),
        method: init?.method || 'GET',
        body: typeof init?.body === 'string' ? init.body : undefined,
      });
      return new Response(
        JSON.stringify({
          id: 'need-1',
          items: [],
          total: 0,
          pending_verification_count: 0,
          verified_unclaimed_count: 0,
          skip: 0,
          limit: 50,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }) as typeof fetch,
  });

  await client.needs.listReporterSubmissions({ distribution_mode: 'all_eligible_ngos' });
  await client.needs.listMySubmissions();
  await client.needs.verify('need-1', { decision: 'verify', notes: 'Verified on site' });
  await client.needs.accept('need-1', { notes: 'Claiming operational delivery' });
  await client.needs.release('need-1', { reason: 'Releasing to verified pool' });
  await client.needs.listAudit('need-1');
  await client.needs.uploadEvidence('need-1', {
    file_name: 'photo.jpg',
    mime_type: 'image/jpeg',
    content_base64: 'AAAA',
    attachment_kind: 'photograph',
  });
  assert.equal(
    client.needs.getEvidenceDownloadUrl('need-1', 'att-1'),
    'https://api.unitecare.test/api/v1/needs/need-1/attachments/att-1/download'
  );

  assert.equal(calls.length, 7);
  assert.match(calls[0].url, /\/needs\/reporter-submissions\?distribution_mode=all_eligible_ngos/);
  assert.match(calls[1].url, /\/needs\/my-submissions$/);
  assert.equal(calls[2].method, 'POST');
  assert.match(calls[2].url, /\/needs\/need-1\/verify$/);
  assert.match(calls[3].url, /\/needs\/need-1\/accept$/);
  assert.match(calls[4].url, /\/needs\/need-1\/release$/);
  assert.match(calls[5].url, /\/needs\/need-1\/audit$/);
  assert.match(calls[6].url, /\/needs\/need-1\/attachments$/);
});
