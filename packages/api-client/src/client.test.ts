import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiClient, UniteCareApiClient } from './client';
import {
  ApiError,
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
} from './errors';

// ==============================================================================
// WP6-A Client Tests
// ==============================================================================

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
      assert.equal((err as UnauthorizedError).status, 401);
      assert.equal((err as UnauthorizedError).detail, 'Authentication required');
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
      assert.equal((err as ForbiddenError).status, 403);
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
      assert.equal((err as NotFoundError).status, 404);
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

// ==============================================================================
// WP6-C Client Tests
// ==============================================================================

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
      assert.equal((err as ApiError).status, 403);
      assert.match((err as ApiError).detail, /Only NGO owners/);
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

// ==============================================================================
// WP6-B Client Tests
// ==============================================================================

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

test('ApiClient preserves explicit empty baseUrl for same-origin Next.js rewrites', async () => {
  let calledUrl = '';
  const mockFetch: typeof fetch = async (input) => {
    calledUrl = String(input);
    return new Response(JSON.stringify({ status: 'ok' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({ baseUrl: '', fetchFn: mockFetch });
  await client.request('/auth/session');
  assert.equal(calledUrl, '/api/v1/auth/session');
});
