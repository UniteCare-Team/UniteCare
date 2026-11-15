import test from 'node:test';
import assert from 'node:assert/strict';
import { UniteCareApiClient, ApiError } from './client';

test('UniteCareApiClient - listAdministrators serializes query params properly', async () => {
  let requestedUrl = '';
  let requestedMethod = '';

  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || 'GET';
    return new Response(JSON.stringify([{ grantId: 'g1', roleCode: 'ngo_hq_admin' }]), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  const res = await client.governance.listAdministrators('org-123', 'active', 'branch');
  assert.equal(requestedMethod, 'GET');
  assert.equal(
    requestedUrl,
    'https://api.unitecare.org/api/v1/organizations/org-123/administrators?status=active&scope_type=branch',
  );
  assert.equal(res.length, 1);
  assert.equal(res[0].grantId, 'g1');
});

test('UniteCareApiClient - issueInvitation posts payload correctly', async () => {
  let requestedBody = '';

  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    requestedBody = String(init?.body);
    return new Response(
      JSON.stringify({
        invitation: { id: 'inv-1', recipientEmail: 'admin@ngo.org' },
        delivery_successful: true,
        message: 'Sent',
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } },
    );
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  const res = await client.governance.issueInvitation('org-123', {
    recipient_email: 'admin@ngo.org',
    role_code: 'branch_admin',
    scope_type: 'branch',
    scope_id: 'branch-1',
  });

  assert.equal(res.delivery_successful, true);
  const parsed = JSON.parse(requestedBody);
  assert.equal(parsed.recipient_email, 'admin@ngo.org');
  assert.equal(parsed.role_code, 'branch_admin');
});

test('UniteCareApiClient - unhandled HTTP errors throw ApiError with detail', async () => {
  const mockFetch = (async () => {
    return new Response(JSON.stringify({ detail: 'Only NGO owners may appoint owners.' }), {
      status: 403,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  await assert.rejects(
    async () => {
      await client.governance.appointOwner('org-123', { user_id: 'user-456' });
    },
    (err: unknown) => {
      assert(err instanceof ApiError);
      assert.equal(err.status, 403);
      assert.match(err.detail, /Only NGO owners/);
      return true;
    },
  );
});

test('UniteCareApiClient - public invitations setupPassword calls correct endpoint', async () => {
  let requestedUrl = '';
  let requestedBody = '';

  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    requestedUrl = String(input);
    requestedBody = String(init?.body);
    return new Response(
      JSON.stringify({ success: true, message: 'Password set', user_id: 'u-1' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  const res = await client.invitations.setupPassword({
    token: 'raw_token_xyz',
    password: 'SecurePassword123!',
  });

  assert.equal(res.success, true);
  assert.equal(requestedUrl, 'https://api.unitecare.org/api/v1/auth/invitation/setup-password');
  const parsed = JSON.parse(requestedBody);
  assert.equal(parsed.token, 'raw_token_xyz');
});

test('UniteCareApiClient - getDetails uses POST with request body instead of query string', async () => {
  let requestedUrl = '';
  let requestedMethod = '';
  let requestedBody = '';

  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || 'GET';
    requestedBody = String(init?.body);
    return new Response(
      JSON.stringify({ is_valid: true, recipient_email: 'invitee@ngo.org' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  const res = await client.invitations.getDetails('secure_token_abc');
  assert.equal(requestedMethod, 'POST');
  assert.equal(requestedUrl, 'https://api.unitecare.org/api/v1/invitations/details');
  const parsed = JSON.parse(requestedBody);
  assert.equal(parsed.token, 'secure_token_abc');
  assert.equal(res.is_valid, true);
});

