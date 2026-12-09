import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { MessageDto } from '../../api/types'
import { withCaseMessages } from '../../lib/evidence'
import MessagePanel from './MessagePanel'

const analysed: MessageDto = {
  id: 1, source: 'VICTIM_SUPPLIED', text: 'Your SBI account will be blocked. Update KYC at http://sbi-kyc.in/v', addedBy: 'inv1',
  createdAt: '2026-12-09T10:00:00Z', analysisStatus: 'ANALYZED', analysisProblem: null,
  analysis: {
    cues: [{ code: 'ACCOUNT_THREAT', description: 'Threat to block an account, or a KYC/PAN/Aadhaar update', evidence: 'account will be blocked' }],
    identifiers: [{ type: 'URL', value: 'http://sbi-kyc.in/v' }, { type: 'UPI_ID', value: 'help@ybl' }],
    score: 0.6272, score_title: 'Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)',
    score_band: 'UNCLEAR', top_terms: [{ term: 'your', weight: 0.31 }], checker_version: 'msg-test', note: 'Supporting evidence only.',
  },
}

describe('MessagePanel (optional O1)', () => {
  it('shows a grey NOT AVAILABLE box when no message is attached, never a score', () => {
    render(<MessagePanel messages={[]} onAdd={vi.fn()} />)
    expect(screen.getByText('NOT AVAILABLE')).toBeInTheDocument()
    expect(document.body).toHaveTextContent('No message supplied by the victim is attached to this case')
    expect(document.body).not.toHaveTextContent(/safe|0\.00|Spam-likelihood/i)
  })

  it('shows cues, then identifiers, then the score with its caveat', () => {
    render(<MessagePanel messages={[analysed]} onAdd={vi.fn()} />)
    const text = screen.getByRole('article', { name: 'Message 1' }).textContent ?? ''
    const cues = text.indexOf('1. Scam cues')
    const ids = text.indexOf('2. Identifiers mentioned in the message')
    const score = text.indexOf('3. Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)')
    expect(cues).toBeGreaterThanOrEqual(0)
    expect(ids).toBeGreaterThan(cues)
    expect(score).toBeGreaterThan(ids)
    expect(text).toContain('UPI ID: help@ybl')
    expect(text).toContain('0.63 · unclear')
    expect(text).toContain('Not matched to the trace automatically')
    expect(text).toContain('Victim-supplied · added by inv1')
  })

  it('a message without analysis is shown with NOT AVAILABLE and its reason', () => {
    const m: MessageDto = { ...analysed, id: 2, analysis: null, analysisStatus: 'NOT_AVAILABLE', analysisProblem: 'The message checker is not trained yet' }
    render(<MessagePanel messages={[m]} onAdd={vi.fn()} />)
    const box = screen.getByRole('article', { name: 'Message 2' })
    expect(within(box).getByText('NOT AVAILABLE')).toBeInTheDocument()
    expect(box).toHaveTextContent('The message checker is not trained yet')
    expect(box).not.toHaveTextContent('Spam-likelihood')
  })

  it('a person pastes the message and adds it to the case', async () => {
    const onAdd = vi.fn().mockResolvedValue(undefined)
    render(<MessagePanel messages={[]} onAdd={onAdd} />)
    const button = screen.getByRole('button', { name: 'Add and analyse' })
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Paste message the victim received'), '  Pay Rs 49 to help@ybl  ')
    await userEvent.click(button)
    expect(onAdd).toHaveBeenCalledWith('Pay Rs 49 to help@ybl')
    expect(screen.getByLabelText('Paste message the victim received')).toHaveValue('')
  })

  it('shows the error if saving fails and keeps the text', async () => {
    render(<MessagePanel messages={[]} onAdd={vi.fn().mockRejectedValue(new Error('Case not found'))} />)
    await userEvent.type(screen.getByLabelText('Paste message the victim received'), 'hello')
    await userEvent.click(screen.getByRole('button', { name: 'Add and analyse' }))
    expect(await screen.findByText('Case not found')).toBeInTheDocument()
    expect(screen.getByLabelText('Paste message the victim received')).toHaveValue('hello')
  })
})

describe('evidence completeness with a case message', () => {
  const ec = { score: '3/5', checks: [{ name: 'Trace complete (no size cap)', status: 'YES' }, { name: 'Victim-supplied message', status: 'NOT_AVAILABLE' }] }
  it('stays NOT AVAILABLE without a message', () => {
    expect(withCaseMessages(ec, 0)).toBe(ec)
  })
  it('is filled in from the case when a person attached a message', () => {
    const r = withCaseMessages(ec, 2)
    expect(r.score).toBe('4/5')
    expect(r.checks[1]).toMatchObject({ status: 'YES', detail: '2 attached to the case (not to a transaction)' })
  })
})
