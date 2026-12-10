import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiClient, UniteCareApiClient } from './client';
import { getTranslation, translations } from './i18n';
import {
  ApiError,
  ForbiddenError,
  NETWORK_FAILURE_MESSAGE,
  NetworkError,
  NotFoundError,
  RateLimitError,
  SERVICE_UNAVAILABLE_MESSAGE,
  ServiceUnavailableError,
  TimeoutError,
  UnauthorizedError,
  UpstreamChallengeError,
  ValidationError,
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

// ==============================================================================
// Resilient Response & Upstream Challenge Handling Tests
// ==============================================================================

test('ApiClient detects Cloudflare managed challenge HTML and never leaks raw HTML or tokens', async () => {
  const diagnostics: unknown[] = [];
  const challengeHtml = `<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title></head><body><script>window._cf_chl_opt={cType:'managed',cRay:'abc123',cH:'secret_challenge_token_xyz',host:'unitecare-backend.onrender.com',path:'/api/v1/onboarding/applications'};</script><script src="/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1"></script></body></html>`;

  const mockFetch: typeof fetch = async () => {
    return new Response(challengeHtml, {
      status: 403,
      headers: {
        'Content-Type': 'text/html; charset=UTF-8',
        'cf-mitigated': 'challenge',
        'cf-ray': 'abc123-BOM',
      },
    });
  };

  const client = new ApiClient({
    baseUrl: '',
    fetchFn: mockFetch,
    getAuthToken: () => 'super-secret-bearer-token',
    onDiagnostic: (entry) => diagnostics.push(entry),
  });

  await assert.rejects(
    async () => {
      await client.request('/onboarding/applications', 'POST', {
        legal_name: 'Test Org',
        password: 'DoNotLogThisPassword123!',
      });
    },
    (err: unknown) => {
      assert(err instanceof UpstreamChallengeError);
      assert(err instanceof ServiceUnavailableError);
      assert(!(err instanceof ForbiddenError));
      assert.equal(err.code, 'UPSTREAM_CHALLENGE');
      assert.equal(err.isUpstreamChallenge, true);
      assert.equal(err.status, 403);
      assert.equal(err.message, SERVICE_UNAVAILABLE_MESSAGE);
      assert.equal(err.detail, SERVICE_UNAVAILABLE_MESSAGE);
      assert(!err.message.includes('<html'));
      assert(!err.detail.includes('Just a moment'));
      assert(!JSON.stringify(err.raw).includes('secret_challenge_token_xyz'));
      return true;
    }
  );

  assert.equal(diagnostics.length, 1);
  const serializedDiag = JSON.stringify(diagnostics[0]);
  assert(serializedDiag.includes('"code":"UPSTREAM_CHALLENGE"'));
  assert(serializedDiag.includes('"/api/v1/onboarding/applications"'));
  assert(!serializedDiag.includes('DoNotLogThisPassword123!'));
  assert(!serializedDiag.includes('super-secret-bearer-token'));
  assert(!serializedDiag.includes('secret_challenge_token_xyz'));
  assert(!serializedDiag.includes('<html'));
});

test('ApiClient rejects malformed JSON response with safe ServiceUnavailableError', async () => {
  const diagnostics: unknown[] = [];
  const mockFetch: typeof fetch = async () => {
    return new Response('{"truncated": true', {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({
    baseUrl: '',
    fetchFn: mockFetch,
    onDiagnostic: (entry) => diagnostics.push(entry),
  });

  await assert.rejects(
    async () => client.request('/auth/session'),
    (err: unknown) => {
      assert(err instanceof ServiceUnavailableError);
      assert.equal(err.code, 'INVALID_RESPONSE');
      assert.equal(err.message, SERVICE_UNAVAILABLE_MESSAGE);
      return true;
    }
  );
  assert.equal(diagnostics.length, 1);
});

test('ApiClient handles empty 204, empty 200, and empty 503 responses safely', async () => {
  const client204 = new ApiClient({
    baseUrl: '',
    fetchFn: async () => new Response(null, { status: 204 }),
  });
  assert.equal(await client204.request('/onboarding/applications/1/documents/2', 'DELETE'), undefined);

  const clientEmpty200 = new ApiClient({
    baseUrl: '',
    fetchFn: async () => new Response('', { status: 200, headers: { 'Content-Type': 'application/json' } }),
  });
  assert.equal(await clientEmpty200.request('/auth/logout', 'POST'), undefined);

  const clientEmpty503 = new ApiClient({
    baseUrl: '',
    fetchFn: async () => new Response('', { status: 503 }),
    onDiagnostic: () => {},
  });
  await assert.rejects(
    async () => clientEmpty503.request('/auth/session'),
    (err: unknown) => {
      assert(err instanceof ServiceUnavailableError);
      assert.equal(err.status, 503);
      assert.equal(err.message, SERVICE_UNAVAILABLE_MESSAGE);
      return true;
    }
  );
});

test('ApiClient formats 422 Pydantic validation arrays safely without leaking password input', async () => {
  const mockFetch: typeof fetch = async () => {
    return new Response(
      JSON.stringify({
        detail: [
          {
            type: 'string_too_short',
            loc: ['body', 'password'],
            msg: 'String should have at least 8 characters',
            input: 'SensitivePwd',
          },
        ],
      }),
      { status: 422, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({ baseUrl: '', fetchFn: mockFetch });
  await assert.rejects(
    async () => client.registerApplicant({ full_name: 'Test', email: 't@example.org', password: 'short' }),
    (err: unknown) => {
      assert(err instanceof ValidationError);
      assert.equal(err.status, 422);
      assert.equal(err.code, 'VALIDATION_ERROR');
      assert.equal(err.detail, 'Password: String should have at least 8 characters');
      assert(!err.detail.includes('SensitivePwd'));
      assert(!err.detail.includes('[{'));
      return true;
    }
  );
});

test('ApiClient preserves safe structured 503 storage errors, rejects unsafe SQL errors, and parses direct registration', async () => {
  const storageDetail =
    'Document storage service is temporarily unavailable. Please try again shortly.';
  const storageClient = new ApiClient({
    baseUrl: '',
    fetchFn: async () =>
      new Response(
        JSON.stringify({
          detail: storageDetail,
          error_code: 'DOCUMENT_STORAGE_UNAVAILABLE',
        }),
        { status: 503, headers: { 'Content-Type': 'application/json' } }
      ),
    onDiagnostic: () => {},
  });

  await assert.rejects(
    async () =>
      storageClient.uploadDocument('app-1', {
        document_type: 'registration_certificate',
        file_name: 'cert.pdf',
        file_content_base64: 'JVBERi0xLjQ=',
      }),
    (err: unknown) => {
      assert(err instanceof ServiceUnavailableError);
      assert.equal(err.status, 503);
      assert.equal(err.code, 'DOCUMENT_STORAGE_UNAVAILABLE');
      assert.equal(err.detail, storageDetail);
      return true;
    }
  );

  // Unsafe SQL details even with error_code must collapse to generic SERVICE_UNAVAILABLE_MESSAGE
  const sqlLeakClient = new ApiClient({
    baseUrl: '',
    fetchFn: async () =>
      new Response(
        JSON.stringify({
          detail: 'sqlalchemy.exc.OperationalError: SELECT * FROM users failed',
          error_code: 'DOCUMENT_STORAGE_UNAVAILABLE',
        }),
        { status: 503, headers: { 'Content-Type': 'application/json' } }
      ),
    onDiagnostic: () => {},
  });

  await assert.rejects(
    async () => sqlLeakClient.request('/onboarding/register', 'POST', {}),
    (err: unknown) => {
      assert(err instanceof ServiceUnavailableError);
      assert.equal(err.detail, SERVICE_UNAVAILABLE_MESSAGE);
      assert(!err.detail.includes('sqlalchemy'));
      return true;
    }
  );

  // Direct applicant registration response includes honest email_verified state
  const directRegClient = new ApiClient({
    baseUrl: '',
    fetchFn: async () =>
      new Response(
        JSON.stringify({
          success: true,
          email: 'applicant@example.org',
          message:
            'Your account has been created successfully. You can now sign in and complete your NGO application.',
          email_verified: false,
          debug_raw_token: null,
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      ),
  });

  const regRes = await directRegClient.registerApplicant({
    full_name: 'Rohit Sharma',
    email: 'applicant@example.org',
    password: 'Valid8Ch',
  });
  assert.equal(regRes.success, true);
  assert.equal(regRes.email_verified, false);
  assert.match(regRes.message, /account has been created successfully/i);
  assert.equal('listPendingApplicantVerifications' in directRegClient, false);
  assert.equal('verifyPendingApplicant' in directRegClient, false);
});

test('ApiClient maps 429, 500, and 503 JSON responses safely without exposing stack traces', async () => {
  const client429 = new ApiClient({
    baseUrl: '',
    fetchFn: async () =>
      new Response(JSON.stringify({ detail: 'Rate limit exceeded. Try again later.' }), {
        status: 429,
        headers: { 'Content-Type': 'application/json' },
      }),
  });
  await assert.rejects(
    async () => client429.auth.login({ email: 'u@example.org', password: 'Password1234!' }),
    (err: unknown) => {
      assert(err instanceof RateLimitError);
      assert.equal(err.status, 429);
      assert.equal(err.code, 'RATE_LIMIT_EXCEEDED');
      assert.equal(err.retryable, true);
      assert.match(err.detail, /Rate limit exceeded/);
      return true;
    }
  );

  for (const statusCode of [500, 503]) {
    const client5xx = new ApiClient({
      baseUrl: '',
      fetchFn: async () =>
        new Response(
          JSON.stringify({ detail: 'Traceback (most recent call last): File "app/main.py", line 10' }),
          { status: statusCode, headers: { 'Content-Type': 'application/json' } }
        ),
      onDiagnostic: () => {},
    });
    await assert.rejects(
      async () => client5xx.request('/auth/login', 'POST', { email: 'u@example.org', password: 'x' }),
      (err: unknown) => {
        assert(err instanceof ServiceUnavailableError);
        assert.equal(err.status, statusCode);
        assert.equal(err.message, SERVICE_UNAVAILABLE_MESSAGE);
        assert(!err.detail.includes('Traceback'));
        return true;
      }
    );
  }
});

test('ApiClient maps network failures to NetworkError and request timeouts to TimeoutError', async () => {
  const netDiagnostics: unknown[] = [];
  const networkClient = new ApiClient({
    baseUrl: '',
    fetchFn: async () => {
      throw new TypeError('Failed to fetch');
    },
    onDiagnostic: (entry) => netDiagnostics.push(entry),
  });

  await assert.rejects(
    async () => networkClient.request('/auth/login?token=secret_query_token', 'POST', { password: 'Hidden' }),
    (err: unknown) => {
      assert(err instanceof NetworkError);
      assert.equal(err.code, 'NETWORK_ERROR');
      assert.equal(err.message, NETWORK_FAILURE_MESSAGE);
      return true;
    }
  );
  assert.equal(netDiagnostics.length, 1);
  assert(!JSON.stringify(netDiagnostics[0]).includes('secret_query_token'));
  assert(!JSON.stringify(netDiagnostics[0]).includes('Hidden'));

  const timeoutClient = new ApiClient({
    baseUrl: '',
    timeoutMs: 25,
    fetchFn: async (_input, init) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          const abortErr = new Error('The operation was aborted.');
          abortErr.name = 'AbortError';
          reject(abortErr);
        });
      }),
    onDiagnostic: () => {},
  });

  await assert.rejects(
    async () => timeoutClient.request('/onboarding/applications', 'POST', {}),
    (err: unknown) => {
      assert(err instanceof TimeoutError);
      assert.equal(err.code, 'TIMEOUT');
      assert.equal(err.message, SERVICE_UNAVAILABLE_MESSAGE);
      return true;
    }
  );
});

test('ApiClient exposes separate admin document preview and download URLs', () => {
  const client = new UniteCareApiClient({ baseUrl: '' });
  const previewUrl = client.getAdminDocumentPreviewUrl('app-123', 'doc-456');
  const downloadUrl = client.getAdminDocumentDownloadUrl('app-123', 'doc-456');

  assert.equal(
    previewUrl,
    '/api/v1/onboarding/admin/applications/app-123/documents/doc-456/preview'
  );
  assert.equal(
    downloadUrl,
    '/api/v1/onboarding/admin/applications/app-123/documents/doc-456/download'
  );
  assert.notEqual(previewUrl, downloadUrl);
  assert.equal(client.onboarding.getAdminDocumentPreviewUrl('app-123', 'doc-456'), previewUrl);
});

test('i18n getTranslation provides complete en, hi, bn dictionaries and safe English fallback', () => {
  const en = getTranslation('en');
  const hi = getTranslation('hi');
  const bn = getTranslation('bn');

  const enKeys = Object.keys(translations.en) as Array<keyof typeof translations.en>;
  for (const key of enKeys) {
    assert.ok(en[key] && en[key].length > 0, `Missing English key: ${String(key)}`);
    assert.ok(hi[key] && hi[key].length > 0, `Missing Hindi key: ${String(key)}`);
    assert.ok(bn[key] && bn[key].length > 0, `Missing Bengali key: ${String(key)}`);
  }

  // Spot check distinct translations across NGO workspace & Platform Admin
  assert.notEqual(hi.nav_membership_requests, en.nav_membership_requests);
  assert.notEqual(bn.nav_membership_requests, en.nav_membership_requests);
  assert.notEqual(hi.admin_doc_inspect_btn, en.admin_doc_inspect_btn);
  assert.notEqual(bn.admin_doc_inspect_btn, en.admin_doc_inspect_btn);

  // Unknown locale safely falls back to English
  const fallback = getTranslation('fr' as unknown as 'en');
  assert.equal(fallback.nav_overview, en.nav_overview);
});

test('ApiClient needs namespace formats pool/active queries and sends collaboration mutations', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];

  const mockFetch: typeof fetch = async (input, init) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    return new Response(
      JSON.stringify({
        items: [],
        total: 0,
        skip: 0,
        limit: 20,
        counts_by_status: { accepted: 0, in_progress: 0, completed: 0 },
        capabilities: {
          can_view_needs: true,
          can_create_need: true,
          can_request_collaboration: true,
          can_update_collaboration: true,
        },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-needs',
  });

  await client.needs.listPool({ search: 'water', category: 'disaster_relief', urgency: 'critical', limit: 20 });
  await client.needs.listActive({ status: 'in_progress', limit: 20 });
  await client.needs.get('need-123');
  await client.needs.requestCollaboration('need-123', {
    proposed_contribution: 'Delivering 200L drinking water',
  });
  await client.needs.updateCollaboration('need-123', 'collab-456', {
    status: 'in_progress',
    progress_percent: 45,
  });
  await client.needs.reviewCollaboration('need-123', 'collab-456', {
    decision: 'approve',
    decision_reason: 'Verified capacity',
  });

  assert.equal(
    calls[0].url,
    'https://api.unitecare.test/api/v1/needs/pool?search=water&category=disaster_relief&urgency=critical&limit=20'
  );
  assert.equal(
    calls[1].url,
    'https://api.unitecare.test/api/v1/needs/active?status=in_progress&limit=20'
  );
  assert.equal(calls[2].url, 'https://api.unitecare.test/api/v1/needs/need-123');
  assert.equal(calls[3].method, 'POST');
  assert.equal(calls[3].url, 'https://api.unitecare.test/api/v1/needs/need-123/collaborations');
  assert.equal(calls[4].method, 'PATCH');
  assert.equal(
    calls[4].url,
    'https://api.unitecare.test/api/v1/needs/need-123/collaborations/collab-456'
  );
  assert.equal(calls[5].method, 'POST');
  assert.equal(
    calls[5].url,
    'https://api.unitecare.test/api/v1/needs/need-123/collaborations/collab-456/review'
  );
});

test('ApiClient needsOfficer namespace serializes filters, approvals, and attachment URLs cleanly', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    return new Response(JSON.stringify({ items: [], total: 0, skip: 0, limit: 25 }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  await client.needsOfficer.getOverview({ branch_id: 'branch-1' });
  await client.needsOfficer.listSubmissions({ status: 'submitted', urgency: 'high', search: 'ward' });
  await client.needsOfficer.decideApproval('need-99', { decision: 'approved' });
  await client.needsOfficer.publishCollaborationRequest('cr-77');
  const dlUrl = client.needsOfficer.getAttachmentDownloadUrl('sub-1', 'att-2', true);

  assert.equal(
    calls[0].url,
    'https://api.unitecare.test/api/v1/needs-officer/overview?branch_id=branch-1'
  );
  assert.equal(
    calls[1].url,
    'https://api.unitecare.test/api/v1/needs-officer/submissions?status=submitted&urgency=high&search=ward'
  );
  assert.equal(calls[2].method, 'POST');
  assert.equal(
    calls[2].url,
    'https://api.unitecare.test/api/v1/needs-officer/approvals/need-99/decision'
  );
  assert.equal(
    calls[3].url,
    'https://api.unitecare.test/api/v1/needs-officer/collaborations/cr-77/publish'
  );
  assert.equal(
    dlUrl,
    'https://api.unitecare.test/api/v1/needs-officer/submissions/sub-1/attachments/att-2/download?inline=true'
  );
});

test('ApiClient auth OTP methods serialize mobile OTP request and web OTP login cleanly', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    if (String(input).endsWith('/auth/otp/request')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          message: 'If the phone number is eligible, an OTP has been sent.',
          challenge_id: 'ch-otp-1',
          resend_cooldown_seconds: 30,
          expires_in_seconds: 300,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        status: 'ok',
        user_id: 'user-vol-1',
        auth_method: 'otp',
        assurance_level: 'aal1',
        mfa_verified: false,
        is_restricted: false,
        roles: ['volunteer'],
        session: { session_id: 'sess-otp-1' },
        access_token: null,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
  });

  const reqRes = await client.auth.requestOtp({ phone: '+919876543210' });
  assert.equal(reqRes.challenge_id, 'ch-otp-1');
  assert.equal(calls[0].url, 'https://api.unitecare.test/api/v1/auth/otp/request');
  assert.equal(calls[0].method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].body || '{}'), {
    phone: '+919876543210',
    purpose: 'login',
  });

  const loginRes = await client.auth.loginWithOtp({
    challenge_id: 'ch-otp-1',
    otp_code: '481920',
  });
  assert.equal(loginRes.auth_method, 'otp');
  assert.deepEqual(loginRes.roles, ['volunteer']);
  assert.equal(calls[1].url, 'https://api.unitecare.test/api/v1/auth/otp/login');
  assert.equal(calls[1].method, 'POST');
  assert.deepEqual(JSON.parse(calls[1].body || '{}'), {
    challenge_id: 'ch-otp-1',
    otp_code: '481920',
    client_type: 'web',
  });
});

test('ApiClient supports OTP registration, phone change, and logout-all endpoints for mobile', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    calls.push({ url, method: init?.method || 'GET', body: typeof init?.body === 'string' ? init.body : undefined });
    if (url.endsWith('/api/v1/auth/otp/register')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          user_id: 'u-ind-1',
          identifier_id: 'id-1',
          phone: '+919876543210',
          role_code: 'independent_social_worker',
          scope_type: 'platform',
          session: { session_id: 's-1' },
          access_token: 'tok-android-1',
        }),
        { status: 201, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/api/v1/auth/otp/phone-change/request')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          message: 'OTP sent.',
          challenge_id: 'ch-pc-1',
          resend_cooldown_seconds: 30,
          expires_in_seconds: 300,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/api/v1/auth/otp/phone-change/verify')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          identifier_id: 'id-2',
          phone: '+919876543211',
          is_primary: true,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/api/v1/auth/logout-all')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          message: 'All active sessions have been terminated.',
          revoked_count: 2,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    bearerToken: 'tok-android-1',
    fetchFn: mockFetch,
  });

  const reg = await client.auth.registerWithOtp({
    challenge_id: 'ch-reg-1',
    otp_code: '123456',
    role_code: 'independent_social_worker',
  });
  assert.equal(reg.access_token, 'tok-android-1');
  assert.deepEqual(JSON.parse(calls[0].body || '{}'), {
    challenge_id: 'ch-reg-1',
    otp_code: '123456',
    role_code: 'independent_social_worker',
    scope_type: 'platform',
  });

  const pcReq = await client.auth.requestPhoneChange({ new_phone: '+919876543211' });
  assert.equal(pcReq.challenge_id, 'ch-pc-1');

  const pcVer = await client.auth.verifyPhoneChange({
    challenge_id: 'ch-pc-1',
    otp_code: '654321',
  });
  assert.equal(pcVer.phone, '+919876543211');
  assert.equal(pcVer.is_primary, true);

  const loAll = await client.auth.logoutAll();
  assert.equal(loAll.revoked_count, 2);
});

test('ApiClient volunteers.createApplication forwards optional Idempotency-Key header cleanly', async () => {
  const capturedHeaders: Record<string, string>[] = [];
  const mockFetch: typeof fetch = async (_input, init) => {
    const hdrs = (init?.headers || {}) as Record<string, string>;
    capturedHeaders.push(hdrs);
    return new Response(
      JSON.stringify({
        status: 'ok',
        application: {
          id: 'app-vol-1',
          application_code: 'VOL-2026-0001',
          status: 'submitted',
        },
        message: 'Submitted',
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
  });

  await client.volunteers.createApplication({} as any, 'idem-vol-retry-001');
  assert.equal(capturedHeaders[0]['Idempotency-Key'], 'idem-vol-retry-001');

  await client.volunteers.createApplication({} as any);
  assert.equal(capturedHeaders[1]['Idempotency-Key'], undefined);
});

test('ApiClient preserves structured 413/415/422 document validation codes on ValidationError', async () => {
  const mockFetch: typeof fetch = async (input) => {
    const url = String(input);
    if (url.includes('too-large')) {
      return new Response(
        JSON.stringify({
          detail: 'File size exceeds maximum permitted limit of 10 MB.',
          error_code: 'DOCUMENT_TOO_LARGE',
        }),
        { status: 413, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        detail: "File extension '.pdf' does not match PNG content.",
        error_code: 'DOCUMENT_EXTENSION_CONTENT_MISMATCH',
      }),
      { status: 422, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
  });

  await assert.rejects(
    () => client.request('/volunteers/too-large', 'POST', {}),
    (err: any) => err.status === 413 && err.code === 'DOCUMENT_TOO_LARGE'
  );
  await assert.rejects(
    () => client.request('/volunteers/mismatch', 'POST', {}),
    (err: any) => err.status === 422 && err.code === 'DOCUMENT_EXTENSION_CONTENT_MISMATCH'
  );
});

test('ApiClient fetchBinary forwards auth credentials, handles binary PDF/images, and classifies 401/403/404/HTML challenges', async () => {
  const captured: Array<{ url: string; credentials?: RequestCredentials; auth?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const hdrs = (init?.headers || {}) as Record<string, string>;
    captured.push({
      url,
      credentials: init?.credentials,
      auth: hdrs['Authorization'],
    });
    if (url.includes('government-id/file/front')) {
      return new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), {
        status: 200,
        headers: {
          'Content-Type': 'image/png',
          'Content-Disposition': 'inline; filename="gov-id-masked_aadhaar-front.png"',
        },
      });
    }
    if (url.includes('documents/doc-pdf/file')) {
      return new Response(new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d]), {
        status: 200,
        headers: {
          'Content-Type': 'application/pdf',
          'Content-Disposition': 'attachment; filename="cert.pdf"',
        },
      });
    }
    if (url.includes('expired')) {
      return new Response(JSON.stringify({ detail: 'Session expired' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (url.includes('forbidden')) {
      return new Response(JSON.stringify({ detail: 'Access denied' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (url.includes('missing')) {
      return new Response(JSON.stringify({ detail: 'Document not found' }), {
        status: 404,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    return new Response('<!doctype html><html><body>Challenge</body></html>', {
      status: 200,
      headers: { 'Content-Type': 'text/html' },
    });
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    bearerToken: 'tok-ngo-admin',
    fetchFn: mockFetch,
  });

  const front = await client.volunteers.fetchOrgGovIdFile('org-1', 'app-1', 'front');
  assert.equal(front.contentType, 'image/png');
  assert.equal(front.fileName, 'gov-id-masked_aadhaar-front.png');
  assert.equal(front.blob.size, 4);
  assert.equal(captured[0].credentials, 'include');
  assert.equal(captured[0].auth, 'Bearer tok-ngo-admin');
  assert.equal(
    captured[0].url,
    'https://api.unitecare.test/api/v1/organizations/org-1/volunteers/applications/app-1/government-id/file/front'
  );

  const pdf = await client.volunteers.fetchOrgDocumentFile('org-1', 'app-1', 'doc-pdf', {
    download: true,
  });
  assert.equal(pdf.contentType, 'application/pdf');
  assert.equal(pdf.fileName, 'cert.pdf');
  assert.equal(
    captured[1].url,
    'https://api.unitecare.test/api/v1/organizations/org-1/volunteers/applications/app-1/documents/doc-pdf/file?download=true'
  );

  await assert.rejects(
    () => client.fetchBinary('/organizations/org-1/expired'),
    (err: any) => err instanceof UnauthorizedError && err.status === 401
  );
  await assert.rejects(
    () => client.fetchBinary('/organizations/org-1/forbidden'),
    (err: any) => err instanceof ForbiddenError && err.status === 403
  );
  await assert.rejects(
    () => client.fetchBinary('/organizations/org-1/missing'),
    (err: any) => err instanceof NotFoundError && err.status === 404
  );
  await assert.rejects(
    () => client.fetchBinary('/organizations/org-1/challenge'),
    (err: any) => err instanceof UpstreamChallengeError
  );
});

test('ApiClient supports Phase 3 verifySimilarityMatch and ai.getStatus endpoints', async () => {
  const calls: Array<{ url: string; method: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    calls.push({ url: String(input), method: init?.method || 'GET' });
    if (String(input).endsWith('/ai/status')) {
      return new Response(
        JSON.stringify({
          ai_enabled: false,
          user_ai_assist_enabled: true,
          effective_ai_available: false,
          external_ai_available: false,
          zero_billing_enforced: true,
          allow_paid_models: false,
          allow_billing_upgrade: false,
          allow_automatic_credit_purchase: false,
          environment: 'test',
          multi_instance_accounting_scope: 'database_persistent',
          configured_provider_categories: [],
          providers: [],
          tasks: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        id: 'match-1',
        source_submission_id: 'sub-1',
        target_submission_id: 'sub-2',
        other_submission_id: 'sub-2',
        other_submission_title: 'Ward 4 Water Need',
        other_submission_category: 'environment',
        other_submission_urgency: 'high',
        other_submission_status: 'submitted',
        similarity_score: 0.84,
        confidence_band: 'high_similarity',
        layer_scores: {},
        explanations: ['Same PIN code'],
        conflicts: [],
        decision_state: 'suggested',
        match_eligibility_state: 'candidate_ranked',
        is_ai_supported_match: false,
        presentation_label: 'Unverified Candidate (Deterministic)',
        human_review_required: true,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const status = await client.ai.getStatus();
  assert.equal(status.ai_enabled, false);
  assert.equal(calls[0].url, 'https://api.unitecare.test/api/v1/ai/status');
  assert.equal(calls[0].method, 'GET');

  const verified = await client.needsOfficer.verifySimilarityMatch('match-1');
  assert.equal(verified.is_ai_supported_match, false);
  assert.equal(verified.presentation_label, 'Unverified Candidate (Deterministic)');
  assert.equal(calls[1].url, 'https://api.unitecare.test/api/v1/needs-officer/matches/match-1/verify');
  assert.equal(calls[1].method, 'POST');
});

test('Phase 4 cluster context verification and human review endpoints', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method || 'GET';
    const body = typeof init?.body === 'string' ? init.body : undefined;
    calls.push({ url, method, body });

    if (url.endsWith('/verify')) {
      return new Response(
        JSON.stringify({
          id: 'grp-1',
          title: 'Suggested: Food & Nutrition — Gosaba Block',
          status: 'suggested',
          submission_count: 2,
          has_conflicts: false,
          cluster_eligibility_state: 'verification_unavailable',
          is_ai_supported_cluster: false,
          cluster_presentation_label: 'Verification Unavailable — Unverified Candidate Cluster',
          human_review_required: true,
          ai_verification_status: 'unavailable',
          ai_verification_stale: false,
          created_by_name: 'Officer A',
          created_at: '2026-12-09T10:00:00Z',
          updated_at: '2026-12-09T10:00:00Z',
          submissions: [],
          conflicts: [],
          audit_history: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    return new Response(
      JSON.stringify({
        id: 'grp-1',
        title: 'Suggested: Food & Nutrition — Gosaba Block',
        status: 'in_review',
        submission_count: 2,
        has_conflicts: false,
        cluster_eligibility_state: 'human_confirmed',
        is_ai_supported_cluster: false,
        cluster_presentation_label: 'Human-Confirmed Cluster',
        human_review_required: false,
        human_review_decision: 'confirmed',
        created_by_name: 'Officer A',
        created_at: '2026-12-09T10:00:00Z',
        updated_at: '2026-12-09T10:05:00Z',
        submissions: [],
        conflicts: [],
        audit_history: [],
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const verified = await client.needsOfficer.verifyAssessmentGroup('grp-1');
  assert.equal(verified.is_ai_supported_cluster, false);
  assert.equal(verified.cluster_eligibility_state, 'verification_unavailable');
  assert.equal(calls[0].url, 'https://api.unitecare.test/api/v1/needs-officer/groups/grp-1/verify');
  assert.equal(calls[0].method, 'POST');

  const reviewed = await client.needsOfficer.reviewAssessmentGroup('grp-1', {
    decision: 'confirmed',
    notes: 'Officer verified manually',
  });
  assert.equal(reviewed.human_review_decision, 'confirmed');
  assert.equal(reviewed.cluster_eligibility_state, 'human_confirmed');
  assert.equal(calls[1].url, 'https://api.unitecare.test/api/v1/needs-officer/groups/grp-1/review');
  assert.equal(calls[1].method, 'POST');
  assert.deepEqual(JSON.parse(calls[1].body || '{}'), {
    decision: 'confirmed',
    notes: 'Officer verified manually',
  });
});

test('Phase 5 Need Draft AI assistance endpoint forwards draft_id and parses readiness fields', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    return new Response(
      JSON.stringify({
        suggested_title: 'Emergency Dry Food Ration Kits — Gosaba Block',
        problem_summary: 'Structured summary for human review.',
        category: 'food_and_nutrition',
        urgency: 'high',
        locality: 'Gosaba Block',
        city: 'South 24 Parganas',
        state_province: 'West Bengal',
        country_code: 'IN',
        recommended_resources: [{ name: 'Food Ration Kits', quantity: 40, unit: 'kits' }],
        evidence_summary: 'Synthesized from 2 non-PII field report(s).',
        source_report_references: [],
        uncertain_fields: ['required_resources'],
        verification_warnings: ['Confirm counts before submitting.'],
        ai_provenance: { mode: 'assistive_local_synthesis', external_ai_used: false },
        readiness_state: 'conflicting_source_information',
        readiness_label: 'Conflicting Source Information — Officer Resolution Required',
        ai_availability_state: 'ai_disabled',
        external_ai_used: false,
        human_review_required: true,
        missing_information: ['Target delivery date'],
        ambiguities: [],
        conflicting_evidence: ['Conflicting affected family counts (25, 40)'],
        source_context_fingerprint: 'abcdef0123456789',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const res = await client.needsOfficer.assistDraftWithAi({
    assessment_group_id: 'grp-1',
    source_submission_ids: ['sub-1', 'sub-2'],
    draft_id: 'draft-1',
  });
  assert.equal(calls[0].url, 'https://api.unitecare.test/api/v1/needs-officer/drafts/assist');
  assert.equal(calls[0].method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].body || '{}'), {
    assessment_group_id: 'grp-1',
    source_submission_ids: ['sub-1', 'sub-2'],
    draft_id: 'draft-1',
  });
  assert.equal(res.readiness_state, 'conflicting_source_information');
  assert.equal(res.ai_availability_state, 'ai_disabled');
  assert.equal(res.external_ai_used, false);
  assert.equal(res.human_review_required, true);
  assert.equal(res.conflicting_evidence?.length, 1);
});

test('Phase 6 NGO Document & Field-Report Understanding endpoint posts payload and parses state/provenance', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    return new Response(
      JSON.stringify({
        id: 'sub-601',
        title: 'Flood Ration Assessment',
        description: '35 households need ration kits.',
        submitter_user_id: 'user-1',
        organization_id: 'org-1',
        country_code: 'IN',
        urgency: 'high',
        category: 'food_and_nutrition',
        status: 'submitted',
        verification_state: 'under_review',
        duplicate_review_state: 'pending_review',
        clinical_review_status: 'not_required',
        workflow_stage: 'incoming_triage',
        is_follow_up: false,
        attachment_count: 1,
        submitted_at: '2026-07-12T09:00:00Z',
        updated_at: '2026-07-12T09:05:00Z',
        attachments: [],
        assessment_group_ids: [],
        audit_history: [],
        ai_extraction_result: {
          summary: '35 households need dry food ration kits in Gosaba Block.',
          _phase6_meta: {
            task_id: 'field_report_understanding',
            understanding_state: 'needs_clarification',
          },
        },
        ai_understanding_state: 'needs_clarification',
        ai_understanding_stale: false,
        ai_understanding_stale_reason: null,
        ai_understanding_provenance: {
          task_id: 'field_report_understanding',
          human_review_required: true,
          missing_fields: ['storage_capacity'],
          conflicting_statements: [],
        },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const res = await client.needsOfficer.understandSubmission('sub-601', {
    document_kind: 'ngo_document',
    attachment_id: 'att-1',
    language_hint: 'en',
  });
  assert.equal(
    calls[0].url,
    'https://api.unitecare.test/api/v1/needs-officer/submissions/sub-601/understand'
  );
  assert.equal(calls[0].method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].body || '{}'), {
    document_kind: 'ngo_document',
    attachment_id: 'att-1',
    language_hint: 'en',
  });
  assert.equal(res.ai_understanding_state, 'needs_clarification');
  assert.equal(res.ai_understanding_stale, false);
  assert.equal(res.ai_understanding_provenance?.task_id, 'field_report_understanding');
  assert.equal(res.ai_understanding_provenance?.human_review_required, true);
});

test('Phase 7 Inventory Assistance catalog & recommendation endpoints handle success, stale, disabled, auth error, and malformed payloads', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  let mode: 'success' | 'disabled' | 'stale' | 'forbidden' | 'malformed' = 'success';

  const mockFetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({
      url,
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });

    if (url.includes('/reference/inventory-catalog')) {
      return new Response(
        JSON.stringify({
          catalog_version: '2026.12.v1',
          catalog_fingerprint: 'fp-cat-123',
          items: [
            {
              code: 'food_dry_ration_pack',
              label: 'Dry Ration Staple Pack (Rice, Dal, Cooking Oil)',
              category: 'food_and_nutrition',
              default_unit: 'kits',
              allowed_units: ['kits', 'packs'],
              description: 'Emergency dry ration pack',
              requires_cold_chain: false,
              requires_clinical_oversight: false,
              incompatible_with: ['food_cooked_meal_box'],
              compatibility_notes: 'Household cooking required',
            },
          ],
          kits: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (mode === 'forbidden') {
      return new Response(JSON.stringify({ detail: 'Cross-branch access denied.' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (mode === 'malformed') {
      return new Response('<html>bad gateway</html>', {
        status: 502,
        headers: { 'Content-Type': 'text/html' },
      });
    }
    if (mode === 'disabled') {
      return new Response(
        JSON.stringify({
          assistance_state: 'ai_unavailable',
          state_label: 'Inventory AI Unavailable — Manual Catalog Selection Available',
          ai_availability_state: 'disabled',
          external_ai_used: false,
          catalog_verified: true,
          stock_verified: false,
          stock_verification_note: 'Availability has not been checked.',
          human_review_required: true,
          catalog_version: '2026.12.v1',
          catalog_fingerprint: 'fp-cat-123',
          source_context_fingerprint: 'fp-ctx-1',
          recommendations: [],
          incompatible_items: [],
          commitment_snapshot: [],
          missing_context: [],
          warnings: ['AI inventory assistance is disabled.'],
          rationale: 'Disabled',
          stale: false,
          stale_reason: null,
          provenance: { mode: 'ai_disabled' },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    return new Response(
      JSON.stringify({
        assistance_state: mode === 'stale' ? 'stale_context' : 'recommended_for_human_review',
        state_label: 'Catalog Suggestions Ready — Officer Review Required (Stock Not Checked)',
        ai_availability_state: 'ai_generated',
        external_ai_used: true,
        catalog_verified: true,
        stock_verified: false,
        stock_verification_note:
          'Availability has not been checked. No live warehouse stock ledger exists.',
        human_review_required: true,
        catalog_version: '2026.12.v1',
        catalog_fingerprint: 'fp-cat-123',
        source_context_fingerprint: 'fp-ctx-1',
        recommendations: [
          {
            catalog_code: 'food_dry_ration_pack',
            kind: 'item',
            label: 'Dry Ration Staple Pack (Rice, Dal, Cooking Oil)',
            recommended_quantity: 25,
            unit: 'kits',
            reason: 'Matched dry ration category.',
            confidence_level: 'medium',
            kit_components: [],
            requires_cold_chain: false,
            requires_clinical_oversight: false,
            requires_human_confirmation: true,
            catalog_verified: true,
            stock_verified: false,
          },
        ],
        incompatible_items: [],
        commitment_snapshot: [],
        missing_context: [],
        warnings: [],
        rationale: 'Catalog-grounded recommendation.',
        stale: mode === 'stale',
        stale_reason: mode === 'stale' ? 'verified_catalog_updated' : null,
        provenance: { task_id: 'inventory_assistance' },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const cat = await client.needsOfficer.getInventoryCatalog({ category: 'food_and_nutrition' });
  assert.equal(cat.catalog_version, '2026.12.v1');
  assert.equal(cat.items[0].code, 'food_dry_ration_pack');
  assert.ok(calls[0].url.includes('/api/v1/needs-officer/reference/inventory-catalog'));

  const ok = await client.needsOfficer.recommendInventory({
    need_id: 'need-1',
    category: 'food_and_nutrition',
    urgency: 'high',
    operational_summary: '25 households need dry ration kits.',
  });
  assert.equal(ok.catalog_verified, true);
  assert.equal(ok.stock_verified, false);
  assert.equal(ok.recommendations[0].catalog_code, 'food_dry_ration_pack');

  mode = 'disabled';
  const disabled = await client.needsOfficer.recommendInventory({ need_id: 'need-1' });
  assert.equal(disabled.assistance_state, 'ai_unavailable');
  assert.equal(disabled.ai_availability_state, 'disabled');

  mode = 'stale';
  const stale = await client.needsOfficer.recommendInventory({ need_id: 'need-1' });
  assert.equal(stale.stale, true);
  assert.equal(stale.stale_reason, 'verified_catalog_updated');

  mode = 'forbidden';
  await assert.rejects(() => client.needsOfficer.recommendInventory({ need_id: 'need-other' }));

  mode = 'malformed';
  await assert.rejects(() => client.needsOfficer.recommendInventory({ need_id: 'need-1' }));
});

test('needsOfficer translation client handles languages, success, disabled, stale, auth errors & malformed output', async () => {
  const calls: Array<{ url: string; method?: string }> = [];
  let mode: 'ok' | 'disabled' | 'unavailable' | 'stale' | 'forbidden' | 'malformed' = 'ok';

  const mockFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    calls.push({ url, method: init?.method });

    if (url.endsWith('/needs-officer/reference/translation-languages')) {
      return new Response(
        JSON.stringify({
          schema_version: 'phase8.v1',
          translation_task_id: 'multilingual_translation',
          translation_feature_enabled: false,
          supported_languages: [
            { code: 'en', label: 'English', native_label: 'English' },
            { code: 'hi', label: 'Hindi', native_label: 'हिन्दी' },
            { code: 'bn', label: 'Bengali', native_label: 'বাংলা' },
          ],
          max_source_chars: 4000,
          audio_task_id: 'audio_speech_processing',
          audio_speech_enabled: false,
          audio_speech_status: 'deferred_no_approved_free_tier_provider',
          audio_speech_blocker: 'No approved free-tier audio provider configured.',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (mode === 'forbidden') {
      return new Response(JSON.stringify({ detail: 'Forbidden branch access' }), {
        status: 403,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (mode === 'malformed') {
      return new Response('{bad json', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }

    return new Response(
      JSON.stringify({
        translation_state:
          mode === 'disabled' || mode === 'unavailable'
            ? 'ai_unavailable'
            : mode === 'stale'
            ? 'stale_translation'
            : 'translated_for_human_review',
        state_label: 'AI-Assisted Translation Ready — Human Review Required',
        ai_availability_state:
          mode === 'disabled'
            ? 'disabled'
            : mode === 'unavailable'
            ? 'quota_exhausted'
            : 'available',
        external_ai_used: false,
        human_review_required: true,
        auto_applied: false,
        original_text: 'Need 45 ration kits in Gosaba.',
        minimized_source_text: 'Need 45 ration kits in Gosaba.',
        translated_text:
          mode === 'disabled' || mode === 'unavailable'
            ? null
            : 'गोसाबा में 45 राशन किट की आवश्यकता है।',
        requested_source_language: 'en',
        detected_source_language: 'en',
        target_language: 'hi',
        confidence_level: 'high',
        preserved_tokens: ['45'],
        redacted_fields: [],
        warnings: [],
        missing_context: [],
        source_context_fingerprint: 'fp-1',
        stale: mode === 'stale',
        stale_reason: mode === 'stale' ? 'need_draft_updated' : null,
        provenance: { task_id: 'multilingual_translation' },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const langs = await client.needsOfficer.getTranslationLanguages();
  assert.deepEqual(
    langs.supported_languages.map((l) => l.code),
    ['en', 'hi', 'bn']
  );
  assert.equal(langs.audio_speech_enabled, false);
  assert.equal(langs.audio_speech_status, 'deferred_no_approved_free_tier_provider');
  assert.ok(calls[0].url.includes('/api/v1/needs-officer/reference/translation-languages'));

  const ok = await client.needsOfficer.translateOperationalText({
    need_id: 'need-1',
    source_text: 'Need 45 ration kits in Gosaba.',
    target_language: 'hi',
  });
  assert.equal(ok.translation_state, 'translated_for_human_review');
  assert.equal(ok.human_review_required, true);
  assert.equal(ok.auto_applied, false);
  assert.equal(ok.original_text, 'Need 45 ration kits in Gosaba.');

  mode = 'disabled';
  const disabled = await client.needsOfficer.translateOperationalText({
    source_text: 'Need 45 ration kits.',
    target_language: 'hi',
  });
  assert.equal(disabled.translation_state, 'ai_unavailable');
  assert.equal(disabled.ai_availability_state, 'disabled');
  assert.equal(disabled.translated_text, null);

  mode = 'unavailable';
  const unavail = await client.needsOfficer.translateOperationalText({
    source_text: 'Need 45 ration kits.',
    target_language: 'hi',
  });
  assert.equal(unavail.ai_availability_state, 'quota_exhausted');

  mode = 'stale';
  const stale = await client.needsOfficer.translateOperationalText({
    need_id: 'need-1',
    target_language: 'hi',
  });
  assert.equal(stale.stale, true);
  assert.equal(stale.stale_reason, 'need_draft_updated');

  mode = 'forbidden';
  await assert.rejects(() =>
    client.needsOfficer.translateOperationalText({ need_id: 'need-other', target_language: 'hi' })
  );

  mode = 'malformed';
  await assert.rejects(() =>
    client.needsOfficer.translateOperationalText({ need_id: 'need-1', target_language: 'hi' })
  );
});

test('BUG-MT05-04: NeedDraft create, update, assist, and approval preserve optional pin_code', async () => {
  const bodies: Array<Record<string, unknown>> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (init?.body && typeof init.body === 'string') {
      bodies.push(JSON.parse(init.body));
    }
    if (url.endsWith('/api/v1/needs-officer/drafts/assist')) {
      return new Response(
        JSON.stringify({
          suggested_title: 'Gosaba Ration Kits',
          problem_summary: '35 families need dry food rations.',
          category: 'food_and_nutrition',
          urgency: 'high',
          locality: 'Gosaba',
          city: 'South 24 Parganas',
          district: 'South 24 Parganas',
          state_province: 'West Bengal',
          pin_code: '743370',
          country_code: 'IN',
          recommended_resources: [],
          evidence_summary: 'Synthesized from 1 report.',
          source_report_references: [],
          uncertain_fields: [],
          verification_warnings: [],
          ai_provenance: { external_ai_used: false },
          external_ai_used: false,
          ai_availability_state: 'ai_disabled',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        id: 'draft-pin-1',
        title: 'Gosaba Ration Kits',
        description: '35 families need dry food rations.',
        category: 'food_and_nutrition',
        urgency: 'high',
        workflow_status: 'draft',
        locality: 'Gosaba',
        city: 'South 24 Parganas',
        district: 'South 24 Parganas',
        state_province: 'West Bengal',
        pin_code: '743370',
        country_code: 'IN',
        required_skills: [],
        manpower_required: false,
        required_resources: [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard',
        fields_requiring_confirmation: [],
        source_submissions_count: 1,
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_by_name: 'Officer',
        missing_required_fields: [],
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:00:00Z',
        completed_approvals_count: 0,
        can_caller_approve_now: true,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const assisted = await client.needsOfficer.assistDraftWithAi({
    source_submission_ids: ['sub-1'],
  });
  assert.equal(assisted.pin_code, '743370');

  const created = await client.needsOfficer.createDraft({
    title: 'Gosaba Ration Kits',
    description: '35 families need dry food rations.',
    city: 'South 24 Parganas',
    state_province: 'West Bengal',
    pin_code: '743370',
    country_code: 'IN',
  });
  assert.equal(created.pin_code, '743370');
  assert.equal(bodies[1].pin_code, '743370');

  const updated = await client.needsOfficer.updateDraft('draft-pin-1', {
    pin_code: '743371',
  });
  assert.equal(updated.pin_code, '743370');
  assert.equal(bodies[2].pin_code, '743371');

  const approval = await client.needsOfficer.getApproval('draft-pin-1');
  assert.equal(approval.pin_code, '743370');
});

test('Needs Officer workflow simplification endpoints: deleteGroup, updateApprovalSensitivity, direct return, and queue_scope', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({
      url,
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    if (url.includes('/needs-officer/groups/grp-1') && init?.method === 'DELETE') {
      return new Response(
        JSON.stringify({
          deleted_group_id: 'grp-1',
          title: 'Invalid Group',
          detached_submission_ids: ['sub-1'],
          detached_need_ids: [],
          message: 'Assessment Group deleted.',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.includes('/needs-officer/submissions')) {
      return new Response(
        JSON.stringify({ items: [], total: 0, skip: 0, limit: 25 }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        id: 'need-1',
        title: 'Clean Water Need',
        description: 'Operational water need.',
        category: 'food_and_nutrition',
        urgency: 'critical',
        workflow_status: 'pending_approval',
        city: 'Kolkata',
        state_province: 'West Bengal',
        country_code: 'IN',
        required_skills: [],
        manpower_required: false,
        required_resources: [],
        is_sensitive_or_high_impact: false,
        required_approvals_count: 1,
        policy_label: 'Standard verification — one officer approval required.',
        fields_requiring_confirmation: [],
        source_submissions_count: 1,
        source_submissions: [],
        approval_history: [],
        audit_history: [],
        created_by_name: 'Officer One',
        missing_required_fields: [],
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:00:00Z',
        completed_approvals_count: 0,
        can_caller_approve_now: true,
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'token-officer',
  });

  const del = await client.needsOfficer.deleteGroup('grp-1', 'Unrelated reports');
  assert.equal(del.deleted_group_id, 'grp-1');
  assert.equal(calls[0].method, 'DELETE');
  assert.ok(calls[0].url.includes('reason=Unrelated+reports'));

  await client.needsOfficer.listSubmissions({ queue_scope: 'active' });
  assert.ok(calls[1].url.includes('queue_scope=active'));

  const sens = await client.needsOfficer.updateApprovalSensitivity('need-1', {
    is_sensitive_or_high_impact: false,
  });
  assert.equal(sens.required_approvals_count, 1);
  assert.equal(calls[2].method, 'PATCH');
  assert.ok(calls[2].url.endsWith('/needs-officer/approvals/need-1/sensitivity'));
});

test('ApiClient needs.updateCollaboration serializes contribution modification and cancellation reason', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    calls.push({
      url: String(input),
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    return new Response(
      JSON.stringify({
        id: 'collab-1',
        need_id: 'need-1',
        organization_id: 'org-2',
        status: 'cancelled',
        proposed_contribution: 'Updated 40 blankets',
        contributed_resources: [{ name: 'Blankets', quantity: 40, unit: 'units' }],
        cancellation_reason: 'Vehicle damaged in floodwaters',
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T01:00:00Z',
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'tok-ngo-2',
  });

  const updated = await client.needs.updateCollaboration('need-1', 'collab-1', {
    status: 'cancelled',
    proposed_contribution: 'Updated 40 blankets',
    contributed_resources: [{ name: 'Blankets', quantity: 40, unit: 'units' }],
    reason: 'Vehicle damaged in floodwaters',
  });
  assert.equal(updated.status, 'cancelled');
  assert.equal(updated.cancellation_reason, 'Vehicle damaged in floodwaters');
  assert.equal(calls[0].method, 'PATCH');
  assert.ok(calls[0].url.endsWith('/needs/need-1/collaborations/collab-1'));
  assert.deepEqual(JSON.parse(calls[0].body || '{}'), {
    status: 'cancelled',
    proposed_contribution: 'Updated 40 blankets',
    contributed_resources: [{ name: 'Blankets', quantity: 40, unit: 'units' }],
    reason: 'Vehicle damaged in floodwaters',
  });
});

test('ApiClient members assignment coordination methods call expected NGO endpoints', async () => {
  const calls: Array<{ url: string; method: string; body?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    calls.push({
      url,
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
    });
    if (url.includes('/assignments?')) {
      return new Response(
        JSON.stringify({
          items: [],
          total: 0,
          counts_by_status: { pending_acceptance: 0 },
          can_manage_assignments: true,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/assignments/asgn-1')) {
      return new Response(
        JSON.stringify({
          assignment: {
            id: 'asgn-1',
            organization_id: 'org-1',
            assigned_user_id: 'vol-1',
            title: 'Water Kit Dispatch',
            description: 'Distribute water kits.',
            required_skills: [],
            urgency: 'high',
            status: 'pending_acceptance',
            progress_percent: 0,
            completion_evidence: [],
            created_at: '2026-12-10T00:00:00Z',
            updated_at: '2026-12-10T00:00:00Z',
          },
          audit_history: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        id: 'asgn-2',
        organization_id: 'org-1',
        assigned_user_id: 'vol-2',
        title: 'Water Kit Dispatch',
        description: 'Distribute water kits.',
        required_skills: [],
        urgency: 'high',
        status: url.endsWith('/cancel') ? 'cancelled' : 'pending_acceptance',
        progress_percent: 0,
        completion_evidence: [],
        reassigned_from_assignment_id: url.endsWith('/reassign') ? 'asgn-1' : null,
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T00:00:00Z',
      }),
      { status: url.endsWith('/reassign') ? 201 : 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'tok-coord',
  });

  const listRes = await client.members.listOrganizationAssignments('org-1', {
    need_id: 'need-1',
    status: 'accepted',
  });
  assert.equal(listRes.can_manage_assignments, true);
  assert.ok(calls[0].url.includes('/organizations/org-1/assignments?'));
  assert.ok(calls[0].url.includes('need_id=need-1'));
  assert.ok(calls[0].url.includes('status=accepted'));

  const detail = await client.members.getOrganizationAssignment('org-1', 'asgn-1');
  assert.equal(detail.assignment.id, 'asgn-1');

  const cancelled = await client.members.cancelOrganizationAssignment('org-1', 'asgn-1', {
    reason: 'Road blocked by flood',
  });
  assert.equal(cancelled.status, 'cancelled');
  assert.equal(calls[2].method, 'POST');

  const reassigned = await client.members.reassignOrganizationAssignment('org-1', 'asgn-1', {
    new_assigned_user_id: 'vol-2',
    reason: 'Closer branch volunteer available',
  });
  assert.equal(reassigned.reassigned_from_assignment_id, 'asgn-1');
  assert.equal(calls[3].method, 'POST');
});

test('ApiClient deliveries namespace serializes Stage F/G delivery, evidence, verification, and impact calls', async () => {
  const calls: Array<{ url: string; method: string; body?: string; idempotency?: string }> = [];
  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const headers = new Headers(init?.headers);
    calls.push({
      url,
      method: init?.method || 'GET',
      body: typeof init?.body === 'string' ? init.body : undefined,
      idempotency: headers.get('Idempotency-Key') || undefined,
    });
    if (url.includes('/deliveries/impact/summary')) {
      return new Response(
        JSON.stringify({
          total_verified_deliveries_count: 1,
          partial_verified_deliveries_count: 0,
          total_verified_quantity: 50,
          excluded_counts: { dispatched: 1, failed: 0 },
          need_affected_counts_note: 'Verified quantities exclude estimates.',
          by_need: [],
          by_organization: [],
          by_branch: [],
          by_contribution: [],
          by_category: [],
          by_period: [],
          records: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    if (url.endsWith('/deliveries/impact/ai-summary')) {
      return new Response(
        JSON.stringify({
          ai_generated: false,
          fallback_used: true,
          ai_enabled: false,
          provider_id: 'local',
          state: 'ai_disabled_deterministic_fallback',
          human_review_required: true,
          publishable_without_review: false,
          summary: 'Deterministic summary',
          key_points: [],
          source_impact_record_ids: [],
          verified_deliveries_count: 1,
          excluded_unverified_count: 1,
          privacy_redactions_applied: [],
          warnings: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }
    return new Response(
      JSON.stringify({
        id: 'dlv-1',
        delivery_code: 'DLV-20261210-ABC123',
        need_id: 'need-1',
        collaboration_id: 'collab-1',
        organization_id: 'org-1',
        category: 'disaster_relief',
        resource_name: 'Water Kits',
        unit: 'kits',
        expected_quantity: 50,
        dispatched_quantity: 50,
        reported_delivered_quantity: 50,
        verified_delivered_quantity: url.endsWith('/verify') ? 50 : 0,
        status: url.endsWith('/verify') ? 'verified' : 'delivered_awaiting_verification',
        additional_evidence_requested: false,
        created_by_user_id: 'u-1',
        version: 2,
        created_at: '2026-12-10T00:00:00Z',
        updated_at: '2026-12-10T01:00:00Z',
        evidence_count: 0,
        evidence_items: [],
        can_dispatch: false,
        can_report: false,
        can_verify: true,
        can_reverse: false,
        can_cancel: false,
        can_upload_evidence: true,
        verifications: [],
        audit_logs: [],
        impact_records: [],
      }),
      { status: url.includes('/organizations/') ? 201 : 200, headers: { 'Content-Type': 'application/json' } }
    );
  };

  const client = new ApiClient({
    baseUrl: 'https://api.unitecare.test',
    fetchFn: mockFetch,
    getAuthToken: () => 'tok-1',
  });

  const created = await client.deliveries.createOrganizationDelivery(
    'org-1',
    {
      need_id: 'need-1',
      collaboration_id: 'collab-1',
      resource_name: 'Water Kits',
      unit: 'kits',
      expected_quantity: 50,
    },
    'idem-dlv-1'
  );
  assert.equal(created.delivery_code, 'DLV-20261210-ABC123');
  assert.equal(calls[0].idempotency, 'idem-dlv-1');

  const verified = await client.deliveries.verify('dlv-1', {
    decision: 'approve_full',
    verified_quantity: 50,
    notes: 'Confirmed with signed handover receipt.',
  });
  assert.equal(verified.status, 'verified');

  const impact = await client.deliveries.getImpactSummary({ need_id: 'need-1' });
  assert.equal(impact.total_verified_quantity, 50);

  const aiSummary = await client.deliveries.summarizeImpact({ need_id: 'need-1' });
  assert.equal(aiSummary.ai_enabled, false);
  assert.equal(aiSummary.publishable_without_review, false);

  const intakeRes = await client.needsOfficer.extractNeedIntakeWithAi({
    requirement_text:
      'Our community centre in Kolkata needs 200 food packets for families affected by flooding.',
  });
  assert.ok(calls.some((c) => c.url.endsWith('/needs-officer/intake/ai-extract') && c.method === 'POST'));
  assert.ok(intakeRes);
});
