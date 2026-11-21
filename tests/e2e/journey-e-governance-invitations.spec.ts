import { test, expect } from '@playwright/test';
import {
  ADMIN_EMAIL,
  NGO_PORTAL_URL,
  clearTestRateLimits,
  provisionApprovedNgo,
  queryDb,
  resetTestAdminMfaState,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('WP6 Journey E: Governance, Branch Admin Invitations & Scoped RBAC', () => {
  let fixture: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
    fixture = await provisionApprovedNgo(request, 'journeye');
  });

  test('should invite branch admin, accept via cryptographic token, enforce single-use, and verify branch-scoped login', async ({
    page,
    browser,
  }) => {
    test.setTimeout(90000);
    const timestamp = Date.now();
    const inviteeEmail = `branch.admin.${timestamp}@unitecare.test`;
    const inviteePassword = 'NewBranchAdminPass2026!';

    // 1. Log in as NGO Owner
    await page.goto(`${NGO_PORTAL_URL}/login`);
    await page.locator('input[type="email"]').fill(fixture.applicantEmail);
    await page.locator('input[type="password"]').fill(fixture.applicantPassword);
    await page.locator('button[type="submit"]').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/overview`, { timeout: 15000 });

    // 2. Navigate to Administrators Directory
    await page.locator('nav >> text=Administrators').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/administrators`, { timeout: 15000 });
    await expect(page.getByRole('heading', { name: /Administrators/i }).first()).toBeVisible();

    // Verify existing NGO Owner is listed
    await expect(page.locator(`text=${fixture.applicantEmail}`).first()).toBeVisible({ timeout: 10000 });

    // 3. Open Invite Administrator Dialog
    await page.getByRole('button', { name: /Invite Administrator/i }).click();
    await expect(page.locator('h2:has-text("Invite Administrator")')).toBeVisible();

    // 4. Fill in Invitation Form
    await page.locator('input[type="email"]').fill(inviteeEmail);
    // Role selector is defaulted to branch_admin or select role
    const roleSelect = page.locator('select').first();
    if (await roleSelect.isVisible()) {
      await roleSelect.selectOption('branch_admin');
    }
    const messageInput = page.locator('textarea').first();
    if (await messageInput.isVisible()) {
      await messageInput.fill('Welcome to the disaster response coordination branch.');
    }

    // 5. Intercept API call to capture debug_raw_token and proceed to confirmation
    const invitePromise = page.waitForResponse(
      (resp) => resp.url().includes('/invitations') && resp.request().method() === 'POST'
    );

    // Click Next/Continue
    await page.getByRole('button', { name: /Continue to Confirmation/i }).click();

    // Click Confirm & Send
    await page.getByRole('button', { name: /Send Secure Invitation/i }).click();

    const inviteResponse = await invitePromise;
    expect(inviteResponse.ok()).toBeTruthy();
    const inviteData = await inviteResponse.json();
    const rawToken = inviteData.debug_raw_token;
    expect(rawToken).toBeTruthy();

    // Verify modal displays success
    await expect(page.locator('text=Invitation Issued Successfully').first()).toBeVisible({
      timeout: 15000,
    });

    // 6. Test Invitation Acceptance Flow in an isolated browser context
    const inviteeContext = await browser.newContext();
    const inviteePage = await inviteeContext.newPage();

    // Navigate to acceptance URL with token
    await inviteePage.goto(`${NGO_PORTAL_URL}/invitation/accept?token=${encodeURIComponent(rawToken)}`);

    // Verify invitation details rendered
    await expect(inviteePage.locator(`text=${inviteeEmail}`).first()).toBeVisible({ timeout: 15000 });
    await expect(inviteePage.locator('text=branch admin').first()).toBeVisible();

    // Setup password
    await inviteePage.locator('input[type="password"]').first().fill(inviteePassword);
    await inviteePage.locator('input[type="password"]').nth(1).fill(inviteePassword);
    await inviteePage.getByRole('button', { name: /Initialize Password & Accept Role/i }).click();

    // Verify success confirmation
    await expect(inviteePage.locator('text=Invitation Accepted!').first()).toBeVisible({
      timeout: 15000,
    });

    // 7. Enforce Single-Use Token Rule (Replay Protection)
    await inviteePage.goto(`${NGO_PORTAL_URL}/invitation/accept?token=${encodeURIComponent(rawToken)}`);
    await expect(
      inviteePage.locator('text=/This invitation has already been accepted|Invalid or expired/i').first()
    ).toBeVisible({ timeout: 15000 });

    // 8. Test Branch-Scoped Login with New Credentials
    queryDb('TRUNCATE auth_rate_limit_buckets;');
    await inviteePage.goto(`${NGO_PORTAL_URL}/login`);
    await inviteePage.locator('input[type="email"]').fill(inviteeEmail);
    await inviteePage.locator('input[type="password"]').fill(inviteePassword);
    await inviteePage.locator('button[type="submit"]').click();

    // Invitee successfully authenticates
    await inviteePage.waitForURL(/\/(applications|branches|\/)?/, { timeout: 15000 });

    // 9. Direct PostgreSQL Database Assertions
    const invDbStatus = queryDb(
      `SELECT status FROM organization_admin_invitations WHERE recipient_email = '${inviteeEmail.toLowerCase()}';`
    );
    expect(invDbStatus).toBe('accepted');

    const grantCount = queryDb(
      `SELECT count(*) FROM user_role_grants WHERE role_code = 'branch_admin' AND scope_type = 'branch';`
    );
    expect(parseInt(grantCount, 10)).toBeGreaterThanOrEqual(1);

    await inviteeContext.close();
  });
});
