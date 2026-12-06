import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  PLATFORM_ADMIN_URL,
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  getAdminTotpSecret,
  generateTotp,
  queryDb,
  resetTestAdminMfaState,
  clearTestRateLimits,
  createSyntheticDocFile,
} from './helpers';

test.describe('Browser Journey K — Master NGO Auth, Private Storage, Individual Dashboard, Achievements & Multi-NGO Isolation (Journeys 1–8)', () => {
  test.beforeAll(() => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
  });

  test('executes Journeys 1 through 8 end-to-end against real PostgreSQL, FastAPI, NGO Portal, and Platform Admin', async ({
    browser,
  }) => {
    test.setTimeout(300000);
    clearTestRateLimits();

    const ts = Date.now();
    const ngo1Name = `Sundarban Coastal Relief Society ${ts}`;
    const ngo1Display = `Sundarban Relief ${ts}`;
    const ngo1RegNo = `WB-JK1-${ts.toString().slice(-6)}`;
    const ngo1Email = `founder.jk1.${ts}@sundarbanrelief.org`;
    const ngo1Pass = 'SundarbanPass#2026';

    const ngo2Name = `Howrah Community Care Trust ${ts}`;
    const ngo2Display = `Howrah Care ${ts}`;
    const ngo2RegNo = `WB-JK2-${ts.toString().slice(-6)}`;
    const ngo2Email = `founder.jk2.${ts}@howrahcare.org`;
    const ngo2Pass = 'HowrahPass#2026';

    const docReg1 = createSyntheticDocFile(`jk1_reg_${ts}.pdf`);
    const docPan1 = createSyntheticDocFile(`jk1_pan_${ts}.pdf`);
    const docBylaws1 = createSyntheticDocFile(`jk1_bylaws_${ts}.pdf`);
    const docAddr1 = createSyntheticDocFile(`jk1_addr_${ts}.pdf`);
    const docReg1V2 = createSyntheticDocFile(`jk1_reg_v2_${ts}.pdf`);
    const docReg2 = createSyntheticDocFile(`jk2_reg_${ts}.pdf`);

    // =========================================================================
    // JOURNEY 1 — New NGO Registration + Private Storage + Immediate Login
    // =========================================================================
    const ngo1Context = await browser.newContext();
    const ngo1Page = await ngo1Context.newPage();

    await ngo1Page.goto(`${NGO_PORTAL_URL}/register`);
    await expect(
      ngo1Page.locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
    ).toBeVisible({ timeout: 15000 });

    // Step 1: Legal Organization Info
    await ngo1Page
      .locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
      .fill(ngo1Name);
    await ngo1Page
      .locator('input[placeholder="e.g. Kolkata Relief Hub"]')
      .fill(ngo1Display);
    await ngo1Page
      .locator('input[placeholder="e.g. S/2L/12345 of 2021"]')
      .fill(ngo1RegNo);
    await ngo1Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    // Step 2: Address & Contact
    await expect(
      ngo1Page.getByRole('heading', { name: /Registered Address & Contact/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo1Page
      .locator('input[placeholder="contact@kolkatarelief.org"]')
      .fill(`office.${ts}@sundarbanrelief.org`);
    await ngo1Page
      .locator('input[placeholder="+91 98300 00000"]')
      .fill('+91 33 2248 9911');
    await ngo1Page
      .locator('input[placeholder="Premises No., Building Name, Street / Road"]')
      .fill('24 Diamond Harbour Road');
    await ngo1Page.locator('input[placeholder="700001"]').fill('700027');
    await ngo1Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    // Step 3: Operational Overview
    await expect(
      ngo1Page.getByRole('heading', { name: /Operational Overview/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo1Page
      .locator('textarea')
      .first()
      .fill('Coastal disaster resilience, clean water, and community healthcare.');
    await ngo1Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    // Step 4: Primary Representative + Initial Administrator Password
    await expect(
      ngo1Page.getByRole('heading', { name: /Primary Representative/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo1Page
      .locator('input[placeholder="e.g. Dr. Anirban Roy"]')
      .fill('Dr. Partha Chatterjee');
    await ngo1Page
      .locator('input[placeholder="e.g. General Secretary"]')
      .fill('General Secretary');
    await ngo1Page
      .locator('input[placeholder="anirban.roy@kolkatarelief.org"]')
      .fill(ngo1Email);
    await ngo1Page
      .locator('input[placeholder="+91 98300 12345"]')
      .fill('+91 98300 44556');
    const step4Passwords = ngo1Page.locator('input[type="password"]');
    await step4Passwords.nth(0).fill(ngo1Pass);
    await step4Passwords.nth(1).fill(ngo1Pass);
    await ngo1Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    // Step 5: Upload all 4 mandatory compliance documents to private storage
    await expect(ngo1Page.locator('#file-input-registration_certificate')).toBeAttached({
      timeout: 15000,
    });
    await ngo1Page.locator('#file-input-registration_certificate').setInputFiles(docReg1);
    await expect(ngo1Page.locator('text=1 of 4 Mandatory Attached')).toBeVisible({
      timeout: 15000,
    });
    await ngo1Page.locator('#file-input-pan_card').setInputFiles(docPan1);
    await expect(ngo1Page.locator('text=2 of 4 Mandatory Attached')).toBeVisible({
      timeout: 15000,
    });
    await ngo1Page.locator('#file-input-bylaws_trust_deed').setInputFiles(docBylaws1);
    await expect(ngo1Page.locator('text=3 of 4 Mandatory Attached')).toBeVisible({
      timeout: 15000,
    });
    await ngo1Page.locator('#file-input-address_proof').setInputFiles(docAddr1);
    await expect(ngo1Page.locator('text=4 of 4 Mandatory Attached')).toBeVisible({
      timeout: 15000,
    });
    await ngo1Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    // Step 6: Review & Submit (verify documents are NOT falsely labeled "Verified" pre-review)
    await expect(ngo1Page.locator('text=Uploaded').first()).toBeVisible({ timeout: 10000 });
    await ngo1Page.locator('input[type="checkbox"]').check();
    await ngo1Page.getByRole('button', { name: /Submit Application/i }).click();
    await expect(ngo1Page.getByRole('dialog')).toBeVisible({ timeout: 10000 });
    await ngo1Page
      .getByRole('dialog')
      .getByRole('button', { name: /Confirm.*Submit/i })
      .click();
    await expect(
      ngo1Page
        .locator('text=/Application.*(submitted successfully|successfully submitted)/i')
        .first()
    ).toBeVisible({ timeout: 20000 });

    // Verify DB persistence: 4 documents & 1 pending organization & 1 submitted application
    const ngo1AppId = queryDb(
      `SELECT id FROM organization_applications WHERE registration_number = '${ngo1RegNo}' LIMIT 1;`
    );
    const ngo1OrgId = queryDb(
      `SELECT organization_id FROM organization_applications WHERE id = '${ngo1AppId}';`
    );
    const ngo1DocCount = queryDb(
      `SELECT COUNT(*) FROM organization_documents WHERE application_id = '${ngo1AppId}';`
    );
    expect(ngo1AppId).toBeTruthy();
    expect(ngo1OrgId).toBeTruthy();
    expect(ngo1DocCount).toBe('4');

    // =========================================================================
    // JOURNEY 2 — Pending NGO Logout, Immediate Re-Login, Refresh Persistence
    // =========================================================================
    await ngo1Page.goto(`${NGO_PORTAL_URL}/applications`);
    await expect(ngo1Page.getByTestId('individual-ngo-dashboard')).toBeVisible({
      timeout: 15000,
    });
    await expect(ngo1Page.getByTestId('ngo-dashboard-display-status')).toHaveText('Submitted');
    await expect(ngo1Page.getByTestId('progress-docs-count')).toContainText(
      '4 of 4 required documents uploaded'
    );
    await expect(ngo1Page.getByTestId('pending-operational-lock-notice')).toBeVisible();

    // Log out cleanly
    await ngo1Page.getByRole('button', { name: /Sign Out/i }).click();
    await ngo1Page.waitForURL('**/login**', { timeout: 15000 });

    // Log back in with newly registered founder credentials
    await ngo1Page.locator('#login-email').fill(ngo1Email);
    await ngo1Page.locator('#login-password').fill(ngo1Pass);
    await ngo1Page.getByRole('button', { name: /Sign In/i }).click();
    await ngo1Page.waitForURL('**/applications**', { timeout: 15000 });

    // Refresh browser page and verify same pending NGO dashboard persists
    await ngo1Page.reload();
    await expect(ngo1Page.getByTestId('individual-ngo-dashboard')).toBeVisible({
      timeout: 15000,
    });
    await expect(ngo1Page.locator(`text=${ngo1Display}`).first()).toBeVisible();
    await expect(ngo1Page.getByTestId('ngo-dashboard-display-status')).toHaveText('Submitted');

    // Inspect real chronological timeline tab
    await ngo1Page.getByRole('button', { name: /Timeline/i }).click();
    await expect(ngo1Page.getByTestId('application-timeline')).toBeVisible();
    await expect(ngo1Page.locator('text=NGO Application Created')).toBeVisible();
    await expect(
      ngo1Page.locator('text=Application Submitted for Verification')
    ).toBeVisible();

    // =========================================================================
    // JOURNEY 3 & 7 & 8 (Pending part) — Second NGO, Simulated Storage Failure,
    // No False Completion, Safe Retry, Pending Operational Lock & Multi-NGO Isolation
    // =========================================================================
    const ngo2Context = await browser.newContext();
    const ngo2Page = await ngo2Context.newPage();

    await ngo2Page.goto(`${NGO_PORTAL_URL}/register`);
    await ngo2Page
      .locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
      .fill(ngo2Name);
    await ngo2Page
      .locator('input[placeholder="e.g. Kolkata Relief Hub"]')
      .fill(ngo2Display);
    await ngo2Page
      .locator('input[placeholder="e.g. S/2L/12345 of 2021"]')
      .fill(ngo2RegNo);
    await ngo2Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    await expect(
      ngo2Page.getByRole('heading', { name: /Registered Address & Contact/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo2Page
      .locator('input[placeholder="contact@kolkatarelief.org"]')
      .fill(`office.${ts}@howrahcare.org`);
    await ngo2Page
      .locator('input[placeholder="+91 98300 00000"]')
      .fill('+91 33 2660 8822');
    await ngo2Page
      .locator('input[placeholder="Premises No., Building Name, Street / Road"]')
      .fill('7 GT Road, Howrah');
    await ngo2Page.locator('input[placeholder="700001"]').fill('711101');
    await ngo2Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    await expect(
      ngo2Page.getByRole('heading', { name: /Operational Overview/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo2Page.locator('textarea').first().fill('Howrah maternal and child nutrition.');
    await ngo2Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    await expect(
      ngo2Page.getByRole('heading', { name: /Primary Representative/i })
    ).toBeVisible({ timeout: 10000 });
    await ngo2Page
      .locator('input[placeholder="e.g. Dr. Anirban Roy"]')
      .fill('Smt. Rituparna Roy');
    await ngo2Page
      .locator('input[placeholder="e.g. General Secretary"]')
      .fill('Managing Trustee');
    await ngo2Page
      .locator('input[placeholder="anirban.roy@kolkatarelief.org"]')
      .fill(ngo2Email);
    await ngo2Page
      .locator('input[placeholder="+91 98300 12345"]')
      .fill('+91 98300 77889');
    const ngo2Step4Passwords = ngo2Page.locator('input[type="password"]');
    await ngo2Step4Passwords.nth(0).fill(ngo2Pass);
    await ngo2Step4Passwords.nth(1).fill(ngo2Pass);
    await ngo2Page.getByRole('button', { name: /Next Step|Save & Continue/i }).click();

    await expect(ngo2Page.locator('#file-input-registration_certificate')).toBeAttached({
      timeout: 15000,
    });

    // Simulate private storage outage (503 DOCUMENT_STORAGE_UNAVAILABLE)
    let simulateOutage = true;
    await ngo2Page.route('**/api/v1/onboarding/applications/*/documents', async (route) => {
      if (simulateOutage && route.request().method() === 'POST') {
        await route.fulfill({
          status: 503,
          contentType: 'application/json',
          headers: { 'X-UniteCare-Error-Code': 'DOCUMENT_STORAGE_UNAVAILABLE' },
          body: JSON.stringify({
            detail:
              'Document storage service is temporarily unavailable. Please try again shortly.',
            error_code: 'DOCUMENT_STORAGE_UNAVAILABLE',
          }),
        });
      } else {
        await route.continue();
      }
    });

    await ngo2Page.locator('#file-input-registration_certificate').setInputFiles(docReg2);

    // Must show explicit error and Retry Upload, and MUST NOT claim document attached
    await expect(ngo2Page.getByRole('alert').first()).toContainText(
      /temporarily unavailable/i,
      { timeout: 10000 }
    );
    await expect(ngo2Page.locator('text=0 of 4 Mandatory Attached')).toBeVisible();
    await expect(ngo2Page.getByRole('button', { name: /Retry Upload/i })).toBeVisible();

    const ngo2AppId = queryDb(
      `SELECT id FROM organization_applications WHERE registration_number = '${ngo2RegNo}' LIMIT 1;`
    );
    const ngo2OrgId = queryDb(
      `SELECT organization_id FROM organization_applications WHERE id = '${ngo2AppId}';`
    );
    expect(
      queryDb(`SELECT COUNT(*) FROM organization_documents WHERE application_id = '${ngo2AppId}';`)
    ).toBe('0');

    // Recover storage & click Retry Upload -> succeeds cleanly!
    simulateOutage = false;
    await ngo2Page.getByRole('button', { name: /Retry Upload/i }).click();
    await expect(ngo2Page.locator('text=1 of 4 Mandatory Attached')).toBeVisible({
      timeout: 15000,
    });
    expect(
      queryDb(`SELECT COUNT(*) FROM organization_documents WHERE application_id = '${ngo2AppId}';`)
    ).toBe('1');

    // Journey 7 & 8: Cross-NGO isolation & pending NGO blocked from operational modules
    await ngo2Page.goto(`${NGO_PORTAL_URL}/applications`);
    await expect(ngo2Page.getByTestId('individual-ngo-dashboard')).toBeVisible({
      timeout: 15000,
    });
    await expect(ngo2Page.locator(`text=${ngo2Display}`).first()).toBeVisible();
    await expect(ngo2Page.locator(`text=${ngo1Display}`)).toHaveCount(0);

    // Pending NGO #2 blocked from /overview and /api/v1/organizations/me
    const ngo2OrgMe = await ngo2Page.request.get(`${NGO_PORTAL_URL}/api/v1/organizations/me`);
    expect(ngo2OrgMe.status()).toBe(403);
    await ngo2Page.goto(`${NGO_PORTAL_URL}/overview`);
    await ngo2Page.waitForURL('**/applications**', { timeout: 15000 });

    // Cross-NGO API isolation: NGO #2 cannot read NGO #1's dashboard, application, or documents
    const ngo1DocId = queryDb(
      `SELECT id FROM organization_documents WHERE application_id = '${ngo1AppId}' LIMIT 1;`
    );
    expect(
      (
        await ngo2Page.request.get(
          `${NGO_PORTAL_URL}/api/v1/organizations/${ngo1OrgId}/dashboard`
        )
      ).status()
    ).toBe(403);
    expect(
      (
        await ngo2Page.request.get(
          `${NGO_PORTAL_URL}/api/v1/onboarding/applications/${ngo1AppId}`
        )
      ).status()
    ).toBe(403);
    expect(
      (
        await ngo2Page.request.get(
          `${NGO_PORTAL_URL}/api/v1/onboarding/applications/${ngo1AppId}/documents/${ngo1DocId}/download`
        )
      ).status()
    ).toBe(403);

    // =========================================================================
    // JOURNEY 4 — Platform Admin Start Review + Correction Request + NGO Resubmit
    // =========================================================================
    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();

    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);

    await adminPage.goto(`${PLATFORM_ADMIN_URL}/login`);
    await adminPage.locator('input[type="email"]').fill(ADMIN_EMAIL);
    await adminPage.locator('input[type="password"]').fill(ADMIN_PASSWORD);
    await adminPage
      .getByRole('button', { name: /Authenticate with Credentials/i })
      .click();

    await adminPage.waitForURL('**/mfa?token=**', { timeout: 15000 });
    await adminPage
      .locator('input[maxlength="6"]')
      .fill(generateTotp(getAdminTotpSecret()));
    await adminPage.getByRole('button', { name: /Verify & Continue/i }).click();
    await adminPage.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 20000 });

    await adminPage.goto(`${PLATFORM_ADMIN_URL}/applications/${ngo1AppId}`);
    await expect(adminPage.locator(`text=${ngo1Name}`).first()).toBeVisible({ timeout: 15000 });

    // Start Review -> Under Review
    await adminPage.getByRole('button', { name: /Start Review/i }).click();
    await expect(adminPage.locator('text=Application marked as Under Review')).toBeVisible({
      timeout: 15000,
    });

    // NGO #1 sees "Under Review" on its dashboard
    await ngo1Page.reload();
    await expect(ngo1Page.getByTestId('ngo-dashboard-display-status')).toHaveText(
      'Under Review',
      { timeout: 15000 }
    );

    // Platform Admin requests itemized correction on registration_certificate
    await adminPage.getByRole('button', { name: /Request Corrections/i }).click();
    await adminPage
      .locator('textarea[placeholder*="Overview of corrections"]')
      .fill('Registration certificate seal was partially cropped.');
    await adminPage
      .locator('input[placeholder*="Specific instruction"]')
      .first()
      .fill('Upload full uncropped registration certificate PDF.');
    await adminPage.getByRole('button', { name: /Send Correction Request/i }).click();
    await expect(
      adminPage.locator('text=Correction request sent to applicant successfully')
    ).toBeVisible({ timeout: 15000 });

    // NGO #1 sees "Action Required", opens application detail, replaces doc safely, and resubmits
    await ngo1Page.reload();
    await expect(ngo1Page.getByTestId('ngo-dashboard-display-status')).toHaveText(
      'Action Required',
      { timeout: 15000 }
    );
    await ngo1Page.goto(`${NGO_PORTAL_URL}/applications/${ngo1AppId}`);
    await expect(
      ngo1Page.locator('text=Upload full uncropped registration certificate PDF.').first()
    ).toBeVisible({ timeout: 15000 });

    // Non-destructive replacement on registration_certificate
    const replaceInputs = ngo1Page.locator('input[type="file"]');
    await replaceInputs.first().setInputFiles(docReg1V2);
    await expect(
      ngo1Page.locator('text=/uploaded successfully as replacement/i')
    ).toBeVisible({ timeout: 15000 });

    // Resubmit (Revision #2)
    await ngo1Page.getByRole('button', { name: /Resubmit for Review/i }).click();
    await expect(ngo1Page.getByRole('dialog')).toBeVisible({ timeout: 10000 });
    await ngo1Page
      .getByRole('dialog')
      .locator('textarea')
      .fill('Uploaded uncropped full registration certificate scan.');
    await ngo1Page
      .getByRole('dialog')
      .getByRole('button', { name: /Confirm & Resubmit/i })
      .click();
    await expect(
      ngo1Page.locator('text=/successfully resubmitted for verification review/i')
    ).toBeVisible({ timeout: 15000 });

    await ngo1Page.goto(`${NGO_PORTAL_URL}/applications`);
    await expect(ngo1Page.getByTestId('ngo-dashboard-display-status')).toHaveText('Resubmitted', {
      timeout: 15000,
    });

    // =========================================================================
    // JOURNEY 5 & 6 & 8 (Verified part) — Platform Admin Approval, Transition
    // to Verified NGO Dashboard, Real Verification Date & Strictly Factual Achievements
    // =========================================================================
    await adminPage.reload();
    await expect(adminPage.getByRole('button', { name: /Approve Application/i })).toBeVisible({
      timeout: 15000,
    });
    const checkboxes = adminPage.locator('input[type="checkbox"]');
    const cbCount = await checkboxes.count();
    for (let i = 0; i < cbCount; i++) {
      if (!(await checkboxes.nth(i).isChecked())) {
        await checkboxes.nth(i).check();
      }
    }
    await adminPage.getByRole('button', { name: /Approve Application/i }).click();
    await adminPage
      .locator('textarea[placeholder*="All legal credentials"]')
      .fill('Revised registration certificate verified; approved for activation.');
    await adminPage.getByRole('button', { name: /Confirm & Approve/i }).click();
    await expect(adminPage.locator('text=/Application approved successfully/i').first()).toBeVisible({
      timeout: 15000,
    });

    // NGO #1 signs out & signs in -> automatically transitions to /overview Verified Dashboard!
    await ngo1Page.getByRole('button', { name: /Sign Out/i }).click();
    await ngo1Page.waitForURL('**/login**', { timeout: 15000 });
    await ngo1Page.locator('#login-email').fill(ngo1Email);
    await ngo1Page.locator('#login-password').fill(ngo1Pass);
    await ngo1Page.getByRole('button', { name: /Sign In/i }).click();
    await ngo1Page.waitForURL('**/overview**', { timeout: 15000 });

    // Refresh on /overview and verify Verified NGO Dashboard persists cleanly
    await ngo1Page.reload();
    await expect(ngo1Page.getByTestId('verified-org-badge')).toBeVisible({ timeout: 15000 });
    await expect(ngo1Page.getByTestId('verified-date-badge')).toBeVisible();
    await expect(ngo1Page.locator(`text=${ngo1Display}`).first()).toBeVisible();

    // Real persisted counts (NOT fake 4 or 2!)
    await expect(ngo1Page.getByTestId('metric-active-admins')).toHaveText('1');
    await expect(ngo1Page.getByTestId('metric-pending-invitations')).toHaveText('0');

    // Journey 6: Verified Achievements section removed from /overview; dedicated /achievements page accessible via sidebar!
    await expect(ngo1Page.getByTestId('overview-achievements-summary')).toHaveCount(0);
    await expect(ngo1Page.getByTestId('metric-profile-completion')).toHaveCount(0);
    await ngo1Page.getByTestId('sidebar-link-achievements').click();
    await ngo1Page.waitForURL('**/achievements**', { timeout: 15000 });
    await expect(ngo1Page.getByTestId('achievement-card-ngo_verified')).toBeVisible({ timeout: 15000 });
    await expect(
      ngo1Page.getByTestId('achievement-card-compliance_documentation_complete')
    ).toBeVisible();
    await expect(
      ngo1Page.getByTestId('achievement-card-headquarters_established')
    ).toBeVisible();
    // Unbacked achievements MUST NOT exist
    await expect(ngo1Page.getByTestId('achievement-card-regional_branch_expanded')).toHaveCount(0);
    await expect(ngo1Page.getByTestId('achievement-card-first_member_onboarded')).toHaveCount(0);
    await expect(
      ngo1Page.getByTestId('achievement-card-governance_team_established')
    ).toHaveCount(0);

    // Journey 8: Verified NGO can access permitted operational module (/branches) while NGO #2 still cannot access NGO #1
    await ngo1Page.goto(`${NGO_PORTAL_URL}/branches`);
    await expect(ngo1Page.locator('text=Headquarters').first()).toBeVisible({ timeout: 15000 });
    expect(
      (
        await ngo2Page.request.get(
          `${NGO_PORTAL_URL}/api/v1/organizations/${ngo1OrgId}/dashboard`
        )
      ).status()
    ).toBe(403);

    await ngo1Context.close();
    await ngo2Context.close();
    await adminContext.close();
  });
});
