import { defineConfig, devices } from '@playwright/test';

// Browser tests against the built app served by e2e/stub_backend.py
// (real API, auth and database; canned AI answers).
//   npm run build && npm run e2e
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  retries: process.env['CI'] ? 1 : 0,
  reporter: process.env['CI'] ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://127.0.0.1:4300',
    trace: 'off',
    // set PW_CHROMIUM to use an already installed Chromium instead of `playwright install`
    launchOptions: process.env['PW_CHROMIUM'] ? { executablePath: process.env['PW_CHROMIUM'] } : {},
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1360, height: 900 } } },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: {
    command: 'python3 e2e/stub_backend.py',
    url: 'http://127.0.0.1:4300/api/health',
    reuseExistingServer: !process.env['CI'],
    timeout: 60_000,
  },
});
