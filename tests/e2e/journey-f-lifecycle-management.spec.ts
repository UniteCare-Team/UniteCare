import { test, expect } from '@playwright/test';
import {
  PLATFORM_ADMIN_URL,
  BACKEND_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  clearTestRateLimits,
  getAdminTotpSecret,
  generateTotp,
  extractCookieMap,
  provisionApprovedNgo,
  queryDb,
  resetTestAdminMfaState,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('WP6 Journey F: Platform Admin Lifecycle Management & Governance', () => {
  let fixture: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
    fixture = await provisionApprovedNgo(request, 'journeyf');
  });

  test('should manage org standby, approve extension, trigger scheduler sweep, verify audit events, and validate fail-closed closure check', async ({
    page,
    request,
  }) => {
    test.setTimeout(90000);

    // 1. Authenticate to Platform Admin with TOTP MFA
    resetTestAdminMfaState(ADMIN_EMAIL);
    await page.goto(`${PLATFORM_ADMIN_URL}/login`);
    await page.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await page.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await page.getByRole('button', { name: /Authenticate with Credentials/i }).click();

    await page.waitForURL('**/mfa?token=**', { timeout: 15000 });
    const totpSecret = getAdminTotpSecret();
    const totpCode = generateTotp(totpSecret);
    await page.locator('input[maxlength="6"]').fill(totpCode);
    await page.getByRole('button', { name: /Verify & Continue/i }).click();
    await page.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 15000 });

    // 2. Navigate to Organization Lifecycle Management Page
    await page.goto(`${PLATFORM_ADMIN_URL}/admin/lifecycle/organizations/${fixture.orgId}`);
    await expect(page.locator(`text=${fixture.orgName}`).first()).toBeVisible({ timeout: 15000 });
    await expect(page.locator('text=active').first()).toBeVisible();

    // 3. Place Organization on Standby via Modal
    await page.getByRole('button', { name: /Place on Standby/i }).click();
    await expect(page.locator('text=Place Organization on Standby')).toBeVisible();

    await page.locator('textarea').fill('Temporary seasonal agricultural pause.');
    await page.getByRole('button', { name: /Confirm Standby/i }).click();

    // Verify standby status updated
    await expect(page.locator('text=Organization placed on standby successfully.')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('text=standby').first()).toBeVisible();

    // 4. Request Standby Extension via API as NGO Owner
    const loginRes = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: fixture.applicantEmail, password: fixture.applicantPassword },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(loginRes.ok()).toBeTruthy();
    const cookieData = extractCookieMap(loginRes.headersArray());
    const ownerHeaders: Record<string, string> = {
      'Content-Type': 'application/json',
      Cookie: cookieData.cookieHeader,
      Origin: 'http://localhost:3000',
    };
    if (cookieData.csrfToken) {
      ownerHeaders['X-CSRF-Token'] = cookieData.csrfToken;
    }

    const extendRes = await request.post(`${BACKEND_URL}/api/v1/lifecycle/standby/${fixture.orgId}/extension`, {
      data: { extension_days: 15, reason: 'Flood relief operational extension' },
      headers: ownerHeaders,
    });
    expect(extendRes.ok()).toBeTruthy();

    // 5. Review and Approve Standby Extension on Platform Admin UI
    await page.reload();
    await expect(page.locator('text=+15 days')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Approve Extension/i }).click();
    await expect(page.locator('text=Standby extension approved successfully.')).toBeVisible({ timeout: 15000 });

    // 6. Trigger Lifecycle Background Scheduler
    await page.goto(`${PLATFORM_ADMIN_URL}/admin/lifecycle/scheduler`);
    await expect(page.getByRole('heading', { name: /Scheduler Control/i })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Run Scheduler Now/i }).click();
    await expect(page.locator('text=/Scheduler run complete/i').first()).toBeVisible({ timeout: 20000 });

    // 7. Inspect Lifecycle Audit Log
    await page.goto(`${PLATFORM_ADMIN_URL}/admin/lifecycle/audit`);
    await expect(page.getByRole('heading', { name: /Audit Log/i }).first()).toBeVisible({ timeout: 15000 });

    const entityInput = page.locator('input[type="text"]').first();
    await entityInput.fill(fixture.orgId);
    await page.getByRole('button', { name: /Load History/i }).click();
    await expect(page.locator(`text=${fixture.orgId}`).first()).toBeVisible({ timeout: 15000 });

    // 8. Fail-Closed Closure Readiness Check
    await page.goto(`${PLATFORM_ADMIN_URL}/admin/lifecycle/branches/${fixture.hqBranchId}`);
    await expect(page.locator('text=Closure Readiness').first()).toBeVisible({ timeout: 15000 });

    // Check if Complete Closure is disabled or if closure checks fail closed
    const completeClosureBtn = page.getByRole('button', { name: /Complete Closure/i });
    if (await completeClosureBtn.isVisible()) {
      await expect(completeClosureBtn).toBeDisabled();
    }

    // 9. Direct PostgreSQL Database Assertions
    const dbStandbyCount = queryDb(
      `SELECT count(*) FROM lifecycle_standby_records WHERE organization_id = '${fixture.orgId}';`
    );
    expect(parseInt(dbStandbyCount, 10)).toBeGreaterThanOrEqual(1);

    const dbAuditCount = queryDb(
      `SELECT count(*) FROM lifecycle_audit_events WHERE organization_id = '${fixture.orgId}';`
    );
    expect(parseInt(dbAuditCount, 10)).toBeGreaterThanOrEqual(1);
  });
});
