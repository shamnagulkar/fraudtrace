import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

/** The inv1 password from the project's .env (never printed). */
function seedPassword(user: string): string {
  const key = `SEED_${user.toUpperCase()}_PASSWORD=`
  const line = readFileSync(new URL('../../.env', import.meta.url), 'utf8').split('\n').find((l) => l.startsWith(key))
  if (!line) throw new Error(`${key} missing in .env`)
  return line.slice(key.length).trim()
}

test('login → open case → run trace → graph renders → add note → record decision → report', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Username').fill('inv1')
  await page.getByLabel('Password').fill(seedPassword('inv1'))
  await page.getByRole('button', { name: 'Sign in' }).click()

  // Case queue, sorted by source risk score: open the first case
  await expect(page.getByRole('heading', { name: /Case queue/ })).toBeVisible()
  const first = page.getByRole('link', { name: /^FT-\d{4}-\d{4}$/ }).first()
  const caseRef = (await first.textContent())!
  await first.click()
  await expect(page.getByRole('heading', { name: caseRef })).toBeVisible()

  // Run a trace; the graph draws its nodes on a canvas
  await page.getByRole('button', { name: 'Run trace' }).click()
  const graph = page.getByTestId('trace-graph')
  await expect(graph).toHaveAttribute('data-node-count', /^[1-9]\d*$/)
  await expect(graph.locator('canvas').first()).toBeVisible()
  await expect(page.getByText('Conservation check')).toBeVisible()
  await expect(page.getByText('PASS', { exact: true })).toBeVisible()

  // Append a note
  const stamp = Date.now()                                   // unique text, so the test can run again
  const note = `E2E note ${stamp}`
  await page.getByLabel('New note').fill(note)
  await page.getByRole('button', { name: 'Add note' }).click()
  await expect(page.getByText(note)).toBeVisible()

  // Record a decision based on the run just made
  await page.getByLabel('Needs more info').check()
  await page.getByLabel('Rationale (required)').fill(`E2E rationale ${stamp}`)
  await page.getByRole('button', { name: 'Save decision' }).click()
  await expect(page.getByText('Decision saved.')).toBeVisible()

  // Everything is stored: a fresh load shows the note and the current decision
  await page.reload()
  await expect(page.getByText(note)).toBeVisible()
  await expect(page.getByText(`E2E rationale ${stamp}`)).toBeVisible()
  await expect(page.getByText(/current ·/).locator('..').locator('..')).toContainText(`E2E rationale ${stamp}`)

  // Graph checks from the review: one "where the money is now" box; the header shows the currency
  await expect(page.getByRole('region', { name: 'Where the money is now' })).toBeVisible()
  await expect(page.getByTestId('source-risk')).toContainText('Risk score')
  await expect(page.getByTestId('reported-amount')).toContainText(/USD/)

  // M8: generate a report for the run on screen; it is reviewed (a decision exists) and downloads as a PDF
  await page.getByRole('button', { name: 'Generate report' }).click()
  await expect(page.getByText(/Report generated for run #\d+\./)).toBeVisible()
  const row = page.getByRole('row').filter({ hasText: 'Reviewed' }).first()
  await expect(row).toBeVisible()
  const [download] = await Promise.all([page.waitForEvent('download'), row.getByRole('button', { name: /Download report/ }).click()])
  expect(download.suggestedFilename()).toMatch(/^FT-\d{4}-\d{4}_run\d+_.*\.pdf$/)
  const pdf = await (await download.createReadStream()).toArray()
  expect(Buffer.concat(pdf).subarray(0, 5).toString()).toBe('%PDF-')
})
