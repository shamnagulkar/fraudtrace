import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { parallelRun, record2, risk, run } from '../../test/fixtures'
import { buildGraph } from '../graph/graphModel'
import EvidencePanel, { type EvidencePanelProps } from './EvidencePanel'

const scores = new Map(risk.items.map((i) => [i.tx_id, i.score]))
const model = buildGraph(run.result, scores, new Set(), 300, 150)

function setup(over: Partial<EvidencePanelProps> = {}) {
  const props: EvidencePanelProps = {
    run, model, risk: { data: risk }, selection: null, onSelect: vi.fn(), highlightedPattern: null, onHighlightPattern: vi.fn(),
    loadTransaction: vi.fn().mockResolvedValue(record2),
    loadAccount: vi.fn().mockResolvedValue({ account_key: '15-B', bank: '15', account: 'B', bank_name: 'Bank Fifteen', entity_name: 'Corporation #9',
      first_seen: '2022-09-01T00:00', last_seen: '2022-09-09T00:00', in_count: 3, in_usd: 1500, out_count: 1, out_usd: 100, self_transfer_count: 0 }),
    ...over,
  }
  return { props, ...render(<EvidencePanel {...props} />) }
}

describe('EvidencePanel', () => {
  it('summary shows the money split, conservation and the evidence checklist', () => {
    setup()
    expect(screen.getByText('Held in traced accounts').nextSibling).toHaveTextContent('995.00 (99.5%)')
    expect(screen.getByText('Below follow threshold').nextSibling).toHaveTextContent('5.00 (0.5%)')
    expect(screen.getByText('PASS')).toBeInTheDocument()
    expect(screen.getByText('Victim-supplied message').nextSibling).toHaveTextContent('NOT AVAILABLE')
    expect(screen.getByText('Account sent more than its known balance.')).toBeInTheDocument()
  })

  it('a selected transfer shows the full original record, the amount split and the risk reasons', async () => {
    const { props } = setup({ selection: { kind: 'edge', id: 'tx:2' } })
    expect(screen.getByRole('tab', { name: 'Selected item' })).toHaveAttribute('aria-selected', 'true')
    expect(props.loadTransaction).toHaveBeenCalledWith(2)
    expect(await screen.findByText('740.00 Euro')).toBeInTheDocument()            // both currencies
    expect(screen.getByText('800.00 US Dollar')).toBeInTheDocument()
    expect(screen.getByText('12 / A')).toBeInTheDocument()
    expect(screen.getByText('15 / B')).toBeInTheDocument()
    expect(screen.getByText('Wire')).toBeInTheDocument()
    expect(screen.getByText('attributed 600.00', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('unresolved 50.00', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('0.910')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(expect.arrayContaining([
      'First ever payment from this account to this payee.', 'The sender made 4 payment(s) in the previous 24 h.', 'Sent between 12:00 and 12:59.']))
    expect(document.body.textContent).not.toMatch(/laundering|is_laundering|typology/i)
  })

  it('a merged edge lists its transfers; clicking one shows its original record', async () => {
    const pm = buildGraph(parallelRun.result, scores, new Set(), 300, 150)
    const edge = pm.edges.find((e) => e.txIds.length === 2)!
    const { props } = setup({ run: parallelRun, model: pm, selection: { kind: 'edge', id: edge.id } })
    expect(screen.getByText('2 transfers · 1,000.00 USD attributed')).toBeInTheDocument()
    const rows = screen.getAllByRole('button', { name: /^tx \d/ })
    expect(rows.map((r) => r.textContent?.slice(0, 4))).toEqual(['tx 2', 'tx 4'])   // in time order
    await userEvent.click(rows[0])
    expect(props.loadTransaction).toHaveBeenCalledWith(2)
    expect(await screen.findByText('740.00 Euro')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '← all 2 transfers' })).toBeInTheDocument()
  })

  it('one transfer of a merged edge can be selected directly (timeline, Risk tab)', async () => {
    const pm = buildGraph(parallelRun.result, scores, new Set(), 300, 150)
    setup({ run: parallelRun, model: pm, selection: { kind: 'edge', id: 'tx:4' } })
    expect(screen.getByText(/Transaction 4/)).toBeInTheDocument()
  })

  it('a selected account shows its trace amounts and its details', async () => {
    setup({ selection: { kind: 'node', id: 'acct:15-B' } })
    expect(await screen.findByText('15 · Bank Fifteen')).toBeInTheDocument()
    expect(screen.getByText('Still held (attributed)').nextSibling).toHaveTextContent('600.00 USD')
  })

  it('risk tab lists traced transfers by score, as supporting evidence only', async () => {
    setup()
    await userEvent.click(screen.getByRole('tab', { name: 'Risk' }))
    expect(screen.getByText(/Supporting evidence only; risk scores do not affect amounts/)).toBeInTheDocument()
    const buttons = screen.getAllByRole('button', { name: /^tx \d/ }).map((b) => b.textContent)
    expect(buttons[0]).toContain('tx 2')                                          // 0.91 before 0.42
    expect(buttons[1]).toContain('tx 1')
  })

  it('without a risk model the score is NOT AVAILABLE, never 0', async () => {
    setup({ risk: { error: 'No risk model is deployed yet.' }, selection: { kind: 'edge', id: 'tx:2' } })
    expect(await screen.findByText('NOT AVAILABLE')).toBeInTheDocument()
    expect(screen.queryByText('0.000')).not.toBeInTheDocument()
  })

  it('patterns can be highlighted and are labelled as leads', async () => {
    const { props } = setup()
    await userEvent.click(screen.getByRole('tab', { name: /Patterns/ }))
    expect(screen.getByText('Patterns are leads, not proof.', { exact: false })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Rapid pass through/ }))
    expect(props.onHighlightPattern).toHaveBeenCalledWith(0)
  })

  it('assumptions tab shows the parameters, the assumptions and the fixed limitations', async () => {
    setup()
    await userEvent.click(screen.getByRole('tab', { name: 'Assumptions' }))
    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByText('Window 120 h, hop limit 6')).toBeInTheDocument()
    expect(within(panel).getByText(/Detected patterns are leads, not proof/)).toBeInTheDocument()
    expect(within(panel).getByText('risk-B-test')).toBeInTheDocument()
  })
})
