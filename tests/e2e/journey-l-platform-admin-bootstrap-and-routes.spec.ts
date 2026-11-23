import { test, expect } from '@playwright/test';
import {
  PLATFORM_ADMIN_URL,
  BACKEND_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  clearTestRateLimits,
  getAdminTotpSecret,
  generateTotp,
  resetTestAdminMfaState,
} from './helpers';

test.describe('Platform Admin — First-Admin Bootstrap, Route Protection & Authentication Journey', () => {
  const protectedRoutes = [
    '/applications',
    '/applications/test-uuid-0000-0000-0000-000000000000',
    '/admin/lifecycle/overview',
    '/admin/lifecycle/organizations',
    '/admin/lifecycle/organizations/test-uuid-0000-0000-0000-000000000000',
    '/admin/lifecycle/branches',
    '/admin/lifecycle/branches/test-uuid-0000-0000-0000-000000000000',
    '/admin/lifecycle/scheduler',
    '/admin/lifecycle/audit',
    '/admin/system/health',
    '/admin/modules/volunteers',
    '/admin/modules/field-reporters',
    '/admin/modules/needs',
    '/admin/modules/assistance',
    '/admin/modules/inventory',
    '/admin/modules/donations',
    '/admin/modules/complaints',
    '/admin/modules/government',
    '/admin/modules/reports',
    '/admin/modules/administrators',
  ];

  test('Part 1: Direct unauthenticated access to every protected route redirects to login or setup without rendering internal navigation', async ({
    page,
  }) => {
    test.setTimeout(90000);

    // Ensure browser context has no cookies or credentials
    await page.context().clearCookies();

    for (const route of protectedRoutes) {
      await page.goto(`${PLATFORM_ADMIN_URL}${route}`);

      // Wait for either login or setup redirect
      await page.waitForURL(/\/(login|setup)/, { timeout: 15000 });
      const currentUrl = page.url();

      // Must be at /login or /setup
      expect(currentUrl).toMatch(/\/(login|setup)/);

      // Verify that NO internal navigation chrome is rendered
      await expect(page.locator('nav[aria-label="Sidebar"]')).toHaveCount(0);
      await expect(page.locator('text=CORE OVERSIGHT')).toHaveCount(0);
      await expect(page.locator('text=ORGANIZATION GOVERNANCE')).toHaveCount(0);
      await expect(page.locator('text=SECURITY & DIAGNOSTICS')).toHaveCount(0);
      await expect(page.locator('text=PLATFORM DOMAINS')).toHaveCount(0);

      // If redirected to login, verify returnUrl is preserved safely
      if (currentUrl.includes('/login')) {
        expect(currentUrl).toContain(`returnUrl=${encodeURIComponent(route)}`);
      }
    }
  });

  test('Part 2: Bootstrap status API safety & initial setup boundary verification', async ({
    request,
    page,
  }) => {
    clearTestRateLimits();

    // 1. Check bootstrap status endpoint
    const statusRes = await request.get(`${BACKEND_URL}/api/v1/auth/bootstrap/status`);
    expect(statusRes.ok()).toBeTruthy();
    const statusJson = await statusRes.json();

    // Verify response structure reveals no secrets, passwords, or emails
    expect(statusJson).toHaveProperty('bootstrap_available');
    expect(typeof statusJson.bootstrap_available).toBe('boolean');
    expect(statusJson).not.toHaveProperty('bootstrap_secret');
    expect(statusJson).not.toHaveProperty('secret');
    expect(statusJson).not.toHaveProperty('token');

    if (ADMIN_PASSWORD && ADMIN_PASSWORD.length > 0) {
      expect(statusJson.bootstrap_available).toBe(false);
      expect(statusJson.reason).toBe('administrator_already_exists');
    }

    if (statusJson.bootstrap_available === false) {
      // If an administrator already exists, verify POST /bootstrap is rejected with 409
      const attemptRes = await request.post(`${BACKEND_URL}/api/v1/auth/bootstrap`, {
        data: {
          bootstrap_secret: 'some_attempted_secret_value',
          full_name: 'Adversary Admin',
          email: 'adversary@unitecare.gov.in',
          password: 'Password123!Secure',
        },
      });
      expect(attemptRes.status()).toBe(409);
      const attemptJson = await attemptRes.json();
      expect(attemptJson.detail).toContain('Initial bootstrap is no longer available');

      // Verify navigating to /setup in browser displays already-configured state
      await page.goto(`${PLATFORM_ADMIN_URL}/setup`);
      await expect(
        page.locator('text=/Platform Administrator Initialized|Bootstrap Already Completed|Setup Locked/i').first()
      ).toBeVisible({ timeout: 15000 });
      await expect(page.getByRole('link', { name: /Proceed to Administrator Login/i })).toBeVisible();
    }
  });

  test('Part 3: Authenticated Platform Administrator login, MFA challenge, and protected dashboard access', async ({
    page,
  }) => {
    test.setTimeout(90000);

    // If test admin credentials are configured, execute full login and MFA
    if (ADMIN_PASSWORD && ADMIN_PASSWORD.length > 0) {
      clearTestRateLimits();
      resetTestAdminMfaState(ADMIN_EMAIL);
      await page.goto(`${PLATFORM_ADMIN_URL}/login`);

      await page.locator('input[type="email"]').fill(ADMIN_EMAIL);
      await page.locator('input[type="password"]').fill(ADMIN_PASSWORD);
      await page.getByRole('button', { name: /Authenticate with Credentials/i }).click();

      // MFA challenge handoff
      await page.waitForURL('**/mfa?token=**', { timeout: 15000 });
      const totpSecret = getAdminTotpSecret();
      const totpCode = generateTotp(totpSecret);
      await page.locator('input[maxlength="6"]').fill(totpCode);
      await page.getByRole('button', { name: /Verify & Continue/i }).click();

      // Land on authenticated workspace
      await page.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 15000 });

      // Verify authenticated layout elements are now visible
      await expect(page.locator('text=CORE OVERSIGHT').first()).toBeVisible({ timeout: 15000 });
      await expect(page.locator('text=SECURITY & DIAGNOSTICS').first()).toBeVisible();

      // Verify access to System & Storage Health page
      await page.goto(`${PLATFORM_ADMIN_URL}/admin/system/health`);
      await expect(page.locator('text=System & Document Storage Health')).toBeVisible({ timeout: 15000 });
      await expect(page.locator('text=Private Document Storage')).toBeVisible();

      // Verify access to roadmap module page
      await page.goto(`${PLATFORM_ADMIN_URL}/admin/modules/volunteers`);
      await expect(
        page.getByRole('main').getByRole('heading', { name: 'Volunteer Management', level: 1 })
      ).toBeVisible({ timeout: 15000 });
      await expect(page.getByRole('main').getByText('In Roadmap', { exact: true })).toBeVisible();
    }
  });
});
