import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiClient } from './client.js';
import { ForbiddenError, NotFoundError, UnauthorizedError } from './errors.js';

test('ApiClient formats query parameters and executes GET request', async () => {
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
  assert.equal(calledUrl, 'https://api.unitecare.test/api/v1/organizations?skip=0&limit=10&search=red+cross');
  assert.equal((calledHeaders as Record<string, string>)['Authorization'], 'Bearer test-bearer-token');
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

test('ApiClient fetches typed server-computed organization capabilities', async () => {
  let calledUrl = '';
  const mockFetch: typeof fetch = async (input) => {
    calledUrl = String(input);
    return new Response(
      JSON.stringify({
        can_view_branches: true,
        can_create_branches: true,
        can_update_profile: true,
        can_view_full_summary: true,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({ baseUrl: 'https://api.unitecare.test', fetchFn: mockFetch });
  const caps = await client.organizations.getCapabilities('org-alpha-123');

  assert.equal(calledUrl, 'https://api.unitecare.test/api/v1/organizations/org-alpha-123/capabilities');
  assert.equal(caps.can_create_branches, true);
  assert.equal(caps.can_update_profile, true);
  assert.equal(caps.can_view_branches, true);
  assert.equal(caps.can_view_full_summary, true);
});

test('ApiClient fetches typed server-computed branch capabilities', async () => {
  let calledUrl = '';
  const mockFetch: typeof fetch = async (input) => {
    calledUrl = String(input);
    return new Response(
      JSON.stringify({
        can_update: true,
        can_manage_structural_fields: false,
        allowed_status_transitions: ['standby'],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({ baseUrl: 'https://api.unitecare.test', fetchFn: mockFetch });
  const caps = await client.branches.getCapabilities('branch-beta-456');

  assert.equal(calledUrl, 'https://api.unitecare.test/api/v1/branches/branch-beta-456/capabilities');
  assert.equal(caps.can_update, true);
  assert.equal(caps.can_manage_structural_fields, false);
  assert.deepEqual(caps.allowed_status_transitions, ['standby']);
});
