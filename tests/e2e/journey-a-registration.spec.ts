import { test, expect } from '@playwright/test';
import { NGO_PORTAL_URL } from './helpers';

test.describe('Browser Journey A — Unified NGO Registration Entry', () => {
  test('offers both organization-first registration paths and existing-user sign-in', async ({
    page,
  }) => {
    await page.goto(`${NGO_PORTAL_URL}/register`);
    await expect(page).toHaveTitle(/UniteCare/i);

    await expect(
      page.getByRole('heading', { name: /Join or Register an NGO/i })
    ).toBeVisible();

    // Path A: apply to join an existing verified NGO.
    const joinMode = page.getByTestId('mode-join-existing-ngo');
    await expect(joinMode).toBeVisible();
    await joinMode.click();
    await expect(page.getByTestId('join-existing-ngo-panel')).toBeVisible();
    await expect(page.getByTestId('eligible-ngo-select')).toBeVisible();
    await expect(
      page.locator('text=Which NGO are you applying under?')
    ).toBeVisible();

    // Path B: switch to first-time NGO registration from the unified entry.
    await page.getByTestId('eligible-ngo-select').selectOption('__REGISTER_NEW_NGO__');
    await expect(
      page.locator('input[placeholder="e.g. Kolkata Humanitarian Relief Society"]')
    ).toBeVisible();

    // Existing users retain a clear sign-in route.
    await expect(
      page.getByRole('link', { name: /Sign In/i }).first()
    ).toBeVisible();
  });
});
