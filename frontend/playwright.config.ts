import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))

/**
 * MAINTAIN AI end-to-end tests (Stage 4, T09).
 *
 * Runs the REAL FastAPI backend (dedicated temporary SQLite database
 * data/runtime/e2e_t09.db — never the developer's runtime database) and the
 * REAL Vite dev server, then drives the application in chromium.
 *
 * The backend webServer command clears the temporary DB first so assertions
 * about persisted records are deterministic.
 */
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60000,
  expect: { timeout: 10000 },
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
  ],
  webServer: [
    {
      command: 'bash -c "rm -f ../data/runtime/e2e_t09.db && cd .. && python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000"',
      url: 'http://127.0.0.1:8000/api/health',
      reuseExistingServer: false,
      timeout: 90000,
      cwd: here,
      env: {
        DB_PATH: 'data/runtime/e2e_t09.db',
        APP_HOST: '127.0.0.1',
        APP_PORT: '8000',
      },
    },
    {
      command: 'npm run dev',
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: false,
      timeout: 60000,
      cwd: here,
    },
  ],
})
