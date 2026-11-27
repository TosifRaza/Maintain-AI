import { defineConfig, devices } from '@playwright/test'

/**
 * MAINTAIN AI end-to-end tests (Stage 4, T09).
 *
 * Runs the REAL FastAPI backend (dedicated temporary SQLite database) and
 * the REAL Vite dev server, then drives the production-like application in
 * chromium. Both servers are managed by Playwright's webServer option.
 *
 * The backend uses DB_PATH=data/runtime/e2e_t09.db so browser tests never
 * touch the developer's runtime database.
 */
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45000,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: 'npm run dev',
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: false,
      timeout: 60000,
      cwd: __dirname,
    },
  ],
})
