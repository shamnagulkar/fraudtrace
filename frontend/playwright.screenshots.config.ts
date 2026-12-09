import { defineConfig, devices } from '@playwright/test'

/**
 * `make screenshots` (M12): clean 1440×900 screenshots of every main screen for the final report and
 * slides, plus one sample PDF report, written to results/screenshots/. Unlike the e2e test this runs
 * against the DEMO stack (make start: 5173 → 8080 → 8001) and its seeded cases, so it adds trace runs,
 * notes, a decision, a message and reports to the demo database: run `make demo-reset` afterwards.
 */
export default defineConfig({
  testDir: 'screenshots',
  timeout: 300_000,
  expect: { timeout: 30_000 },
  reporter: [['list']],
  use: { baseURL: 'http://localhost:5173', acceptDownloads: true },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 } }],
})
