import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { DecisionDto, TraceRunSummary } from '../../api/types'
import DecisionForm from './DecisionForm'

const runs: TraceRunSummary[] = [
  { id: 7, method: 'PROPORTIONAL', totalAttributedHeldUsd: 995, accounts: 2, edges: 2, truncated: false, dataVersion: 'd', engineVersion: '1.0.0', modelVersion: null, createdBy: 'inv1', createdAt: '2026-12-08T10:00:00Z' },
  { id: 5, method: 'FIFO', totalAttributedHeldUsd: 990, accounts: 3, edges: 3, truncated: false, dataVersion: 'd', engineVersion: '1.0.0', modelVersion: null, createdBy: 'inv1', createdAt: '2026-12-08T09:00:00Z' },
]
const history: DecisionDto[] = [
  { id: 2, outcome: 'NEEDS_MORE_INFO', rationale: 'Waiting for statements', traceRunId: 5, decidedBy: 'inv2', decidedAt: '2026-12-08T09:30:00Z' },
]

describe('DecisionForm', () => {
  it('offers the three neutral outcomes and no guilt wording', () => {
    render(<DecisionForm runs={runs} currentRunId={7} history={[]} onSubmit={vi.fn()} />)
    expect(screen.getAllByRole('radio').map((r) => r.parentElement?.textContent)).toEqual(['Escalate', 'No further action', 'Needs more info'])
    expect(document.body.textContent).not.toMatch(/guilty|fraudster|criminal/i)
  })

  it('requires an outcome and a rationale before saving', async () => {
    const onSubmit = vi.fn()
    render(<DecisionForm runs={runs} currentRunId={7} history={[]} onSubmit={onSubmit} />)
    await userEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose an outcome.')
    await userEvent.click(screen.getByLabelText('Escalate'))
    await userEvent.type(screen.getByLabelText('Rationale (required)'), '   ')
    await userEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(screen.getByRole('alert')).toHaveTextContent('A rationale is required.')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('saves outcome, rationale and the trace run it is based on (the current run by default)', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined)
    render(<DecisionForm runs={runs} currentRunId={7} history={[]} onSubmit={onSubmit} />)
    await userEvent.click(screen.getByLabelText('Escalate'))
    await userEvent.type(screen.getByLabelText('Rationale (required)'), 'Funds moved on within hours.')
    await userEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(onSubmit).toHaveBeenCalledWith('ESCALATE', 'Funds moved on within hours.', 7)
    expect(await screen.findByText('Decision saved.')).toBeInTheDocument()

    await userEvent.click(screen.getByLabelText('No further action'))
    await userEvent.selectOptions(screen.getByLabelText('Based on trace run'), '')
    await userEvent.type(screen.getByLabelText('Rationale (required)'), 'Ordinary payment.')
    await userEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(onSubmit).toHaveBeenLastCalledWith('NO_FURTHER_ACTION', 'Ordinary payment.', null)
  })

  it('"Based on trace run" follows the run on screen, also after a new run', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined)
    const { rerender } = render(<DecisionForm runs={runs} currentRunId={5} history={[]} onSubmit={onSubmit} />)
    expect(screen.getByLabelText('Based on trace run')).toHaveValue('5')
    const newer: TraceRunSummary = { ...runs[0], id: 9 }
    rerender(<DecisionForm runs={[newer, ...runs]} currentRunId={9} history={[]} onSubmit={onSubmit} />)
    expect(screen.getByLabelText('Based on trace run')).toHaveValue('9')
    await userEvent.selectOptions(screen.getByLabelText('Based on trace run'), '7')      // a deliberate choice is kept
    rerender(<DecisionForm runs={[newer, ...runs]} currentRunId={9} history={[]} onSubmit={onSubmit} />)
    expect(screen.getByLabelText('Based on trace run')).toHaveValue('7')
    rerender(<DecisionForm runs={[newer, ...runs]} currentRunId={5} history={[]} onSubmit={onSubmit} />)
    expect(screen.getByLabelText('Based on trace run')).toHaveValue('5')                 // showing another run resets it
  })

  it('shows an error from the server and keeps the text', async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error('traceRunId 99 is not a trace run of this case'))
    render(<DecisionForm runs={runs} currentRunId={7} history={[]} onSubmit={onSubmit} />)
    await userEvent.click(screen.getByLabelText('Escalate'))
    await userEvent.type(screen.getByLabelText('Rationale (required)'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not a trace run of this case')
    expect(screen.getByLabelText('Rationale (required)')).toHaveValue('x')
  })

  it('shows the decision history with the current decision first', () => {
    render(<DecisionForm runs={runs} currentRunId={7} history={history} onSubmit={vi.fn()} />)
    expect(screen.getByText('Decision history')).toBeInTheDocument()
    expect(screen.getByText(/current ·/)).toBeInTheDocument()
    expect(screen.getByText('Waiting for statements')).toBeInTheDocument()
  })
})
