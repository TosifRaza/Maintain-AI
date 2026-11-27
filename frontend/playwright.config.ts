import { defineConfig, devices } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))

/**
 * MAINTAIN AI end-to-end tests (Stage 4 T09 + Stage 5 T09 extension/a11y).
 *
 * Runs the REAL FastAPI backend (dedicated temporary SQLite database
 * data/runtime/e2e_t09.db — never the developer's runtime database) and the
 * REAL Vite dev server, then drives the application in chromium.
 *
 * Stage 5 portability fix: the backend webServer command is a portable
 * Node.js script (tests/e2e_backend_server.mjs) — no Bash-specific syntax —
 * so the suite runs unchanged on Windows, macOS and Linux. The script clears
 * the temporary DB first so assertions about persisted records are
 * deterministic.
 *
 * OS tested: Linux x86_64 (see MAINTAIN_AI_Stage5_Completion_Report.md).
 * Windows/macOS portability is implemented (no POSIX-only commands) but only
 * documented, not claimed as tested.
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
      // Portable Node.js launcher: clears the temp DB, spawns uvicorn.
      command: 'node tests/e2e_backend_server.mjs',
      url: 'http://127.0.0.1:8000/api/health',
      reuseExistingServer: false,
      timeout: 90000,
      cwd: here,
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
