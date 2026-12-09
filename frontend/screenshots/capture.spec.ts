import { expect, test, type Page } from '@playwright/test'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'

/**
 * Screenshots for the final report (M12, docs/REPORT_GUIDE.md lists where each one goes).
 * Uses the demo cases of docs/DEMO_SCRIPT.md, which have fixed ids after `make demo-reset`:
 * FT-2026-0037 = /cases/37 (fan-out, main), FT-2026-0015 = /cases/15 (split-merge),
 * FT-2026-0007 = /cases/7 (negative control).
 */
const OUT = new URL('../../results/screenshots/', import.meta.url)
const MAIN = { id: 37, tx: 1470332, bank: '00908', account: '800611FA0' }
const MESSAGE = 'KBC Lucky Draw: your mobile number has won Rs 25,00,000! To claim your prize send Rs 8,500 processing fee to '
  + 'kbc.prize2026@ybl and WhatsApp +91 98765 43210.'

/** A seeded user's password from the project's .env (never printed). */
function password(user: string): string {
  const key = `SEED_${user.toUpperCase()}_PASSWORD=`
  const line = readFileSync(new URL('../../.env', import.meta.url), 'utf8').split('\n').find((l) => l.startsWith(key))
  if (!line) throw new Error(`${key} missing in .env`)
  return line.slice(key.length).trim()
}

async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0)                         // no hover effects in the picture
  await page.waitForTimeout(400)                      // let the graph finish its fit animation
  await page.screenshot({ path: new URL(`${name}.png`, OUT).pathname })
}

async function login(page: Page, user: string) {
  await page.goto('/login')
  await page.getByLabel('Username').fill(user)
  await page.getByLabel('Password').fill(password(user))
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /Case queue/ })).toBeVisible()
}

async function openAndTrace(page: Page, id: number) {
  await page.goto(`/cases/${id}`)
  await expect(page.getByRole('heading', { name: /^FT-\d{4}-\d{4}$/ })).toBeVisible()
  await page.getByRole('button', { name: 'Run trace' }).click()
  await expect(page.getByTestId('trace-graph')).toHaveAttribute('data-node-count', /^[1-9]\d*$/)
  await expect(page.getByText('PASS', { exact: true })).toBeVisible()
  await page.waitForTimeout(800)
}

const tab = (page: Page, name: RegExp) => page.getByRole('tab', { name }).click()

test.beforeAll(async ({ request }) => {
  for (const url of ['http://127.0.0.1:8001/health', 'http://localhost:5173']) {
    const r = await request.get(url, { headers: { 'X-Internal-Key': 'none' } }).catch(() => null)
    if (!r) throw new Error(`${url} is not answering: run 'make start' (and 'make demo-reset' first for clean data).`)
  }
  mkdirSync(OUT, { recursive: true })
})

test('screenshots of every main screen + a sample report', async ({ page }) => {
  // S1 Login
  await page.goto('/login')
  await page.getByLabel('Username').fill('inv1')
  await shot(page, '01_login')

  // S2 Case queue
  await login(page, 'inv1')
  await expect(page.getByRole('link', { name: /^FT-2026-\d{4}$/ }).first()).toBeVisible()
  await shot(page, '02_case_queue')

  // S3 New case: transaction search (nothing is created)
  await page.getByRole('navigation').getByRole('link', { name: 'New case' }).click()
  await page.getByLabel('Bank').fill(MAIN.bank)
  await page.getByLabel('Account').fill(MAIN.account)
  await page.getByRole('button', { name: 'Search' }).click()
  await expect(page.getByRole('button', { name: `Select transaction ${MAIN.tx}` })).toBeVisible()
  await shot(page, '03_new_case_search')

  // S4 Main case FT-2026-0037
  await openAndTrace(page, MAIN.id)
  await tab(page, /^Summary/)
  await shot(page, '04_workspace_trace')

  await tab(page, /^Patterns/)
  await page.locator('[aria-pressed]').filter({ hasText: 'Fan out' }).first().click()
  await shot(page, '05_workspace_pattern')
  await page.getByRole('button', { name: 'Clear pattern highlight' }).click()

  await tab(page, /^Risk/)
  await expect(page.getByText(/^Model risk-/)).toBeVisible()
  await shot(page, '07_risk_tab')
  await page.getByRole('button', { name: /^tx \d+ · hop 2/ }).first().click()      // opens "Selected item"
  await expect(page.getByRole('tab', { name: /Selected item/ })).toHaveAttribute('aria-selected', 'true')
  await page.waitForTimeout(800)                                                   // original record loads
  await shot(page, '06_selected_item')

  await tab(page, /^Assumptions/)
  await shot(page, '13_assumptions_tab')

  await tab(page, /^Message/)
  await page.getByLabel('Paste message the victim received').fill(MESSAGE)
  await page.getByRole('button', { name: 'Add and analyse' }).click()
  await expect(page.getByText('1. Scam cues')).toBeVisible()
  await shot(page, '12_message_tab')

  await page.getByRole('button', { name: 'Sensitivity', exact: true }).click()
  const sens = page.getByText('Sensitivity across the three methods')
  await expect(sens).toBeVisible()
  await expect(page.getByTestId('trace-graph')).toHaveAttribute('data-node-count', /^[1-9]\d*$/)
  await sens.scrollIntoViewIfNeeded()
  const box = await sens.boundingBox()
  await page.mouse.wheel(0, (box?.y ?? 0) - 90)                                  // table near the top
  await shot(page, '08_sensitivity')

  await page.getByLabel('New note').fill('Funds split from the first mule account to three accounts within a day; most of the money is still held at hop 2. Request a freeze review for 01674-800906D70.')
  await page.getByRole('button', { name: 'Add note' }).click()
  await page.getByLabel('Escalate').check()
  await page.getByLabel('Rationale (required)').fill('Rapid fan-out and pass-through within 24 h; 99.7 % of the reported amount is still held in traced accounts.')
  await page.getByRole('button', { name: 'Save decision' }).click()
  await expect(page.getByText('Decision saved.')).toBeVisible()
  await page.getByRole('button', { name: 'Generate report' }).click()
  await expect(page.getByText(/Report generated for run #\d+\./)).toBeVisible()
  const row = page.getByRole('row').filter({ hasText: 'Reviewed' }).first()
  const [download] = await Promise.all([page.waitForEvent('download'), row.getByRole('button', { name: /Download report/ }).click()])
  const pdf = Buffer.concat(await (await download.createReadStream()).toArray())
  expect(pdf.subarray(0, 5).toString()).toBe('%PDF-')
  writeFileSync(new URL('sample_report.pdf', OUT), pdf)
  await page.keyboard.press('End')
  await page.waitForTimeout(400)
  await shot(page, '09_timeline_notes_decision')

  // FT-2026-0015: split-merge
  await openAndTrace(page, 15)
  await tab(page, /^Patterns/)
  await page.locator('[aria-pressed]').filter({ hasText: 'Split merge' }).first().click()
  await shot(page, '10_split_merge_case')

  // FT-2026-0007: negative control
  await openAndTrace(page, 7)
  await tab(page, /^Summary/)
  await shot(page, '11_negative_control')

  // S5 Reports
  await page.getByRole('navigation').getByRole('link', { name: 'Reports' }).click()
  await expect(page.getByRole('row').nth(1)).toBeVisible()
  await shot(page, '14_reports_page')

  // S6 Admin
  await page.getByRole('button', { name: 'Log out' }).click()
  await login(page, 'admin')
  await page.getByRole('navigation').getByRole('link', { name: 'Users' }).click()
  await expect(page.getByRole('cell', { name: 'inv1', exact: true })).toBeVisible()
  await shot(page, '15_admin_users')
  await page.getByRole('navigation').getByRole('link', { name: 'Audit log' }).click()
  await expect(page.getByRole('cell', { name: 'REPORT_GENERATE', exact: true }).first()).toBeVisible()
  await shot(page, '16_admin_audit')
})
