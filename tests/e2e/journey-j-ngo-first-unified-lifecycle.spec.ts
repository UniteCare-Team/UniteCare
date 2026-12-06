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
  provisionApprovedNgo,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('Browser Journey J — Unified NGO-First Registration, Path A Membership & Path B Atomic Founder Lifecycle', () => {
  let activeNgo: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    resetTestAdminMfaState(ADMIN_EMAIL);
    activeNgo = await provisionApprovedNgo(request, 'journeyj');
  });

  test('executes Path A (join existing NGO, existing-email protection, admin approval & rejection), + Register a New NGO switch, Path B (atomic NGO + initial admin registration, pending isolation, Platform Admin MFA approval), and invitation decline', async ({
    browser,
  }) => {
    test.setTimeout(240000);
    clearTestRateLimits();

    const timestamp = Date.now();
    const memberFullName = 'Rohit Sharma';
    const memberEmail = `rohit.patha.${timestamp}@unitecare.test`;
    const memberPassword = 'MemberPass2026!';

    const rejectedMemberName = 'Kavita Das';
    const rejectedMemberEmail = `kavita.reject.${timestamp}@unitecare.test`;
    const rejectedMemberPassword = 'KavitaPass2026!';

    const founderFullName = 'Dr. Subir Chatterjee';
    const founderEmail = `subir.pathb.${timestamp}@nirmalbangla.org`;
    const founderPassword = 'FounderPass2026!';
    const newNgoLegalName = `Nirmal Bangla Health Mission ${timestamp}`;
    const newNgoDisplayName = `Nirmal Bangla ${timestamp}`;
    const newNgoRegNo = `WB-NBHM-${timestamp.toString().slice(-6)}`;

    // =========================================================================
    // PART 1: Path A — Apply to Join an Existing Verified NGO
    // =========================================================================
    const memberContext = await browser.newContext();
    const memberPage = await memberContext.newPage();

    await memberPage.goto(`${NGO_PORTAL_URL}/register`);
    await expect(
      memberPage.getByRole('heading', { name: /Join or Register an NGO/i })
    ).toBeVisible({ timeout: 15000 });

    // Switch to Option A: Apply to Join an Existing NGO
    await memberPage.getByTestId('mode-join-existing-ngo').click();
    await expect(memberPage.getByTestId('join-existing-ngo-panel')).toBeVisible();
    await expect(
      memberPage.locator('text=Which NGO are you applying under?')
    ).toBeVisible();

    // Wait for verified NGOs to load in the dropdown and select activeNgo
    const ngoSelect = memberPage.getByTestId('eligible-ngo-select');
    await expect(
      ngoSelect.locator(`option[value="${activeNgo.orgId}"]`)
    ).toHaveCount(1, { timeout: 15000 });
    await ngoSelect.selectOption(activeNgo.orgId);

    // Fill personal details & login credentials
    const joinPanel = memberPage.getByTestId('join-existing-ngo-panel');
    await joinPanel.locator('input[placeholder="e.g. Rohit Sharma"]').fill(memberFullName);
    await joinPanel.locator('select[aria-label="Requested Role in NGO"]').selectOption('branch_admin');
    await joinPanel.locator('input[type="email"]').fill(memberEmail);
    await joinPanel.locator('input[type="tel"]').fill('+91 98300 11223');
    const joinPasswords = joinPanel.locator('input[type="password"]');
    await joinPasswords.nth(0).fill(memberPassword);
    await joinPasswords.nth(1).fill(memberPassword);
    await joinPanel
      .locator('textarea')
      .fill('Experienced field coordinator applying for Branch Administrator.');

    await joinPanel
      .getByRole('button', { name: /Submit Application to Join NGO/i })
      .click();

    await expect(
      memberPage.getByTestId('membership-request-success-card')
    ).toBeVisible({ timeout: 15000 });
    await expect(
      memberPage.locator(`text=${activeNgo.orgName}`).first()
    ).toBeVisible();

    // Navigate to /applications and verify Path A membership request is listed as Pending
    await memberPage.goto(`${NGO_PORTAL_URL}/applications`);
    await expect(
      memberPage.getByTestId('my-membership-requests-section')
    ).toBeVisible({ timeout: 15000 });
    await expect(
      memberPage.locator('text=Pending NGO Admin Approval').first()
    ).toBeVisible();

    // Before NGO admin approval, operational workspace /overview is blocked
    const orgMeBefore = await memberPage.request.get(
      `${NGO_PORTAL_URL}/api/v1/organizations/me`
    );
    expect(orgMeBefore.status()).toBe(403);
    await memberPage.goto(`${NGO_PORTAL_URL}/overview`);
    await memberPage.waitForURL('**/applications', { timeout: 15000 });

    // Refinement #1: Unauthenticated attempt with existing email returns 409 and directs to sign-in
    await memberContext.clearCookies();
    await memberPage.goto(`${NGO_PORTAL_URL}/register?mode=join`);
    await expect(
      memberPage.getByTestId('eligible-ngo-select').locator(`option[value="${activeNgo.orgId}"]`)
    ).toHaveCount(1, { timeout: 15000 });
    await memberPage.getByTestId('eligible-ngo-select').selectOption(activeNgo.orgId);
    await joinPanel.locator('input[placeholder="e.g. Rohit Sharma"]').fill('Attempted Overwrite');
    await joinPanel.locator('input[type="email"]').fill(memberEmail);
    await joinPasswords.nth(0).fill('AttemptedNewPass999!');
    await joinPasswords.nth(1).fill('AttemptedNewPass999!');
    await joinPanel
      .getByRole('button', { name: /Submit Application to Join NGO/i })
      .click();

    await expect(
      joinPanel.locator('text=/An account with this email address already exists/i')
    ).toBeVisible({ timeout: 15000 });
    await expect(
      joinPanel.getByRole('link', { name: /Sign In with Existing Account/i })
    ).toBeVisible();

    // =========================================================================
    // PART 2: NGO Administrator Reviews & Approves Path A Membership Request
    // =========================================================================
    const ownerContext = await browser.newContext();
    const ownerPage = await ownerContext.newPage();

    await ownerPage.goto(`${NGO_PORTAL_URL}/login`);
    await ownerPage.locator('#login-email').fill(activeNgo.applicantEmail);
    await ownerPage.locator('#login-password').fill(activeNgo.applicantPassword);
    await ownerPage.getByRole('button', { name: /Sign In/i }).click();
    await ownerPage.waitForURL('**/overview', { timeout: 15000 });

    // Before approval: pending applicant must NOT appear in active /administrators directory
    await ownerPage.goto(`${NGO_PORTAL_URL}/administrators`);
    await expect(ownerPage.getByTestId('active-administrators-table')).toBeVisible({ timeout: 15000 });
    await expect(ownerPage.getByTestId('active-administrators-table').locator(`text=${memberFullName}`)).toHaveCount(0);

    // Navigate to dedicated /membership-requests page to review incoming requests
    await ownerPage.goto(`${NGO_PORTAL_URL}/membership-requests`);
    const requestsSection = ownerPage.getByTestId('membership-requests-section');
    await expect(requestsSection).toBeVisible({ timeout: 15000 });
    await expect(requestsSection.locator(`text=${memberFullName}`)).toBeVisible({
      timeout: 15000,
    });

    // Confirm role and approve Rohit Sharma's membership request
    await requestsSection
      .getByRole('button', { name: /Approve Request/i })
      .first()
      .click();
    await expect(
      ownerPage.locator(`text=/${memberFullName}/i`).first()
    ).toBeVisible({ timeout: 15000 });

    // After approval: verify Rohit Sharma appears in active /administrators directory
    await ownerPage.goto(`${NGO_PORTAL_URL}/administrators`);
    await expect(ownerPage.locator('table').locator(`text=${memberFullName}`)).toBeVisible({
      timeout: 15000,
    });

    // Rohit Sharma can now sign in and access /overview
    await memberPage.goto(`${NGO_PORTAL_URL}/login`);
    await memberPage.locator('#login-email').fill(memberEmail);
    await memberPage.locator('#login-password').fill(memberPassword);
    await memberPage.getByRole('button', { name: /Sign In/i }).click();
    await memberPage.waitForURL('**/overview', { timeout: 15000 });
    await expect(
      memberPage.getByTestId('ngo-overview-page')
    ).toBeVisible({ timeout: 15000 });
    await memberContext.close();

    // Also verify Path A rejection preserves applicant account while denying NGO access
    const rejectRes = await ownerPage.request.post(
      `${BACKEND_URL}/api/v1/onboarding/membership-requests`,
      {
        data: {
          organization_id: activeNgo.orgId,
          applicant_full_name: rejectedMemberName,
          applicant_email: rejectedMemberEmail,
          password: rejectedMemberPassword,
          requested_role: 'volunteer',
        },
        headers: {
          'Content-Type': 'application/json',
          Origin: 'http://localhost:3000',
        },
      }
    );
    expect(rejectRes.status()).toBe(201);

    await ownerPage.goto(`${NGO_PORTAL_URL}/membership-requests`);
    await expect(
      requestsSection.locator(`text=${rejectedMemberName}`)
    ).toBeVisible({ timeout: 15000 });
    await requestsSection
      .getByRole('button', { name: /^Reject$/i })
      .first()
      .click();
    const rejectModal = ownerPage.getByTestId('reject-membership-modal');
    await expect(rejectModal).toBeVisible({ timeout: 10000 });
    await rejectModal.locator('#reject-membership-reason').fill('No open volunteer positions in this cycle.');
    await rejectModal.getByTestId('confirm-reject-membership-btn').click();
    await expect(
      ownerPage.locator(`text=/Membership application rejected/i`)
    ).toBeVisible({ timeout: 15000 });

    // =========================================================================
    // PART 3: Option A -> "+ Register a New NGO" Switch & Atomic Path B Flow
    // =========================================================================
    clearTestRateLimits();
    const founderContext = await browser.newContext();
    const founderPage = await founderContext.newPage();

    await founderPage.goto(`${NGO_PORTAL_URL}/register?mode=join`);
    const founderJoinPanel = founderPage.getByTestId('join-existing-ngo-panel');
    await founderJoinPanel
      .locator('input[placeholder="e.g. Rohit Sharma"]')
      .fill(founderFullName);
    await founderJoinPanel.locator('input[type="email"]').fill(founderEmail);
    await founderJoinPanel.locator('input[type="tel"]').fill('+91 98300 99887');
    await founderJoinPanel.locator('input[type="password"]').nth(0).fill(founderPassword);
    await founderJoinPanel.locator('input[type="password"]').nth(1).fill(founderPassword);

    // Select "+ Register a New NGO" from the dropdown to switch to Path B while preserving entered fields
    await founderPage
      .getByTestId('eligible-ngo-select')
      .selectOption('__REGISTER_NEW_NGO__');

    // Now in Path B Step 1: Organization Information
    await expect(
      founderPage.locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
    ).toBeVisible({ timeout: 10000 });
    await founderPage
      .locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
      .fill(newNgoLegalName);
    await founderPage
      .locator('input[placeholder="e.g. Kolkata Relief Hub"]')
      .fill(newNgoDisplayName);
    await founderPage
      .locator('input[placeholder="e.g. S/2L/12345 of 2021"]')
      .fill(newNgoRegNo);

    // Step 2: Registered Address & Contact
    await founderPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      founderPage.getByRole('heading', { name: /Registered Address & Contact/i })
    ).toBeVisible({ timeout: 10000 });
    await founderPage
      .locator('input[placeholder="contact@kolkatarelief.org"]')
      .fill(`contact.${timestamp}@nirmalbangla.org`);
    await founderPage
      .locator('input[placeholder="+91 98300 00000"]')
      .fill('+91 33224 46688');
    await founderPage
      .locator('input[placeholder="Premises No., Building Name, Street / Road"]')
      .fill('45 Salt Lake Sector V');
    await founderPage.locator('input[placeholder="e.g. Kolkata"]').fill('Kolkata');
    await founderPage.locator('input[placeholder="700001"]').fill('700091');

    // Step 3: Operational Overview
    await founderPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      founderPage.getByRole('heading', { name: /Operational Overview/i })
    ).toBeVisible({ timeout: 10000 });

    // Step 4: Initial Administrator & Primary Representative (verify preserved fields from Option A!)
    await founderPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      founderPage.getByRole('heading', { name: /Primary Representative/i })
    ).toBeVisible({ timeout: 10000 });
    await expect(
      founderPage.locator('input[placeholder="e.g. Dr. Anirban Roy"]')
    ).toHaveValue(founderFullName);
    await expect(
      founderPage.locator('input[placeholder="anirban.roy@kolkatarelief.org"]')
    ).toHaveValue(founderEmail);

    // Step 5: Compliance Documents (triggers atomic registerNgo draft creation + session issuance)
    await founderPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      founderPage.getByRole('heading', { name: /Compliance Documents/i })
    ).toBeVisible({ timeout: 10000 });

    const docSlots = [
      'registration_certificate',
      'pan_card',
      'bylaws_trust_deed',
      'address_proof',
    ];
    for (const slot of docSlots) {
      const pdfFile = createSyntheticDocFile(`jj_${slot}_${timestamp}.pdf`);
      await founderPage.setInputFiles(`#file-input-${slot}`, pdfFile);
      await expect(founderPage.locator('text=Document "').first()).toBeVisible({
        timeout: 15000,
      });
    }
    await expect(founderPage.locator('text=4 of 4 Mandatory Attached')).toBeVisible({
      timeout: 10000,
    });

    // Step 6: Review & Submit
    await founderPage.getByRole('button', { name: /Next Step/i }).click();
    await expect(
      founderPage.getByRole('heading', { name: /Review & Submit/i })
    ).toBeVisible({ timeout: 10000 });
    await founderPage
      .locator('textarea')
      .fill('Path B atomic NGO & initial administrator registration.');
    await founderPage.locator('input[type="checkbox"]').check();
    await founderPage.getByRole('button', { name: /Submit Application/i }).click();
    await founderPage
      .getByRole('button', { name: /Confirm & Submit Application/i })
      .click();

    await expect(
      founderPage
        .locator('text=/Application.*(submitted successfully|successfully submitted)/i')
        .first()
    ).toBeVisible({ timeout: 15000 });

    // Verify PostgreSQL state: distinct NGO name vs. Initial Administrator full_name, pending status, and owner linkage
    const pathBRecord = queryDb(
      `SELECT o.id || '|' || o.name || '|' || o.status || '|' || u.full_name || '|' || (SELECT count(*) FROM organization_owners oo WHERE oo.organization_id = o.id AND oo.user_id = u.id) ` +
        `FROM organization_applications oa ` +
        `JOIN organizations o ON o.id = oa.organization_id ` +
        `JOIN users u ON u.id = oa.applicant_user_id ` +
        `WHERE oa.legal_name = '${newNgoLegalName}';`
    );
    const [newOrgId, dbOrgName, dbOrgStatus, dbFounderName, dbOwnerCount] =
      pathBRecord.split('|');
    expect(newOrgId).toBeTruthy();
    expect(dbOrgName).toBe(newNgoLegalName);
    expect(dbOrgStatus).toBe('pending');
    expect(dbFounderName).toBe(founderFullName);
    expect(dbOrgName).not.toBe(dbFounderName);
    expect(dbOwnerCount).toBe('1');

    // While pending, operational workspace /overview is blocked and redirects to /applications
    await founderPage.goto(`${NGO_PORTAL_URL}/overview`);
    await founderPage.waitForURL('**/applications', { timeout: 15000 });

    // Platform Admin approves the Path B NGO application with AAL2 MFA
    const newAppId = queryDb(
      `SELECT id FROM organization_applications WHERE legal_name = '${newNgoLegalName}';`
    );
    const adminContext = await browser.newContext();
    const adminPage = await adminContext.newPage();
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
    await adminPage.waitForURL(`${PLATFORM_ADMIN_URL}/admin/lifecycle/overview`, { timeout: 15000 });

    await adminPage.goto(`${PLATFORM_ADMIN_URL}/applications/${newAppId}`);
    await expect(adminPage.locator(`text=${newNgoLegalName}`).first()).toBeVisible({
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
      .locator('textarea.form-textarea')
      .fill('Approved Path B organization and initial administrator.');
    await adminPage.getByRole('button', { name: /Confirm & Approve/i }).click();
    await expect(
      adminPage.locator('text=Application approved successfully!')
    ).toBeVisible({ timeout: 15000 });
    await adminContext.close();

    // Now the Path B Initial Administrator can immediately access /overview!
    await founderPage.goto(`${NGO_PORTAL_URL}/overview`);
    await founderPage.waitForURL('**/overview', { timeout: 15000 });
    await expect(
      founderPage.getByTestId('ngo-overview-page')
    ).toBeVisible({ timeout: 15000 });

    // =========================================================================
    // PART 4: Invitation with Prospective Member Name & Recipient Decline Flow
    // =========================================================================
    const declineEmail = `sohini.decline.${timestamp}@unitecare.test`;
    const declineName = 'Sohini Mukherjee';

    // The invitation action is available in the Administrators workspace.
    await ownerPage.goto(`${NGO_PORTAL_URL}/administrators`);
    const administratorsPage = ownerPage.getByTestId('administrators-page');
    await expect(administratorsPage).toBeVisible({ timeout: 15000 });
    await administratorsPage.getByRole('button', { name: /Invite Administrator/i }).click();
    await ownerPage
      .locator('input[placeholder="e.g. Rohit Sharma"]')
      .fill(declineName);
    await ownerPage
      .locator('input[placeholder="name@organization.org"]')
      .fill(declineEmail);

    const inviteRespPromise = ownerPage.waitForResponse(
      (resp) =>
        resp.url().includes('/invitations') && resp.request().method() === 'POST'
    );
    await ownerPage
      .getByRole('button', { name: /Continue to Confirmation/i })
      .click();
    await ownerPage
      .getByRole('button', { name: /Send Secure Invitation/i })
      .click();
    const inviteResp = await inviteRespPromise;
    expect(inviteResp.ok()).toBeTruthy();
    const inviteJson = await inviteResp.json();
    const declineToken = inviteJson.debug_raw_token;
    expect(declineToken).toBeTruthy();

    const declineContext = await browser.newContext();
    const declinePage = await declineContext.newPage();
    await declinePage.goto(
      `${NGO_PORTAL_URL}/invitation/accept?token=${encodeURIComponent(declineToken)}`
    );
    await expect(declinePage.locator(`text=${declineName}`)).toBeVisible({
      timeout: 15000,
    });
    await declinePage
      .getByRole('button', { name: /Decline \/ Reject Invitation/i })
      .click();
    await expect(
      declinePage.getByRole('heading', { name: /Invitation Declined/i })
    ).toBeVisible({ timeout: 15000 });

    const declinedStatus = queryDb(
      `SELECT status FROM organization_admin_invitations WHERE recipient_email = '${declineEmail}';`
    );
    expect(declinedStatus).toBe('rejected');

    await declineContext.close();
    await founderContext.close();
    await ownerContext.close();
  });
});
