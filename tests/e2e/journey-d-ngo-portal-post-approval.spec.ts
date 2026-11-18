import { test, expect } from '@playwright/test';
import {
  NGO_PORTAL_URL,
  provisionApprovedNgo,
  queryDb,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('WP6 Journey D: Approved NGO Portal Post-Approval Operations', () => {
  let fixture: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    queryDb('TRUNCATE auth_rate_limit_buckets;');
    fixture = await provisionApprovedNgo(request, 'journeyd');
  });

  test('should authenticate as approved NGO owner, view dashboard, provision secondary branch, and inspect branch details', async ({
    page,
  }) => {
    test.setTimeout(60000);

    // 1. Log in to NGO Portal
    await page.goto(`${NGO_PORTAL_URL}/login`);
    await page.locator('input[type="email"]').fill(fixture.applicantEmail);
    await page.locator('input[type="password"]').fill(fixture.applicantPassword);
    await page.locator('button[type="submit"]').click();

    // 2. Wait for successful login redirect to Applications
    await page.waitForURL('**/applications', { timeout: 15000 });

    // 3. Navigate to Dashboard Overview via sidebar
    await page.locator('nav >> text=Overview').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/`, { timeout: 15000 });
    await expect(page.getByRole('heading', { name: /Organization Overview & Governance/i })).toBeVisible({
      timeout: 15000,
    });
    await expect(page.locator(`text=${fixture.orgName}`).first()).toBeVisible();

    // Verify key metric cards in dashboard
    await expect(page.locator('main').locator('text=Branch Directory')).toBeVisible();
    await expect(page.locator('main').locator('text=Organization Profile')).toBeVisible();
    await expect(page.locator('main').locator('text=Active Administrators')).toBeVisible();

    // 3. Navigate to Branch Directory
    await page.getByRole('link', { name: /Manage Branches/i }).click();
    await page.waitForURL(`${NGO_PORTAL_URL}/branches`, { timeout: 15000 });
    await expect(page.getByRole('heading', { name: /Branch Directory/i })).toBeVisible();

    // Verify default HQ branch exists
    await expect(page.locator('text=Headquarters').first()).toBeVisible({ timeout: 10000 });

    // 4. Open "Add New Branch" modal
    await page.getByRole('button', { name: /Add New Branch/i }).click();
    await expect(page.locator('text=Create New Operational Branch')).toBeVisible();

    // 5. Fill branch registration form
    await page.locator('input[placeholder="e.g. Kolkata Regional Office"]').fill('North Kolkata Relief Depot');
    await page.locator('input[placeholder="e.g. BR-KOL-01"]').fill('DEPOT-01');
    await page.locator('input[placeholder="branch@organization.org"]').fill('kolkata.depot@unitecare.test');
    await page.locator('input[placeholder="+919876543210"]').fill('+919830099999');
    await page.locator('input[placeholder="Street address or building"]').fill('45 Bidhan Sarani');
    await page.locator('input[placeholder="City"]').fill('Kolkata');
    await page.locator('input[placeholder="State / Province"]').fill('West Bengal');
    await page.locator('input[placeholder="IN"]').fill('IN');

    // 6. Submit branch form
    await page.getByRole('button', { name: /Save Branch/i }).click();

    // 7. Verify modal closes and new branch is listed
    await expect(page.locator('text=Create New Operational Branch')).not.toBeVisible({ timeout: 15000 });
    await expect(page.locator('main').locator('text=North Kolkata Relief Depot').first()).toBeVisible({ timeout: 15000 });
    await expect(page.locator('main').locator('text=DEPOT-01').first()).toBeVisible();

    // 8. Open branch detail page
    await page.locator('main').locator('text=North Kolkata Relief Depot').first().click();
    await page.waitForURL(/\/branches\/[a-f0-9-]+/, { timeout: 15000 });
    await expect(page.locator('main').locator('text=North Kolkata Relief Depot').first()).toBeVisible();
    await expect(page.locator('main').locator('text=DEPOT-01').first()).toBeVisible();
    await expect(page.locator('main').locator('text=45 Bidhan Sarani').first()).toBeVisible();
    await expect(page.locator('main').locator('text=Kolkata').first()).toBeVisible();

    // 9. Direct PostgreSQL Database Assertions
    const dbBranchCount = queryDb(
      `SELECT count(*) FROM organization_branches WHERE organization_id = '${fixture.orgId}' AND branch_code = 'DEPOT-01';`
    );
    expect(parseInt(dbBranchCount, 10)).toBe(1);

    const dbBranchStatus = queryDb(
      `SELECT operational_status FROM organization_branches WHERE organization_id = '${fixture.orgId}' AND branch_code = 'DEPOT-01';`
    );
    expect(dbBranchStatus).toBe('active');
  });
});
