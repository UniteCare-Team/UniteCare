import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  BACKEND_URL,
  queryDb,
  createSyntheticDocFile,
} from './helpers';

test.describe('Browser Journey B — NGO Multi-Step Onboarding Application', () => {
  const timestamp = Date.now();
  const applicantEmail = `applicant.jb.${timestamp}@kolkatarelief.org`;
  const applicantName = `Dr. S. K. Bose ${timestamp}`;
  const applicantPassword = 'ValidPassword2026!';
  const orgLegalName = `Kolkata Disaster Relief Foundation ${timestamp}`;
  const orgDisplayName = `KDRF Hub ${timestamp}`;
  const regNumber = `WB-SOC-${timestamp}`;
  const officialEmail = `contact.${timestamp}@kdrf-hub.org`;

  test('should complete 6-step onboarding wizard, upload 4 compliance docs, verify draft persistence, and submit', async ({
    page,
  }) => {
    test.setTimeout(120000);

    // 1. Register & verify applicant via API for clean test setup
    const regRes = await page.request.post(`${BACKEND_URL}/api/v1/onboarding/register`, {
      data: {
        full_name: applicantName,
        email: applicantEmail,
        password: applicantPassword,
      },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(regRes.ok()).toBeTruthy();
    const regJson = await regRes.json();
    expect(regJson.debug_raw_token).toBeDefined();

    // Verify email token
    const verifyRes = await page.request.post(`${BACKEND_URL}/api/v1/onboarding/verify-email`, {
      data: { token: regJson.debug_raw_token },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(verifyRes.ok()).toBeTruthy();

    // 2. Log in through the NGO portal UI
    await page.goto(`${NGO_PORTAL_URL}/login`);
    await page.locator('input[type="email"]').fill(applicantEmail);
    await page.locator('input[type="password"]').fill(applicantPassword);
    await page.getByRole('button', { name: /Sign In/i }).click();

    // Redirects to /applications
    await page.waitForURL('**/applications', { timeout: 15000 });

    // 3. Navigate to registration onboarding wizard
    await page.goto(`${NGO_PORTAL_URL}/register`);
    await page.waitForSelector('text=NGO Onboarding & Self-Registration', { timeout: 15000 });
    await expect(page.locator('header')).toHaveCount(1);
    await expect(page.locator('header').getByText('NGO Onboarding', { exact: true })).toBeVisible();

    // Step 1: Organization Information
    await expect(page.locator('text=Organization Information').first()).toBeVisible();
    await page.locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]').fill(orgLegalName);
    await page.locator('input[placeholder="e.g. Kolkata Relief Hub"]').fill(orgDisplayName);
    await page.locator('input[placeholder="e.g. S/2L/12345 of 2021"]').fill(regNumber);

    // Save draft and verify persistence
    const saveDraftBtn = page.getByRole('button', { name: /Save Draft/i });
    await saveDraftBtn.click();
    await expect(page.locator('text=Draft saved successfully.')).toBeVisible({ timeout: 10000 });

    // Reload page to verify draft auto-restoration
    await page.reload();
    await page.waitForSelector('text=NGO Onboarding & Self-Registration', { timeout: 15000 });
    await expect(page.locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')).toHaveValue(orgLegalName);
    await expect(page.locator('input[placeholder="e.g. S/2L/12345 of 2021"]')).toHaveValue(regNumber);

    // Advance to Step 2: Registered Address & Official Contact
    await page.getByRole('button', { name: /Next Step/i }).click();
    await expect(page.getByRole('heading', { name: /Registered Address & Contact/i })).toBeVisible({ timeout: 10000 });

    await page.locator('input[placeholder="contact@kolkatarelief.org"]').fill(officialEmail);
    await page.locator('input[placeholder="+91 98300 00000"]').fill('+91 98300 12345');
    await page.locator('input[placeholder="Premises No., Building Name, Street / Road"]').fill('88 Chowringhee Road, 4th Floor');
    await page.locator('input[placeholder="e.g. Kolkata"]').fill('Kolkata');
    await page.locator('input[placeholder="700001"]').fill('700020');

    // Advance to Step 3: Operational Overview
    await page.getByRole('button', { name: /Next Step/i }).click();
    await expect(page.getByRole('heading', { name: /Operational Overview/i })).toBeVisible({ timeout: 10000 });

    // Advance to Step 4: Primary Representative
    await page.getByRole('button', { name: /Next Step/i }).click();
    await expect(page.getByRole('heading', { name: /Primary Representative/i })).toBeVisible({ timeout: 10000 });

    await page.locator('input[placeholder="e.g. Dr. Anirban Roy"]').fill(applicantName);
    await page.locator('input[placeholder="anirban.roy@kolkatarelief.org"]').fill(applicantEmail);
    await page.locator('input[type="tel"]').fill('+91 98301 98765');

    // Advance to Step 5: Compliance Documents
    await page.getByRole('button', { name: /Next Step/i }).click();
    await expect(page.getByRole('heading', { name: /Compliance Documents/i })).toBeVisible({ timeout: 10000 });

    // Create 4 synthetic test PDFs
    const docRegCert = createSyntheticDocFile(`reg_cert_${timestamp}.pdf`);
    const docPanCard = createSyntheticDocFile(`pan_card_${timestamp}.pdf`);
    const docTrustDeed = createSyntheticDocFile(`trust_deed_${timestamp}.pdf`);
    const docAddressProof = createSyntheticDocFile(`address_proof_${timestamp}.pdf`);

    // Upload 4 mandatory documents via file inputs
    await page.setInputFiles('#file-input-registration_certificate', docRegCert);
    await expect(page.locator('text=Document "').first()).toBeVisible({ timeout: 15000 });

    await page.setInputFiles('#file-input-pan_card', docPanCard);
    await expect(page.locator('text=Document "').first()).toBeVisible({ timeout: 15000 });

    await page.setInputFiles('#file-input-bylaws_trust_deed', docTrustDeed);
    await expect(page.locator('text=Document "').first()).toBeVisible({ timeout: 15000 });

    await page.setInputFiles('#file-input-address_proof', docAddressProof);
    await expect(page.locator('text=Document "').first()).toBeVisible({ timeout: 15000 });

    // Verify 4 mandatory badge indicates complete
    await expect(page.locator('text=4 of 4 Mandatory Attached')).toBeVisible({ timeout: 10000 });

    // Advance to Step 6: Review & Final Submission
    await page.getByRole('button', { name: /Next Step/i }).click();
    await expect(page.getByRole('heading', { name: /Review & Submit/i })).toBeVisible({ timeout: 10000 });

    // Fill notes and accept declaration
    await page.locator('textarea').fill('Statutory application submitted for disaster relief coordination.');
    const declarationCheckbox = page.locator('input[type="checkbox"]');
    await declarationCheckbox.check();
    expect(await declarationCheckbox.isChecked()).toBe(true);

    // Submit Application
    const submitBtn = page.getByRole('button', { name: /Submit Application/i });
    await expect(submitBtn).toBeEnabled();
    await submitBtn.click();

    // Confirm submission in the Phase 3 confirmation dialog
    const confirmBtn = page.getByRole('button', { name: /Confirm & Submit Application/i });
    await expect(confirmBtn).toBeVisible({ timeout: 10000 });
    await confirmBtn.click();

    // Verify post-submission confirmation feedback
    await expect(
      page.locator('text=/Application.*(submitted successfully|successfully submitted)/i').first()
    ).toBeVisible({ timeout: 15000 });

    // Navigate to tracking view via the confirmation screen CTA
    const trackLink = page.getByRole('link', { name: /Track Application Status/i });
    await expect(trackLink).toBeVisible({ timeout: 10000 });
    await trackLink.click();

    await page.waitForURL('**/applications/**', { timeout: 15000 });

    // 4. Direct Database Check
    const dbStatus = queryDb(
      `SELECT status FROM organization_applications WHERE legal_name = '${orgLegalName}';`
    );
    expect(dbStatus).toBe('submitted');

    // Verify 4 documents exist in DB
    const docCount = queryDb(
      `SELECT count(*) FROM organization_documents WHERE application_id = (SELECT id FROM organization_applications WHERE legal_name = '${orgLegalName}');`
    );
    expect(parseInt(docCount, 10)).toBeGreaterThanOrEqual(4);
  });
});
