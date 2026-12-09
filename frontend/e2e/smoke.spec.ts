import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

/**
 * Full investigator flow (M9) on the e2e stack (fraudtrace_test database, see playwright.config.ts):
 * login -> new case -> open it from the queue -> run trace -> sensitivity -> open a pattern -> note ->
 * decision -> report -> PDF download -> admin sees every step in the audit log.
 *
 * The reported payment is transaction 1470332 (the source of demo case FT-2026-0037): the dataset is
 * fixed, and with the default parameters its trace has fan-out and rapid pass-through patterns.
 */
const SOURCE = { tx: 1470332, bank: '00908', account: '800611FA0' }

/** A seeded user's password from the project's .env (never printed). */
function password(user: string): string {
  const key = `SEED_${user.toUpperCase()}_PASSWORD=`
  const line = readFileSync(new URL('../../.env', import.meta.url), 'utf8').split('\n').find((l) => l.startsWith(key))
  if (!line) throw new Error(`${key} missing in .env`)
  return line.slice(key.length).trim()
}

async function login(page: Page, user: string) {
  await page.goto('/login')
  await page.getByLabel('Username').fill(user)
  await page.getByLabel('Password').fill(password(user))
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /Case queue/ })).toBeVisible()
}

test.beforeAll(async ({ request }) => {
  const r = await request.get('http://127.0.0.1:8001/health').catch(() => null)
  if (!r) throw new Error('The analytics service is not running: start it first (make start or make run-analytics).')
})

test('full flow: case → trace → sensitivity → pattern → note → decision → report → PDF → audit log', async ({ page }) => {
  const stamp = Date.now()
  await login(page, 'inv1')
  await expect(page.getByText('No cases yet.', { exact: false })).toBeVisible()      // the test database starts empty

  // New case from a transaction search
  await page.getByRole('navigation').getByRole('link', { name: 'New case' }).click()
  await page.getByLabel('Bank').fill(SOURCE.bank)
  await page.getByLabel('Account').fill(SOURCE.account)
  await page.getByRole('button', { name: 'Search' }).click()
  await page.getByRole('button', { name: `Select transaction ${SOURCE.tx}` }).click()
  await page.getByLabel('Complaint summary').fill(`E2E complaint ${stamp}`)
  await page.getByRole('button', { name: 'Create case' }).click()
  const caseRef = (await page.getByRole('heading', { name: /^FT-\d{4}-\d{4}$/ }).textContent())!

  // Open it from the queue
  await page.getByRole('navigation').getByRole('link', { name: 'Case queue' }).click()
  await page.getByRole('link', { name: caseRef }).click()
  await expect(page.getByRole('heading', { name: caseRef })).toBeVisible()

  // Run a trace: graph, money box, conservation
  await page.getByRole('button', { name: 'Run trace' }).click()
  const graph = page.getByTestId('trace-graph')
  await expect(graph).toHaveAttribute('data-node-count', /^[1-9]\d*$/)
  await expect(graph.locator('canvas').first()).toBeVisible()
  await expect(page.getByRole('region', { name: 'Where the money is now' })).toBeVisible()
  await expect(page.getByText('PASS', { exact: true })).toBeVisible()

  // Sensitivity: three methods and a range
  await page.getByRole('button', { name: 'Sensitivity', exact: true }).click()
  await expect(page.getByText('Sensitivity across the three methods')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Total held in traced accounts' })).toBeVisible()

  // Open a pattern: highlighted in the graph, labelled as a lead
  await page.getByRole('tab', { name: /Patterns/ }).click()
  await expect(page.getByText('Patterns are leads, not proof.', { exact: false })).toBeVisible()
  const pattern = page.locator('[aria-pressed]').first()
  await pattern.click()
  await expect(pattern).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: 'Clear pattern highlight' })).toBeVisible()

  // Note and decision
  const note = `E2E note ${stamp}`
  await page.getByLabel('New note').fill(note)
  await page.getByRole('button', { name: 'Add note' }).click()
  await expect(page.getByText(note)).toBeVisible()
  await page.getByLabel('Escalate').check()
  await page.getByLabel('Rationale (required)').fill(`E2E rationale ${stamp}`)
  await page.getByRole('button', { name: 'Save decision' }).click()
  await expect(page.getByText('Decision saved.')).toBeVisible()

  // Report for the run on screen: reviewed (a decision exists) and downloadable as a PDF
  await page.getByRole('button', { name: 'Generate report' }).click()
  await expect(page.getByText(/Report generated for run #\d+\./)).toBeVisible()
  const row = page.getByRole('row').filter({ hasText: 'Reviewed' }).first()
  const [download] = await Promise.all([page.waitForEvent('download'), row.getByRole('button', { name: /Download report/ }).click()])
  expect(download.suggestedFilename()).toMatch(new RegExp(`^${caseRef}_run\\d+_.*\\.pdf$`))
  const chunks = await (await download.createReadStream()).toArray()
  expect(Buffer.concat(chunks).subarray(0, 5).toString()).toBe('%PDF-')

  // Everything is stored: a fresh load shows the note and the current decision
  await page.reload()
  await expect(page.getByText(note)).toBeVisible()
  await expect(page.getByText(/current ·/).locator('..').locator('..')).toContainText(`E2E rationale ${stamp}`)

  // Admin: the audit log shows each step by inv1
  await page.getByRole('button', { name: 'Log out' }).click()
  await login(page, 'admin')
  await page.getByRole('navigation').getByRole('link', { name: 'Audit log' }).click()
  await page.getByLabel('User').fill('inv1')
  await page.getByRole('button', { name: 'Filter' }).click()
  for (const action of ['CASE_CREATE', 'CASE_VIEW', 'TRACE_RUN', 'TRACE_SENSITIVITY', 'NOTE_ADD', 'DECISION_SET', 'REPORT_GENERATE']) {
    await expect(page.getByRole('cell', { name: action, exact: true }).first()).toBeVisible()
  }
})
