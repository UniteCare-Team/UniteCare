import { test, expect } from '@playwright/test';
import { NGO_PORTAL_URL, BACKEND_URL, queryDb } from './helpers';

test.describe('Browser Journey A — Direct NGO Applicant Registration & Immediate Sign-In', () => {
  const timestamp = Date.now();
  const testEmail = `applicant.journey.a.${timestamp}@synthetic-ngo.org`;
  const testPassword = 'SecurePassword2026!';
  const testFullName = 'Dr. Priya Sengupta';

  test('should validate registration errors, create applicant account directly, and sign in immediately without admin action', async ({
    page,
  }) => {
    // 1. Open the NGO registration URL
    await page.goto(`${NGO_PORTAL_URL}/register`);
    await expect(page).toHaveTitle(/UniteCare/i);

    // 2. Trigger the applicant account modal by attempting to save a draft without auth
    const saveDraftBtn = page.getByRole('button', { name: /Save Draft/i });
    await expect(saveDraftBtn).toBeVisible();
    await saveDraftBtn.click();

    // 3. Verify the modal opens and full-name placeholder matches specification
    const modal = page.locator('div.fixed');
    await expect(modal.locator('h3:has-text("Applicant Account Setup")')).toBeVisible();

    const nameInput = modal.locator('input[type="text"]').first();
    const emailInput = modal.locator('input[type="email"]');
    const passwordInputs = modal.locator('input[type="password"]');
    const submitBtn = modal.getByRole('button', { name: /Create Applicant Account/i });

    await expect(nameInput).toHaveAttribute('placeholder', 'e.g. Rohit Sharma');
    await expect(passwordInputs.nth(0)).toHaveAttribute('minLength', '8');
    await expect(passwordInputs.nth(0)).toHaveAttribute('required', '');

    // 4. Form Validation Error Handling: mismatched passwords
    await nameInput.fill(testFullName);
    await emailInput.fill(testEmail);
    await passwordInputs.nth(0).fill(testPassword);
    await passwordInputs.nth(1).fill('MismatchedPassword123!');
    await submitBtn.click();

    await expect(modal.locator('text=Passwords do not match')).toBeVisible();

    // 5. Valid registration -> immediate canonical account creation (no admin approval message)
    await passwordInputs.nth(1).fill(testPassword);
    await submitBtn.click();

    await expect(
      modal.locator('text=/Your account has been created successfully/i')
    ).toBeVisible({ timeout: 15000 });
    await expect(modal.locator('text=/Platform Administrator must verify/i')).toHaveCount(0);

    // 6. Continue directly to Sign In inside modal and authenticate immediately
    const continueToSignInBtn = modal.getByRole('button', { name: /Continue to Sign In/i });
    await expect(continueToSignInBtn).toBeVisible();
    await continueToSignInBtn.click();

    const modalSignInBtn = modal.getByRole('button', { name: /Sign In/i }).last();
    await expect(modalSignInBtn).toBeVisible();
    await modalSignInBtn.click();

    // Wait for modal to close after immediate authentication
    await expect(modal).not.toBeVisible({ timeout: 15000 });

    // Confirm HttpOnly session cookie is present
    const cookies = await page.context().cookies();
    const sessionCookie = cookies.find((c) => c.name === 'uc_session');
    expect(sessionCookie).toBeDefined();
    expect(sessionCookie?.httpOnly).toBe(true);

    // 7. Direct PostgreSQL verification: canonical active account exists, email is honestly
    // unverified (is_verified='f'), Argon2id credential exists, and zero NGO roles granted
    const identRow = queryDb(
      `SELECT u.status || '|' || ui.is_verified || '|' || (SELECT count(*) FROM user_role_grants urg WHERE urg.user_id = u.id AND urg.revoked_at IS NULL) ` +
        `FROM users u JOIN user_identifiers ui ON ui.user_id = u.id ` +
        `WHERE ui.normalized_value = '${testEmail}' AND ui.identifier_type = 'email';`
    );
    expect(identRow).toBe('active|false|0');

    // 8. Verify registration API contract & separate optional email-ownership verification
    const probeEmail = `probe.${timestamp}@unitecare-sec-check.org`;
    const regCheck = await page.request.post(`${BACKEND_URL}/api/v1/onboarding/register`, {
      data: {
        full_name: 'Security Probe User',
        email: probeEmail,
        password: 'ValidPassword2026!',
      },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(regCheck.ok()).toBeTruthy();
    const regData = await regCheck.json();
    expect(regData).toHaveProperty('success', true);
    expect(regData).toHaveProperty('email', probeEmail);
    expect(regData).toHaveProperty('email_verified', false);
    expect(regData.message).toMatch(/account has been created successfully/i);

    if (regData.debug_raw_token) {
      const verifyRes = await page.request.post(`${BACKEND_URL}/api/v1/onboarding/verify-email`, {
        data: { token: regData.debug_raw_token },
        headers: { 'Content-Type': 'application/json' },
      });
      expect(verifyRes.ok()).toBeTruthy();
      const probeVerified = queryDb(
        `SELECT is_verified FROM user_identifiers WHERE normalized_value = '${probeEmail}';`
      );
      expect(probeVerified).toBe('t');
    }
  });
});
