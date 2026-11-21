import { test, expect } from '@playwright/test';
import {
  PLATFORM_ADMIN_URL,
  BACKEND_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  getAdminTotpSecret,
  generateTotp,
  queryDb,
  resetTestAdminMfaState,
  createSyntheticDocFile,
  extractCookieMap,
} from './helpers';

test.describe('Browser Journey C — Platform Admin Application Review & Approval', () => {
  const timestamp = Date.now();
  const applicantEmail = `applicant.jc.${timestamp}@kolkatarelief.org`;
  const applicantName = `Dr. Jayanta Sen ${timestamp}`;
  const applicantPassword = 'ValidPassword2026!';
  const orgLegalName = `Bengal Disaster Response Society ${timestamp}`;
  const orgDisplayName = `BDRS Hub ${timestamp}`;
  const regNumber = `BDRS-${timestamp}`;

  let applicationId: string;
  let applicantUserId: string;

  test.beforeAll(async ({ request }) => {
    // 1. Provision applicant
    const regRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/register`, {
      data: {
        full_name: applicantName,
        email: applicantEmail,
        password: applicantPassword,
      },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(regRes.ok()).toBeTruthy();
    const regJson = await regRes.json();

    const verifyRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/verify-email`, {
      data: { token: regJson.debug_raw_token },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(verifyRes.ok()).toBeTruthy();
    const verifyJson = await verifyRes.json();
    applicantUserId = verifyJson.user_id;

    // 2. Login applicant to get session cookie
    const loginRes = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: applicantEmail, password: applicantPassword },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(loginRes.ok()).toBeTruthy();
    const cookieData = extractCookieMap(loginRes.headersArray());
    const authHeaders: Record<string, string> = {
      'Content-Type': 'application/json',
      Cookie: cookieData.cookieHeader,
      Origin: 'http://localhost:3000',
    };
    if (cookieData.csrfToken) {
      authHeaders['X-CSRF-Token'] = cookieData.csrfToken;
    }

    // 3. Create draft application
    const draftRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/applications`, {
      data: {
        legal_name: orgLegalName,
        display_name: orgDisplayName,
        ngo_category: 'society',
        registration_number: regNumber,
        official_email: `contact.${timestamp}@bdrs-hub.org`,
        official_phone: '+91 98300 55555',
        address_line1: '14 Ripon Street',
        city: 'Kolkata',
        district: 'Kolkata',
        state: 'West Bengal',
        postal_code: '700016',
        country: 'India',
        assistance_categories: ['disaster_relief', 'healthcare'],
        areas_of_operation: ['Kolkata', 'Howrah'],
        primary_representative_name: applicantName,
        primary_representative_designation: 'Managing Director',
        primary_representative_email: applicantEmail,
        primary_representative_phone: '+91 98300 55555',
      },
      headers: authHeaders,
    });
    expect(draftRes.ok()).toBeTruthy();
    const draftJson = await draftRes.json();
    applicationId = draftJson.id;

    // 4. Upload 4 compliance docs
    const docTypes = ['registration_certificate', 'pan_card', 'bylaws_trust_deed', 'address_proof'];
    for (const dt of docTypes) {
      const docPath = createSyntheticDocFile(`${dt}_${timestamp}.pdf`);
      const fs = await import('fs');
      const b64 = fs.readFileSync(docPath).toString('base64');
      const upRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/applications/${applicationId}/documents`, {
        data: {
          document_type: dt,
          file_name: `${dt}.pdf`,
          file_content_base64: b64,
          mime_type: 'application/pdf',
        },
        headers: authHeaders,
      });
      expect(upRes.ok()).toBeTruthy();
    }

    // 5. Submit application
    const submitRes = await request.post(`${BACKEND_URL}/api/v1/onboarding/applications/${applicationId}/submit`, {
      data: { submission_notes: 'Initial formal submission for disaster relief license.' },
      headers: authHeaders,
    });
    expect(submitRes.ok()).toBeTruthy();
  });

  test('should log into Platform Admin with MFA, review submission, issue correction request, verify resubmission, and grant final approval', async ({
    page,
  }) => {
    test.setTimeout(120000);

    // 1. Navigate to Platform Admin Login
    resetTestAdminMfaState(ADMIN_EMAIL);
    await page.goto(`${PLATFORM_ADMIN_URL}/login`);
    await page.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await page.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await page.getByRole('button', { name: /Authenticate with Credentials/i }).click();

    // 2. Complete MFA Challenge
    await page.waitForURL('**/mfa?token=**', { timeout: 15000 });
    const totpSecret = getAdminTotpSecret();
    const totpCode = generateTotp(totpSecret);
    await page.locator('input[maxlength="6"]').fill(totpCode);
    await page.getByRole('button', { name: /Verify & Continue/i }).click();

    // 3. Land on Applications Workspace
    await page.waitForURL('**/applications', { timeout: 15000 });
    await expect(page.locator(`text=${orgLegalName}`)).toBeVisible({ timeout: 15000 });

    // 4. Open Application Review Workspace
    await page.goto(`${PLATFORM_ADMIN_URL}/applications/${applicationId}`);
    await expect(page.locator(`text=${orgLegalName}`).first()).toBeVisible({ timeout: 15000 });

    // Verify 4 documents are visible in the reviewer panel
    await expect(page.getByText('REGISTRATION CERTIFICATE', { exact: true })).toBeVisible();
    await expect(page.getByText('PAN CARD', { exact: true })).toBeVisible();
    await expect(page.getByText('BYLAWS TRUST DEED', { exact: true })).toBeVisible();
    await expect(page.getByText('ADDRESS PROOF', { exact: true })).toBeVisible();

    // 5. Test Correction Request Flow
    await page.getByRole('button', { name: /Request Corrections/i }).click();
    await page.locator('textarea.form-textarea').fill('Please provide certified true copy of registration certificate.');
    await page.locator('input[placeholder*="Specific instruction"]').first().fill('Scanned copy must clearly show registrar stamp.');
    await page.getByRole('button', { name: /Send Correction Request/i }).click();

    // Verify status changes to CORRECTION_REQUESTED
    await expect(page.locator('text=CORRECTION_REQUESTED').first()).toBeVisible({ timeout: 15000 });
    const dbStatus1 = queryDb(`SELECT status FROM organization_applications WHERE id = '${applicationId}';`);
    expect(dbStatus1).toBe('correction_requested');

    // 6. Applicant re-submits application via API
    const applicantLogin = await page.request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: applicantEmail, password: applicantPassword },
    });
    expect(applicantLogin.ok()).toBeTruthy();
    const applicantCookieData = extractCookieMap(applicantLogin.headersArray());
    const resubmitHeaders: Record<string, string> = {
      'Content-Type': 'application/json',
      Cookie: applicantCookieData.cookieHeader,
      Origin: 'http://localhost:3000',
    };
    if (applicantCookieData.csrfToken) {
      resubmitHeaders['X-CSRF-Token'] = applicantCookieData.csrfToken;
    }
    const resubmitRes = await page.request.post(`${BACKEND_URL}/api/v1/onboarding/applications/${applicationId}/resubmit`, {
      data: { submission_notes: 'Uploaded updated registrar stamped certificate.' },
      headers: resubmitHeaders,
    });
    expect(resubmitRes.ok()).toBeTruthy();

    // 7. Admin refreshes review page
    await page.reload();
    await expect(page.locator('text=SUBMITTED').first()).toBeVisible({ timeout: 15000 });

    // 8. Admin completes verification checklist
    const checkboxes = page.locator('input[type="checkbox"]');
    const cbCount = await checkboxes.count();
    for (let i = 0; i < cbCount; i++) {
      if (!(await checkboxes.nth(i).isChecked())) {
        await checkboxes.nth(i).check();
      }
    }

    // 9. Grant Final Approval
    await page.getByRole('button', { name: /Approve Application/i }).click();
    await page.locator('textarea.form-textarea').fill('All West Bengal statutory compliance criteria satisfied.');
    await page.getByRole('button', { name: /Confirm & Approve/i }).click();

    // Verify approval confirmation
    await expect(page.locator('text=Application approved successfully!')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('text=App: APPROVED')).toBeVisible({ timeout: 15000 });

    // 10. Direct PostgreSQL Verification of Canonical Activation
    const dbStatus2 = queryDb(`SELECT status FROM organization_applications WHERE id = '${applicationId}';`);
    expect(dbStatus2).toBe('approved');

    // Canonical organization created
    const orgId = queryDb(`SELECT organization_id FROM organization_applications WHERE id = '${applicationId}';`);
    expect(orgId).toBeTruthy();

    const orgName = queryDb(`SELECT name FROM organizations WHERE id = '${orgId}';`);
    expect(orgName).toBe(orgLegalName);

    // Canonical Headquarters branch created with code HQ and is_headquarters = true
    const hqCode = queryDb(`SELECT branch_code FROM organization_branches WHERE organization_id = '${orgId}' AND is_headquarters = true;`);
    expect(hqCode).toBe('HQ');

    // Organization owner assigned to applicant
    const ownerUserId = queryDb(`SELECT user_id FROM organization_owners WHERE organization_id = '${orgId}';`);
    expect(ownerUserId).toBe(applicantUserId);

    // Role grant created for ngo_owner
    const roleCount = queryDb(
      `SELECT count(*) FROM user_role_grants WHERE user_id = '${applicantUserId}' AND role_code = 'ngo_owner';`
    );
    expect(parseInt(roleCount, 10)).toBeGreaterThanOrEqual(1);
  });
});
