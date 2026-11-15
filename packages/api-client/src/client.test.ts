import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiClient, UniteCareApiClient } from './client.js';
import { ForbiddenError, NotFoundError, UnauthorizedError, ApiError } from './errors.js';

test('ApiClient formats query parameters and executes GET request for organizations', async () => {
  let calledUrl = '';
  let calledHeaders: HeadersInit | undefined;

  const mockFetch: typeof fetch = async (input, init) => {
    calledUrl = String(input);
    calledHeaders = init?.headers;
    return new Response(
      JSON.stringify({
        items: [],
        total: 0,
        skip: 0,
        limit: 10,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'test-bearer-token',
  });

  const result = await client.organizations.list({ skip: 0, limit: 10, search: 'red cross' });
  assert.equal(result.total, 0);
  assert.equal(calledUrl, 'https://api.unitecare.test/organizations?search=red+cross&skip=0&limit=10');
  assert.equal((calledHeaders as Headers).get('Authorization'), 'Bearer test-bearer-token');
});

test('ApiClient maps 401 response to UnauthorizedError', async () => {
  const mockFetch: typeof fetch = async () => {
    return new Response(JSON.stringify({ detail: 'Authentication required' }), {
      status: 401,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({ baseUrl: 'https://api.unitecare.test', fetchFn: mockFetch });
  await assert.rejects(
    async () => {
      await client.organizations.getMe();
    },
    (err: unknown) => {
      assert(err instanceof UnauthorizedError);
      assert.equal(err.status, 401);
      assert.equal(err.detail, 'Authentication required');
      return true;
    }
  );
});

test('ApiClient maps 403 response to ForbiddenError', async () => {
  const mockFetch: typeof fetch = async () => {
    return new Response(JSON.stringify({ detail: 'Tenant access denied' }), {
      status: 403,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({ baseUrl: 'https://api.unitecare.test', fetchFn: mockFetch });
  await assert.rejects(
    async () => {
      await client.organizations.get('00000000-0000-0000-0000-000000000000');
    },
    (err: unknown) => {
      assert(err instanceof ForbiddenError);
      assert.equal(err.status, 403);
      return true;
    }
  );
});

test('ApiClient maps 404 response to NotFoundError', async () => {
  const mockFetch: typeof fetch = async () => {
    return new Response(JSON.stringify({ detail: 'Branch not found' }), {
      status: 404,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({ baseUrl: 'https://api.unitecare.test', fetchFn: mockFetch });
  await assert.rejects(
    async () => {
      await client.branches.get('00000000-0000-0000-0000-000000000000');
    },
    (err: unknown) => {
      assert(err instanceof NotFoundError);
      assert.equal(err.status, 404);
      return true;
    }
  );
});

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
    'https://api.unitecare.org/organizations/org-123/administrators?status=active&scope_type=branch',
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
    role_code: 'ngo_hq_admin',
  });
  assert.equal(res.delivery_successful, true);
  assert.equal(res.invitation.id, 'inv-1');
  assert.match(requestedBody, /"recipient_email":"admin@ngo.org"/);
});

test('UniteCareApiClient - onboarding createDraft posts payload correctly', async () => {
  let requestedBody = '';

  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    requestedBody = String(init?.body);
    return new Response(
      JSON.stringify({
        id: 'app-1',
        legal_name: 'Hope Foundation',
        status: 'draft',
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } },
    );
  }) as typeof fetch;

  const client = new UniteCareApiClient({
    baseUrl: 'https://api.unitecare.org',
    fetchFn: mockFetch,
  });

  const res = await client.onboarding.createDraft({
    legal_name: 'Hope Foundation',
    display_name: 'Hope',
    registration_number: 'WB/2026/01',
    official_email: 'contact@hope.org',
    official_phone: '+919876543210',
    address_line1: '12 Park Street',
    postal_code: '700016',
    primary_representative_name: 'John Doe',
    primary_representative_designation: 'President',
    primary_representative_email: 'john@hope.org',
    primary_representative_phone: '+919876543210',
  });

  assert.equal(res.id, 'app-1');
  assert.equal(res.legal_name, 'Hope Foundation');
  assert.match(requestedBody, /"legal_name":"Hope Foundation"/);
});
