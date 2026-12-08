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
