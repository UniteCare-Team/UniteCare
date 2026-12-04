import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  PLATFORM_ADMIN_URL,
  BACKEND_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  getAdminTotpSecret,
  generateTotp,
  queryDb,
  resetTestAdminMfaState,
  clearTestRateLimits,
  createSyntheticDocFile,
} from './helpers';

test.describe('Browser Journey I — Direct Applicant Registration, Immediate Login & Mandatory NGO Approval Lifecycle', () => {
  const timestamp = Date.now();
  const applicantEmail = `Rohit.Direct.${timestamp}@synthetic-ngo.org`;
  const normalizedEmail = applicantEmail.toLowerCase();
  const applicantPassword = 'Pass@123'; // Exact 8-character password
  const applicantFullName = 'Rohit Sharma';

  const unapprovedEmail = `Unapproved.Other.${timestamp}@synthetic-ngo.org`;
  const unapprovedPassword = 'Other@88';

  const orgLegalName = `Bengal Direct Relief Trust ${timestamp}`;
  const orgDisplayName = `BDRT Hub ${timestamp}`;
  const regNumber = `WB-DIR-${timestamp}`;
  const officialEmail = `office.${timestamp}@bdrt-hub.org`;

  test('executes full 13-step direct applicant lifecycle: register -> immediate login -> /applications -> draft & docs -> submit -> admin MFA correction -> applicant resubmit -> admin approve -> org activation -> /overview -> unapproved isolation', async ({
    browser,
  }) => {
    test.setTimeout(180000);
    clearTestRateLimits();

    const applicantContext = await browser.newContext();
    const applicantPage = await applicantContext.newPage();

    // =========================================================================
    // Steps 1 & 2: Register synthetic applicant & confirm account creation
    // =========================================================================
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

    await fullNameInput.fill(applicantFullName);
    await emailInput.fill(applicantEmail);
    await passwordInputs.nth(0).fill(applicantPassword);
    await passwordInputs.nth(1).fill(applicantPassword);
    await createBtn.click();

    await expect(
      modal.locator('text=/Your account has been created successfully/i')
    ).toBeVisible({ timeout: 15000 });
    await expect(modal.locator('text=/Platform Administrator must verify/i')).toHaveCount(0);
    await expect(modal.getByRole('button', { name: /Continue to Sign In/i })).toBeVisible();

    // =========================================================================
    // Steps 3 & 4: Immediately sign in using exact same email & password
    // WITHOUT any Platform Admin verification, and confirm access to /applications
    // =========================================================================
    await applicantPage.goto(`${NGO_PORTAL_URL}/login`);
    await applicantPage.locator('#login-email').fill(applicantEmail);
    await applicantPage.locator('#login-password').fill(applicantPassword);
    await applicantPage.getByRole('button', { name: /Sign In/i }).click();

    await applicantPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(
      applicantPage.getByRole('heading', { name: /NGO Applications & Status Tracking/i })
    ).toBeVisible({ timeout: 15000 });

    const cookies = await applicantContext.cookies();
    const sessionCookie = cookies.find((c) => c.name === 'uc_session');
    expect(sessionCookie).toBeDefined();
    expect(sessionCookie?.httpOnly).toBe(true);

    // Pre-approval guard check on the applicant before NGO submission/approval
    await applicantPage.goto(`${NGO_PORTAL_URL}/overview`);
    await applicantPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(applicantPage.locator('text=Organization Overview & Governance')).toHaveCount(0);

    // =========================================================================
    // Steps 5 & 6: Draft application, upload 4 mandatory compliance docs, submit
    // =========================================================================
    await applicantPage.goto(`${NGO_PORTAL_URL}/register`);
    await applicantPage.waitForSelector('text=NGO Onboarding & Self-Registration', {
      timeout: 15000,
    });

    // Step 1: Organization Information
    await applicantPage
      .locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
      .fill(orgLegalName);
    await applicantPage.locator('input[placeholder="e.g. Kolkata Relief Hub"]').fill(orgDisplayName);
    await applicantPage.locator('input[placeholder="e.g. S/2L/12345 of 2021"]').fill(regNumber);

    await applicantPage.getByRole('button', { name: /Save Draft/i }).click();
    await expect(applicantPage.locator('text=Draft saved successfully.')).toBeVisible({
      timeout: 15000,
    });

    // Step 2: Registered Address & Contact
    await applicantPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      applicantPage.getByRole('heading', { name: /Registered Address & Contact/i })
    ).toBeVisible({ timeout: 10000 });
    await applicantPage.locator('input[placeholder="contact@kolkatarelief.org"]').fill(officialEmail);
    await applicantPage.locator('input[placeholder="+91 98300 00000"]').fill('+91 98300 12345');
    await applicantPage
      .locator('input[placeholder="Premises No., Building Name, Street / Road"]')
      .fill('42 Park Street');
    await applicantPage.locator('input[placeholder="e.g. Kolkata"]').fill('Kolkata');
    await applicantPage.locator('input[placeholder="700001"]').fill('700016');

    // Step 3: Operational Overview
    await applicantPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      applicantPage.getByRole('heading', { name: /Operational Overview/i })
    ).toBeVisible({ timeout: 10000 });

    // Step 4: Primary Representative
    await applicantPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      applicantPage.getByRole('heading', { name: /Primary Representative/i })
    ).toBeVisible({ timeout: 10000 });
    await applicantPage.locator('input[placeholder="e.g. Dr. Anirban Roy"]').fill(applicantFullName);
    await applicantPage
      .locator('input[placeholder="anirban.roy@kolkatarelief.org"]')
      .fill(normalizedEmail);
    await applicantPage.locator('input[type="tel"]').fill('+91 98301 54321');

    // Step 5: Compliance Documents (upload all 4 mandatory PDFs)
    await applicantPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      applicantPage.getByRole('heading', { name: /Compliance Documents/i })
    ).toBeVisible({ timeout: 10000 });

    const docSlots = [
      'registration_certificate',
      'pan_card',
      'bylaws_trust_deed',
      'address_proof',
    ];
    for (const slot of docSlots) {
      const pdfFile = createSyntheticDocFile(`ji_${slot}_${timestamp}.pdf`);
      await applicantPage.setInputFiles(`#file-input-${slot}`, pdfFile);
      await expect(applicantPage.locator('text=Document "').first()).toBeVisible({
        timeout: 15000,
      });
    }
    await expect(applicantPage.locator('text=4 of 4 Mandatory Attached')).toBeVisible({
      timeout: 10000,
    });

    // Step 6: Review & Submit
    await applicantPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(applicantPage.getByRole('heading', { name: /Review & Submit/i })).toBeVisible({
      timeout: 10000,
    });
    await applicantPage
      .locator('textarea')
      .fill('Direct registration E2E statutory NGO application submission.');
    await applicantPage.locator('input[type="checkbox"]').check();

    await applicantPage.getByRole('button', { name: /Submit Application/i }).click();
    await applicantPage.getByRole('button', { name: /Confirm & Submit Application/i }).click();

    await expect(
      applicantPage
        .locator('text=/Application.*(submitted successfully|successfully submitted)/i')
        .first()
    ).toBeVisible({ timeout: 15000 });

    const applicationId = queryDb(
      `SELECT id FROM organization_applications WHERE legal_name = '${orgLegalName}';`
    );
    expect(applicationId).toBeTruthy();

    // =========================================================================
    // Steps 7 & 8: Sign in as Platform Admin with MFA, confirm obsolete
    // pending-applicant panel is gone, and request corrections on NGO app
    // =========================================================================
    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();

    resetTestAdminMfaState(ADMIN_EMAIL);
    await adminPage.goto(`${PLATFORM_ADMIN_URL}/login`);
    await adminPage.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await adminPage.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await adminPage.getByRole('button', { name: /Authenticate with Credentials/i }).click();

    await adminPage.waitForURL('**/mfa?token=**', { timeout: 15000 });
    await adminPage.locator('input[maxlength="6"]').fill(generateTotp(getAdminTotpSecret()));
    await adminPage.getByRole('button', { name: /Verify & Continue/i }).click();

    await adminPage.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 15000 });
    await adminPage.goto(`${PLATFORM_ADMIN_URL}/applications`);
    await expect(adminPage.locator(`text=${orgLegalName}`)).toBeVisible({ timeout: 15000 });
    await expect(
      adminPage.locator('text=/Pending Applicant Account Verifications/i')
    ).toHaveCount(0);

    await adminPage.goto(`${PLATFORM_ADMIN_URL}/applications/${applicationId}`);
    await expect(adminPage.locator(`text=${orgLegalName}`).first()).toBeVisible({
      timeout: 15000,
    });

    await adminPage.getByRole('button', { name: /Request Corrections/i }).click();
    await adminPage
      .locator('textarea.form-textarea')
      .fill('Please include building suite number on registered office address.');
    await adminPage
      .locator('input[placeholder*="Specific instruction"]')
      .first()
      .fill('Confirm registrar office stamp on registration certificate.');
    await adminPage.getByRole('button', { name: /Send Correction Request/i }).click();

    await expect(adminPage.locator('text=CORRECTION_REQUESTED').first()).toBeVisible({
      timeout: 15000,
    });

    // =========================================================================
    // Step 9: Sign in as applicant (fresh login) and resubmit NGO application
    // =========================================================================
    await applicantContext.clearCookies();
    await applicantPage.goto(`${NGO_PORTAL_URL}/login`);
    await applicantPage.locator('#login-email').fill(applicantEmail);
    await applicantPage.locator('#login-password').fill(applicantPassword);
    await applicantPage.getByRole('button', { name: /Sign In/i }).click();

    await applicantPage.waitForURL('**/applications**', { timeout: 15000 });
    if (!applicantPage.url().includes(`/applications/${applicationId}`)) {
      await applicantPage.goto(`${NGO_PORTAL_URL}/applications/${applicationId}`);
    }
    await expect(
      applicantPage.locator('text=/Action Required: Corrections Requested/i')
    ).toBeVisible({ timeout: 15000 });

    await applicantPage.getByRole('button', { name: /Resubmit for Review/i }).click();
    await applicantPage
      .locator('textarea[placeholder*="Explain the specific changes"]')
      .fill('Confirmed office address and registrar stamp details.');
    await applicantPage.getByRole('button', { name: /Confirm & Resubmit/i }).click();

    await expect(
      applicantPage.locator('text=/Application successfully resubmitted/i')
    ).toBeVisible({ timeout: 15000 });

    // =========================================================================
    // Steps 10 & 11: Approve NGO application as Platform Admin & confirm
    // canonical organization activation in PostgreSQL
    // =========================================================================
    await adminPage.reload();
    await expect(adminPage.locator('text=SUBMITTED').first()).toBeVisible({ timeout: 15000 });

    const checkboxes = adminPage.locator('input[type="checkbox"]');
    const cbCount = await checkboxes.count();
    for (let i = 0; i < cbCount; i++) {
      if (!(await checkboxes.nth(i).isChecked())) {
        await checkboxes.nth(i).check();
      }
    }

    await adminPage.getByRole('button', { name: /Approve Application/i }).click();
    await adminPage
      .locator('textarea.form-textarea')
      .fill('All West Bengal statutory NGO compliance requirements verified.');
    await adminPage.getByRole('button', { name: /Confirm & Approve/i }).click();

    await expect(adminPage.locator('text=Application approved successfully!')).toBeVisible({
      timeout: 15000,
    });
    await expect(adminPage.locator('text=App: APPROVED')).toBeVisible({ timeout: 15000 });

    const orgId = queryDb(
      `SELECT organization_id FROM organization_applications WHERE id = '${applicationId}';`
    );
    expect(orgId).toBeTruthy();

    const orgState = queryDb(
      `SELECT status || '|' || verification_status FROM organizations WHERE id = '${orgId}';`
    );
    expect(orgState).toBe('active|verified');

    const hqCode = queryDb(
      `SELECT branch_code FROM organization_branches WHERE organization_id = '${orgId}' AND is_headquarters = true;`
    );
    expect(hqCode).toBe('HQ');

    const applicantUserId = queryDb(
      `SELECT user_id FROM user_identifiers WHERE normalized_value = '${normalizedEmail}' AND identifier_type = 'email';`
    );
    const ownerGrantCount = queryDb(
      `SELECT count(*) FROM user_role_grants WHERE user_id = '${applicantUserId}' AND role_code = 'ngo_owner' AND revoked_at IS NULL;`
    );
    expect(parseInt(ownerGrantCount, 10)).toBeGreaterThanOrEqual(1);

    // Email verification state remains honestly 'f' (Platform Admin NGO approval never falsifies email verification)
    const emailVerifiedFlag = queryDb(
      `SELECT is_verified FROM user_identifiers WHERE normalized_value = '${normalizedEmail}' AND identifier_type = 'email';`
    );
    expect(emailVerifiedFlag).toBe('f');

    await adminContext.close();

    // =========================================================================
    // Step 12: Confirm approved applicant can now access /overview
    // =========================================================================
    await applicantContext.clearCookies();
    await applicantPage.goto(`${NGO_PORTAL_URL}/login`);
    await applicantPage.locator('#login-email').fill(applicantEmail);
    await applicantPage.locator('#login-password').fill(applicantPassword);
    await applicantPage.getByRole('button', { name: /Sign In/i }).click();

    await applicantPage.waitForURL('**/overview', { timeout: 15000 });
    await expect(applicantPage.locator('text=Organization Overview & Governance')).toBeVisible({
      timeout: 15000,
    });
    await applicantContext.close();

    // =========================================================================
    // Step 13: Confirm a separate unapproved applicant CANNOT access /overview
    // or active NGO operational APIs
    // =========================================================================
    const unapprovedContext = await browser.newContext();
    const unapprovedPage = await unapprovedContext.newPage();

    const unregRes = await unapprovedPage.request.post(
      `${BACKEND_URL}/api/v1/onboarding/register`,
      {
        data: {
          full_name: 'Unapproved Applicant',
          email: unapprovedEmail,
          password: unapprovedPassword,
        },
        headers: { 'Content-Type': 'application/json' },
      }
    );
    expect(unregRes.ok()).toBeTruthy();

    await unapprovedPage.goto(`${NGO_PORTAL_URL}/login`);
    await unapprovedPage.locator('#login-email').fill(unapprovedEmail);
    await unapprovedPage.locator('#login-password').fill(unapprovedPassword);
    await unapprovedPage.getByRole('button', { name: /Sign In/i }).click();

    await unapprovedPage.waitForURL('**/applications', { timeout: 15000 });

    // Attempting direct navigation to /overview redirects back to /applications
    await unapprovedPage.goto(`${NGO_PORTAL_URL}/overview`);
    await unapprovedPage.waitForURL('**/applications', { timeout: 15000 });
    await expect(unapprovedPage.locator('text=Organization Overview & Governance')).toHaveCount(0);

    // Backend operational APIs enforce 403 Forbidden (not merely frontend hiding)
    const orgMeStatus = await unapprovedPage.evaluate(async () => {
      const r = await fetch('/api/v1/organizations/me', { credentials: 'include' });
      return r.status;
    });
    expect(orgMeStatus).toBe(403);

    const targetOrgStatus = await unapprovedPage.evaluate(async (targetId) => {
      const r = await fetch(`/api/v1/organizations/${targetId}`, { credentials: 'include' });
      return r.status;
    }, orgId);
    expect(targetOrgStatus).toBe(403);

    const crossAppStatus = await unapprovedPage.evaluate(async (targetAppId) => {
      const r = await fetch(`/api/v1/onboarding/applications/${targetAppId}`, {
        credentials: 'include',
      });
      return r.status;
    }, applicationId);
    expect(crossAppStatus).toBe(403);

    await unapprovedContext.close();
  });
});
