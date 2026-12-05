import { defineConfig } from '@playwright/test';
const baseURL = `http://127.0.0.1:${process.env.PORT || 4173}`;
export default defineConfig({
  testDir: './tests',
  workers: 1,
  reporter: 'list',
  use: {
    baseURL,
    channel: process.env.PLAYWRIGHT_CHANNEL || 'msedge',
    viewport: { width: 1440, height: 1000 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure'
  },
  webServer: { command: 'node server.mjs', url: baseURL, reuseExistingServer: !process.env.CI },
  timeout: 30000
});
