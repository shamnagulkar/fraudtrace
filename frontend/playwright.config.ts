import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end test (make test-e2e). It NEVER touches the demo database: Playwright starts its own
 * backend (profile e2e: port 8081, database fraudtrace_test, wiped at start) and its own Vite
 * (port 5174) that forwards /api to it. Only the analytics service (8001, read-only) is shared, so
 * start it first (make start or make run-analytics). The demo services on 5173/8080 can keep running.
 */
export default defineConfig({
  testDir: 'e2e',
  timeout: 180_000,
  expect: { timeout: 30_000 },
  reporter: [['list']],
  use: { baseURL: 'http://localhost:5174', viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure', acceptDownloads: true },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: 'make -s -C .. run-backend-e2e',
      url: 'http://127.0.0.1:8081/api/auth/me',          // 401 = up
      reuseExistingServer: false,                         // always a fresh, empty test database
      timeout: 180_000,
      stdout: 'ignore',
    },
    {
      command: 'npx vite --port 5174 --strictPort --bypass-lock',     // runs next to the demo Vite on 5173
      url: 'http://localhost:5174',
      env: { FRAUDTRACE_BACKEND_URL: 'http://127.0.0.1:8081' },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
