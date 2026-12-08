import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end smoke test against the REAL stack: analytics (8001), backend (8080) and this frontend
 * (5173). Start the first two yourself (make run-analytics, make run-backend); Vite is started
 * here if it is not already running. Run with: make test-e2e
 */
export default defineConfig({
  testDir: 'e2e',
  timeout: 120_000,
  expect: { timeout: 30_000 },
  reporter: [['list']],
  use: { baseURL: 'http://localhost:5173', viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
  webServer: { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true, timeout: 60_000 },
})
