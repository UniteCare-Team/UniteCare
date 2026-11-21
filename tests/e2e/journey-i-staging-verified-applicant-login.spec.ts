import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  PLATFORM_ADMIN_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  getAdminTotpSecret,
  generateTotp,
  resetTestAdminMfaState,
  clearTestRateLimits,
} from './helpers';

test.describe('Browser Journey I — Staging Admin-Verified Applicant Login & Workspace Isolation', () => {
  const timestamp = Date.now();
  const syntheticEmail = `Rohit.Staging.${timestamp}@synthetic-ngo.org`;
  const normalizedEmail = syntheticEmail.toLowerCase();
  const syntheticPassword = 'Pass@123'; // Exact 8-character password
  const syntheticFullName = 'Rohit Sharma';

  test('registers synthetic applicant, verifies via Platform Admin staging workflow, logs out admin, signs in with original credentials, reaches /applications, and blocks /overview', async ({
    browser,
  }) => {
    test.setTimeout(120000);
    clearTestRateLimits();

    // 1. Open NGO Portal registration modal & verify placeholder + register 8-char password
    const applicantContext = await browser.newContext();
    const applicantPage = await applicantContext.newPage();

    await applicantPage.goto(`${NGO_PORTAL_URL}/register`);
    await expect(applicantPage).toHaveTitle(/UniteCare/i);

    const saveDraftBtn = applicantPage.getByRole('button', { name: /Save Draft/i });
    await expect(saveDraftBtn).toBeVisible();
    await saveDraftBtn.click();

    const modal = applicantPage.locator('div.fixed');
    await expect(modal.locator('h3:has-text("Applicant Account Setup")')).toBeVisible();

    const fullNameInput = modal.locator('input[type="text"]').first();
    await expect(fullNameInput).toHaveAttribute('placeholder', 'e.g. Rohit Sharma');

    const emailInput = modal.locator('input[type="email"]');
    const passwordInputs = modal.locator('input[type="password"]');
    const createBtn = modal.getByRole('button', { name: /Create Applicant Account/i });

    await fullNameInput.fill(syntheticFullName);
    await emailInput.fill(syntheticEmail);
    await passwordInputs.nth(0).fill(syntheticPassword);
    await passwordInputs.nth(1).fill(syntheticPassword);
    await createBtn.click();

    await expect(
      modal.locator('text=/Registration received|Verification instructions have been dispatched/i')
    ).toBeVisible({ timeout: 15000 });

    // 2. Confirm unverified applicant CANNOT log in before Platform Admin verification
    await applicantPage.goto(`${NGO_PORTAL_URL}/login`);
    await applicantPage.locator('#login-email').fill(syntheticEmail);
    await applicantPage.locator('#login-password').fill(syntheticPassword);
    await applicantPage.getByRole('button', { name: /Sign In/i }).click();

    await expect(
      applicantPage.locator('[role="alert"]:not(#__next-route-announcer__)')
    ).toContainText(
      /Invalid email address or password/i,
      { timeout: 15000 }
    );
    expect(applicantPage.url()).toContain('/login');

    // 3. Log in to Platform Admin with mandatory TOTP MFA and verify the synthetic applicant
    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();

    resetTestAdminMfaState(ADMIN_EMAIL);
    await adminPage.goto(`${PLATFORM_ADMIN_URL}/login`);
    await adminPage.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await adminPage.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await adminPage.getByRole('button', { name: /Authenticate with Credentials/i }).click();

    await adminPage.waitForURL('**/mfa?token=**', { timeout: 15000 });
    const totpCode = generateTotp(getAdminTotpSecret());
    await adminPage.locator('input[maxlength="6"]').fill(totpCode);
    await adminPage.getByRole('button', { name: /Verify & Continue/i }).click();

    await adminPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(
      adminPage.locator('text=/Pending Applicant Account Verifications/i')
    ).toBeVisible({ timeout: 15000 });

    const pendingRow = adminPage.locator('tr', { hasText: normalizedEmail });
    await expect(pendingRow).toBeVisible({ timeout: 15000 });
    await pendingRow.getByRole('button', { name: /Verify Applicant Account/i }).click();

    await expect(
      adminPage.locator(`text=Verified applicant account for ${normalizedEmail}`)
    ).toBeVisible({ timeout: 15000 });
    await expect(pendingRow).toHaveCount(0);

    // 4. Log out of Platform Admin
    const adminSignOutBtn = adminPage.getByRole('button', { name: /Sign Out|Logout|Log Out/i }).first();
    await expect(adminSignOutBtn).toBeVisible({ timeout: 10000 });
    await adminSignOutBtn.click();
    await adminPage.waitForURL('**/login', { timeout: 15000 });
    await adminContext.close();

    // 5. Log in as the newly verified applicant on NGO Portal using exact original registration email & password
    await applicantPage.goto(`${NGO_PORTAL_URL}/login`);
    await applicantPage.locator('#login-email').fill(syntheticEmail);
    await applicantPage.locator('#login-password').fill(syntheticPassword);
    await applicantPage.getByRole('button', { name: /Sign In/i }).click();

    // Confirm applicant reaches /applications (and NOT /overview)
    await applicantPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(
      applicantPage.getByRole('heading', { name: /NGO Applications & Status Tracking/i })
    ).toBeVisible({ timeout: 15000 });

    const cookies = await applicantContext.cookies();
    const sessionCookie = cookies.find((c) => c.name === 'uc_session');
    expect(sessionCookie).toBeDefined();
    expect(sessionCookie?.httpOnly).toBe(true);

    // 6. Confirm verified but unapproved applicant CANNOT access active NGO workspace (/overview)
    await applicantPage.goto(`${NGO_PORTAL_URL}/overview`);
    await applicantPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(applicantPage.locator('text=Organization Overview & Governance')).toHaveCount(0);

    await applicantContext.close();
  });
});
