import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  PLATFORM_ADMIN_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  clearTestRateLimits,
  getAdminTotpSecret,
  generateTotp,
  provisionApprovedNgo,
  queryDb,
  resetTestAdminMfaState,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('WP6 Journey H: Multi-Viewport Responsive UX & System Reliability', () => {
  let fixture: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
    fixture = await provisionApprovedNgo(request, 'journeyh');
  });

  test('should render cleanly with zero unhandled errors across core portal views', async ({
    page,
    browser,
  }) => {
    test.setTimeout(90000);

    const uncaughtErrors: string[] = [];
    const server500Errors: string[] = [];

    page.on('pageerror', (err) => {
      uncaughtErrors.push(err.message);
    });

    page.on('response', (resp) => {
      if (resp.status() >= 500) {
        server500Errors.push(`${resp.request().method()} ${resp.url()} -> ${resp.status()}`);
      }
    });

    // 1. Authenticate to NGO Portal
    queryDb('TRUNCATE auth_rate_limit_buckets;');
    await page.goto(`${NGO_PORTAL_URL}/login`);
    await page.locator('input[type="email"]').fill(fixture.applicantEmail);
    await page.locator('input[type="password"]').fill(fixture.applicantPassword);
    await page.locator('button[type="submit"]').click({ force: true });
    await page.waitForURL(`${NGO_PORTAL_URL}/overview`, { timeout: 15000 });

    // 2. Visit core NGO Portal routes
    const ngoRoutes = ['/', '/register', '/overview', '/branches', '/profile', '/administrators', '/invitations'];
    for (const route of ngoRoutes) {
      await page.goto(`${NGO_PORTAL_URL}${route}`);
      await page.waitForLoadState('domcontentloaded');
      await expect(page.locator('main')).toBeVisible({ timeout: 15000 });
      if (route === '/register') {
        await expect(page.locator('header')).toHaveCount(1);
        await expect(page.locator('header').getByText('NGO Onboarding', { exact: true })).toBeVisible();
      }
    }

    // 3. Authenticate to Platform Admin in a fresh context
    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();

    adminPage.on('pageerror', (err) => {
      uncaughtErrors.push(err.message);
    });

    adminPage.on('response', (resp) => {
      if (resp.status() >= 500) {
        server500Errors.push(`${resp.request().method()} ${resp.url()} -> ${resp.status()}`);
      }
    });

    resetTestAdminMfaState(ADMIN_EMAIL);
    await adminPage.goto(`${PLATFORM_ADMIN_URL}/login`);
    await adminPage.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await adminPage.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await adminPage.getByRole('button', { name: /Authenticate with Credentials/i }).click({ force: true });

    await adminPage.waitForURL('**/mfa?token=**', { timeout: 15000 });
    const totpCode = generateTotp(getAdminTotpSecret());
    await adminPage.locator('input[maxlength="6"]').fill(totpCode);
    await adminPage.getByRole('button', { name: /Verify & Continue/i }).click({ force: true });
    await adminPage.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 15000 });

    // 4. Visit core Platform Admin routes
    const adminRoutes = [
      '/applications',
      '/admin/lifecycle/overview',
      '/admin/lifecycle/organizations',
      '/admin/lifecycle/branches',
      '/admin/lifecycle/scheduler',
      '/admin/lifecycle/audit',
    ];
    for (const route of adminRoutes) {
      await adminPage.goto(`${PLATFORM_ADMIN_URL}${route}`);
      await adminPage.waitForLoadState('domcontentloaded');
      await expect(adminPage.locator('main').first()).toBeVisible({ timeout: 15000 });
    }

    // 5. Assert Zero Unhandled 500 Server Errors & Zero Runtime Exceptions
    expect(server500Errors).toEqual([]);
    expect(uncaughtErrors).toEqual([]);

    await adminContext.close();
  });
});
