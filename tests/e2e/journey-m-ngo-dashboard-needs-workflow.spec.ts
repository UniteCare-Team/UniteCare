import { test, expect } from '@playwright/test';
import {
  BACKEND_URL,
  NGO_PORTAL_URL,
  clearTestRateLimits,
  extractCookieMap,
  provisionApprovedNgo,
  type ApprovedNgoFixture,
} from './helpers';

test.describe('Journey M: NGO Dashboard Overview, Need Pool & My Active Needs Workflow', () => {
  let ngo1: ApprovedNgoFixture;
  let ngo2: ApprovedNgoFixture;

  test.beforeAll(async ({ request }) => {
    clearTestRateLimits();
    ngo1 = await provisionApprovedNgo(request, 'needs1');
    ngo2 = await provisionApprovedNgo(request, 'needs2');
  });

  test('Dashboard shows real counts without removed sections; Need Pool -> Request -> Approve -> My Active Needs lifecycle works end-to-end', async ({
    page,
    request,
  }) => {
    test.setTimeout(90000);

    // 1. NGO #1 publishes a community need via backend API
    const ngo1Login = await request.post(`${BACKEND_URL}/api/v1/auth/login`, {
      data: { email: ngo1.applicantEmail, password: ngo1.applicantPassword },
      headers: { 'Content-Type': 'application/json' },
    });
    expect(ngo1Login.ok()).toBeTruthy();
    const ngo1Cookies = extractCookieMap(ngo1Login.headersArray());
    const ngo1Headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Cookie: ngo1Cookies.cookieHeader,
      Origin: NGO_PORTAL_URL,
    };
    if (ngo1Cookies.csrfToken) ngo1Headers['X-CSRF-Token'] = ngo1Cookies.csrfToken;

    const needTitle = `Emergency Drinking Water Ward 9 (${Date.now()})`;
    const createNeedRes = await request.post(`${BACKEND_URL}/api/v1/needs`, {
      headers: ngo1Headers,
      data: {
        title: needTitle,
        description: 'Relief shelter requires clean drinking water and ORS packets.',
        category: 'disaster_relief',
        urgency: 'critical',
        locality: 'Ward 9',
        city: 'Kolkata',
        state_province: 'West Bengal',
        required_resources: [{ name: 'Drinking Water', quantity: 400, unit: 'liters' }],
        disclose_source: true,
        timeframe_label: 'Within 24 hours',
      },
    });
    expect(createNeedRes.status()).toBe(201);
    const createdNeed = await createNeedRes.json();

    // 2. NGO #2 logs in via browser and lands on /overview
    await page.goto(`${NGO_PORTAL_URL}/login`);
    await page.locator('#login-email').fill(ngo2.applicantEmail);
    await page.locator('#login-password').fill(ngo2.applicantPassword);
    await page.locator('button[type="submit"]').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/overview`, { timeout: 15000 });

    // Verify compact operational dashboard sections and absence of removed sections
    await expect(page.getByTestId('ngo-overview-page')).toBeVisible({ timeout: 15000 });
    await expect(page.getByTestId('dashboard-org-summary')).toBeVisible();
    await expect(page.getByTestId('dashboard-needs-summary')).toBeVisible();
    await expect(page.getByTestId('dashboard-quick-actions')).toBeVisible();
    await expect(page.getByTestId('metric-profile-completion')).toHaveCount(0);
    await expect(page.getByTestId('overview-achievements-summary')).toHaveCount(0);
    await expect(page.getByText('Permitted Operational Modules')).toHaveCount(0);

    // 3. Open Need Pool via sidebar navigation
    await page.getByTestId('sidebar-link-need-pool').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/needs/pool`, { timeout: 15000 });
    await expect(page.getByTestId(`need-pool-card-${createdNeed.id}`)).toBeVisible({
      timeout: 15000,
    });

    // Request collaboration -> must show Requested (Pending Approval), NOT auto-approved
    await page.getByTestId(`request-collab-btn-${createdNeed.id}`).click();
    await expect(page.getByTestId('request-collaboration-modal')).toBeVisible();
    await page
      .locator('#proposed-contribution')
      .fill('Delivering 200 liters of clean bottled water from Kolkata HQ.');
    await page.getByTestId('confirm-request-collab-btn').click();

    await expect(page.getByTestId(`my-collab-status-${createdNeed.id}`)).toContainText(
      /Requested \(Pending Approval\)/i,
      { timeout: 15000 }
    );

    // 4. Visit My Active Needs -> pending request must NOT appear as an active commitment
    await page.getByTestId('sidebar-link-active-needs').click();
    await page.waitForURL(`${NGO_PORTAL_URL}/needs/active`, { timeout: 15000 });
    await expect(page.getByTestId('active-needs-empty')).toBeVisible({ timeout: 15000 });

    // 5. NGO #1 (submitting org) approves NGO #2's collaboration request
    const detailAsNgo1 = await request.get(`${BACKEND_URL}/api/v1/needs/${createdNeed.id}`, {
      headers: ngo1Headers,
    });
    expect(detailAsNgo1.ok()).toBeTruthy();
    const detailJson = await detailAsNgo1.json();
    const collabReq = detailJson.incoming_collaboration_requests.find(
      (c: { organization_id: string }) => c.organization_id === ngo2.orgId
    );
    expect(collabReq).toBeTruthy();

    const approveRes = await request.post(
      `${BACKEND_URL}/api/v1/needs/${createdNeed.id}/collaborations/${collabReq.id}/review`,
      {
        headers: ngo1Headers,
        data: { decision: 'approve', decision_reason: 'Coordinated water relief.' },
      }
    );
    expect(approveRes.ok()).toBeTruthy();

    // 6. NGO #2 refreshes My Active Needs -> sees accepted commitment & starts work
    await page.reload();
    await expect(page.getByTestId(`active-need-card-${collabReq.id}`)).toBeVisible({
      timeout: 15000,
    });
    await expect(page.getByTestId(`overall-need-status-${collabReq.id}`)).toHaveText(
      'Partially Committed'
    );
    await expect(page.getByTestId(`ngo-contribution-status-${collabReq.id}`)).toHaveText(
      'Accepted'
    );

    await page.getByTestId(`start-work-btn-${collabReq.id}`).click();
    await expect(page.getByTestId(`ngo-contribution-status-${collabReq.id}`)).toHaveText(
      'In Progress',
      { timeout: 15000 }
    );
  });
});
