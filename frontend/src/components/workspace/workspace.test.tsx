import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { TraceRun, TraceRunSummary } from '../../api/types'
import { originalAmount } from '../../lib/format'
import { run } from '../../test/fixtures'
import { SourceRisk } from '../ui'
import MoneyNow from './MoneyNow'
import ParametersPanel from './ParametersPanel'

describe('MoneyNow', () => {
  it('lists the holders largest first with hop, then the exits; the lines add up to the source', async () => {
    const onSelect = vi.fn()
    render(<MoneyNow run={run} onSelectAccount={onSelect} />)
    const box = screen.getByRole('region', { name: 'Where the money is now' })
    expect(box).toHaveTextContent('Reported payment 1,000.00 USD')
    const accounts = within(box).getAllByRole('button', { name: /^\d+-/ }).map((b) => b.textContent)
    expect(accounts).toEqual(['15-B', '12-A'])                                    // 600 before 395
    expect(box).toHaveTextContent('hop 2')
    expect(box).toHaveTextContent('Below follow threshold (not followed)5.00 (0.5%)')
    expect(box).not.toHaveTextContent('Returned to victim')                        // only when there is some
    await userEvent.click(within(box).getByRole('button', { name: '15-B' }))
    expect(onSelect).toHaveBeenCalledWith('15-B')
  })

  it('shows money returned to the victim', () => {
    const r: TraceRun = { ...run, result: { ...run.result, summary: { ...run.result.summary, returned_to_victim_usd: 5, exited_below_threshold_usd: 0 } } }
    render(<MoneyNow run={r} onSelectAccount={vi.fn()} />)
    expect(screen.getByText('Returned to victim')).toBeInTheDocument()
  })
})

describe('header values', () => {
  it('reported amount in its own currency plus USD', () => {
    expect(originalAmount(30684.4, 'Euro', 35955.47)).toBe('30,684.40 EUR (≈ 35,955.47 USD)')
    expect(originalAmount(800, 'US Dollar', 800)).toBe('800.00 USD')
    expect(originalAmount(0.123456, 'Bitcoin', 2500)).toBe('0.123456 BTC (≈ 2,500.00 USD)')
  })

  it('risk badge says "Risk score 0.08", or NOT AVAILABLE (never 0)', () => {
    const { rerender } = render(<SourceRisk score={0.0823} />)
    expect(screen.getByTestId('source-risk')).toHaveTextContent('Risk score 0.08')
    rerender(<SourceRisk score={null} />)
    expect(screen.getByTestId('source-risk')).toHaveTextContent('Risk score NOT AVAILABLE')
  })
})

describe('trace runs list', () => {
  const runs: TraceRunSummary[] = Array.from({ length: 8 }, (_, i) => ({
    id: 20 - i, method: 'PROPORTIONAL', totalAttributedHeldUsd: 1, accounts: 1, edges: 1, truncated: false, dataVersion: 'd',
    engineVersion: '1', modelVersion: null, createdBy: 'inv1', createdAt: '2026-12-08T10:00:00Z' }))
  const panel = (currentRunId: number) => render(<ParametersPanel running={false} onRun={vi.fn()} onSensitivity={vi.fn()}
    runs={runs} currentRunId={currentRunId} onOpenRun={vi.fn()} />)
  const ids = () => screen.getAllByRole('button', { name: /^#\d+/ }).map((b) => b.textContent?.match(/^#(\d+)/)![1])

  it('shows the latest 5 with a "Show all" toggle', async () => {
    panel(20)
    expect(ids()).toEqual(['20', '19', '18', '17', '16'])
    await userEvent.click(screen.getByRole('button', { name: 'Show all 8 runs' }))
    expect(ids()).toHaveLength(8)
    await userEvent.click(screen.getByRole('button', { name: 'Show latest 5' }))
    expect(ids()).toHaveLength(5)
  })

  it('form controls are named by their label only, with the hint as their description', () => {
    panel(20)
    expect(screen.getByRole('spinbutton', { name: 'Window (h)' })).toHaveAccessibleDescription('1–720')
    expect(screen.getByRole('combobox', { name: 'Allocation method' })).toBeInTheDocument()   // not "Allocation method Proportional…"
    expect(screen.getByRole('spinbutton', { name: 'Min follow (USD)' })).toHaveAccessibleDescription('blank = automatic')
  })

  it('keeps an older run that is on screen visible', () => {
    panel(13)
    expect(ids()).toEqual(['20', '19', '18', '17', '16', '13'])
  })
})
