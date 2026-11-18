import fs from 'node:fs';
import { defineConfig, devices } from '@playwright/test';

const chromeDepsPath = '/home/dev4/.local/lib/chrome-deps/usr/lib/x86_64-linux-gnu';
const existingLd = process.env.LD_LIBRARY_PATH || '';
const ldLibraryPath =
  fs.existsSync(chromeDepsPath) && !existingLd.includes(chromeDepsPath)
    ? `${chromeDepsPath}:${existingLd}`
    : existingLd;

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 60000,
  expect: {
    timeout: 10000,
  },
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1, // Sequential deterministic execution
  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report', open: 'never' }],
    ['json', { outputFile: 'playwright-report/results.json' }],
  ],
  use: {
    headless: true,
    trace: 'on',
    screenshot: 'on',
    video: 'on',
    launchOptions: {
      env: {
        ...process.env,
        LD_LIBRARY_PATH: ldLibraryPath,
      },
    },
  },
  projects: [
    {
      name: 'chromium-desktop',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1280, height: 800 },
      },
    },
    {
      name: 'chromium-mobile',
      use: {
        ...devices['Pixel 5'],
      },
      testMatch: /journey-h-reliability-ux\.spec\.ts/,
    },
  ],
});
