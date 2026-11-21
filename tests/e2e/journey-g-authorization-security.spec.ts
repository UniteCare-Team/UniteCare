import { test, expect } from '@playwright/test';
import {
  ADMIN_EMAIL,
  NGO_PORTAL_URL,
  PLATFORM_ADMIN_URL,
  BACKEND_URL,
  clearTestRateLimits,
  provisionApprovedNgo,
  extractCookieMap,
  queryDb,
  resetTestAdminMfaState,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('WP6 Journey G: Cross-Boundary Authorization, Multi-Tenant Isolation & Security Controls', () => {
  let orgA: ApprovedNgoFixture;
  let orgB: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
    orgA = await provisionApprovedNgo(request, 'sec_orga');
    orgB = await provisionApprovedNgo(request, 'sec_orgb');
  });

  test('should enforce multi-tenant isolation, cross-portal access rejection, unauthenticated redirects, CSRF enforcement, and secure cookie flags', async ({
    page,
    request,
    browser,
  }) => {
    test.setTimeout(90000);

    // 1. Authenticate as NGO Owner of Org A
    const loginResA = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: orgA.applicantEmail, password: orgA.applicantPassword },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(loginResA.ok()).toBeTruthy();

    // 2. Verify Session Cookie Security Attributes
    const setCookieHeaders = loginResA.headersArray().filter((h) => h.name.toLowerCase() === 'set-cookie');
    const sessionCookieHeader = setCookieHeaders.find((h) => h.value.includes('uc_session='));
    expect(sessionCookieHeader).toBeDefined();
    const cookieVal = sessionCookieHeader!.value;
    expect(cookieVal.toLowerCase()).toContain('httponly');
    expect(cookieVal.toLowerCase()).toContain('samesite=lax');
    expect(cookieVal).toContain('Path=/');

    const cookiesA = extractCookieMap(loginResA.headersArray());
    const authHeadersA: Record<string, string> = {
      'Content-Type': 'application/json',
      Cookie: cookiesA.cookieHeader,
      Origin: 'http://localhost:3000',
    };
    if (cookiesA.csrfToken) {
      authHeadersA['X-CSRF-Token'] = cookiesA.csrfToken;
    }

    // 3. Multi-Tenant Cross-Access Rejection: Org A Owner cannot access Org B resources
    // a. Attempt to read Org B profile
    const readOrgB = await request.get(`${BACKEND_URL}/api/v1/organizations/${orgB.orgId}`, {
      headers: authHeadersA,
    });
    expect(readOrgB.status()).toBe(403);

    // b. Attempt to list Org B branches
    const listBranchesB = await request.get(`${BACKEND_URL}/api/v1/organizations/${orgB.orgId}/branches`, {
      headers: authHeadersA,
    });
    expect(listBranchesB.status()).toBe(403);

    // c. Attempt to create a branch under Org B
    const createBranchB = await request.post(`${BACKEND_URL}/api/v1/organizations/${orgB.orgId}/branches`, {
      data: {
        name: 'Malicious Injected Branch',
        branch_code: 'EVIL-01',
        is_headquarters: false,
        operational_status: 'active',
      },
      headers: authHeadersA,
    });
    expect(createBranchB.status()).toBe(403);

    // d. Attempt to issue an invitation under Org B
    const inviteB = await request.post(`${BACKEND_URL}/api/v1/organizations/${orgB.orgId}/invitations`, {
      data: {
        recipient_email: 'attacker@evil.com',
        role_code: 'ngo_owner',
        scope_type: 'organization',
      },
      headers: authHeadersA,
    });
    expect(inviteB.status()).toBe(403);

    // 4. CSRF Protection: Mutating requests with valid session cookie but MISSING CSRF token must fail
    const noCsrfHeaders = {
      'Content-Type': 'application/json',
      Cookie: cookiesA.cookieHeader,
      Origin: 'http://localhost:3000',
      // X-CSRF-Token intentionally omitted
    };
    const csrfTamperRes = await request.post(`${BACKEND_URL}/api/v1/organizations/${orgA.orgId}/branches`, {
      data: {
        name: 'CSRF Tamper Branch',
        branch_code: 'CSRF-01',
        is_headquarters: false,
        operational_status: 'active',
      },
      headers: noCsrfHeaders,
    });
    expect(csrfTamperRes.status()).toBe(403);

    // 5. Cross-Portal Role Boundary Isolation:
    // Log into NGO Portal in browser as Org A Owner, then attempt to access Platform Admin
    const ownerContext = await browser.newContext();
    const ownerPage = await ownerContext.newPage();

    await ownerPage.goto(`${NGO_PORTAL_URL}/login`);
    await ownerPage.locator('input[type="email"]').fill(orgA.applicantEmail);
    await ownerPage.locator('input[type="password"]').fill(orgA.applicantPassword);
    await ownerPage.locator('button[type="submit"]').click();
    await ownerPage.waitForURL(`${NGO_PORTAL_URL}/overview`, { timeout: 15000 });

    // Now try to directly access Platform Admin Protected URL
    await ownerPage.goto(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`);
    // Should be denied with Platform Administrator privileges error
    await expect(
      ownerPage.locator('text=/Access Denied|Platform Administrator privileges/i').first()
    ).toBeVisible({ timeout: 15000 });

    await ownerContext.close();

    // 6. Unauthenticated Direct Access Redirection
    const anonContext = await browser.newContext();
    const anonPage = await anonContext.newPage();

    // Directly access protected NGO Portal page without session
    await anonPage.goto(`${NGO_PORTAL_URL}/branches`);
    // Should display sign-in link in header or prompt login
    await expect(anonPage.locator('text=/Sign In|Login/i').first()).toBeVisible({ timeout: 15000 });

    // Directly access protected Platform Admin page without session
    await anonPage.goto(`${PLATFORM_ADMIN_URL}/applications`);
    // Platform admin shows unauthenticated state with Admin Login link
    await expect(anonPage.locator('text=/Admin Login|Authenticate with Credentials/i').first()).toBeVisible({
      timeout: 15000,
    });

    await anonContext.close();
  });
});
