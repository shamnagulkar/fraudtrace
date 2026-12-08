import { useState, type FormEvent } from 'react'
import type { DecisionDto, Outcome, TraceRunSummary } from '../../api/types'
import { appTime, METHOD_LABEL, OUTCOME_LABEL } from '../../lib/format'
import { Banner, Button, inputClass } from '../ui'

const OUTCOMES: Outcome[] = ['ESCALATE', 'NO_FURTHER_ACTION', 'NEEDS_MORE_INFO']

interface Props {
  runs: TraceRunSummary[]
  currentRunId: number | null
  history: DecisionDto[]
  onSubmit: (outcome: Outcome, rationale: string, traceRunId: number | null) => Promise<void>
}

/** The investigator's decision. A person decides; the rationale is required. History is kept. */
export default function DecisionForm({ runs, currentRunId, history, onSubmit }: Props) {
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const [rationale, setRationale] = useState('')
  // "Based on trace run" follows the run on screen until the user picks one; showing another run resets it.
  const [picked, setPicked] = useState<string | null>(null)
  const [shownRun, setShownRun] = useState(currentRunId)
  if (shownRun !== currentRunId) {
    setShownRun(currentRunId)
    setPicked(null)
  }
  const runId = picked ?? (currentRunId ? String(currentRunId) : '')
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSaved(false)
    if (!outcome) return setError('Choose an outcome.')
    if (!rationale.trim()) return setError('A rationale is required.')
    setError(null)
    setBusy(true)
    try {
      await onSubmit(outcome, rationale.trim(), runId ? Number(runId) : null)
      setRationale('')
      setOutcome(null)
      setPicked(null)
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save the decision')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <form onSubmit={submit} className="space-y-2.5" aria-label="Decision">
        <fieldset>
          <legend className="mb-1 text-xs font-medium text-slate-600">Outcome</legend>
          <div className="flex flex-wrap gap-2">
            {OUTCOMES.map((o) => (
              <label key={o} className={`flex cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-sm ${outcome === o ? 'border-accent-600 bg-accent-50' : 'border-slate-200'}`}>
                <input type="radio" name="outcome" value={o} checked={outcome === o} onChange={() => setOutcome(o)} className="accent-accent-600" />
                {OUTCOME_LABEL[o]}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600">Rationale (required)</span>
          <textarea className={`${inputClass} h-16`} maxLength={5000} value={rationale} onChange={(e) => setRationale(e.target.value)} />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600">Based on trace run</span>
          <select className={inputClass} value={runId} onChange={(e) => setPicked(e.target.value)}>
            <option value="">None</option>
            {runs.map((r) => <option key={r.id} value={r.id}>#{r.id} {METHOD_LABEL[r.method]} · {r.accounts} accounts</option>)}
          </select>
        </label>
        {error && <Banner tone="error">{error}</Banner>}
        {saved && <Banner tone="success">Decision saved.</Banner>}
        <Button variant="primary" type="submit" disabled={busy}>Save decision</Button>
      </form>
      {history.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Decision history</h3>
          <ul className="space-y-1.5">
            {history.map((d, i) => (
              <li key={d.id} className={`rounded-md px-2.5 py-1.5 ${i === 0 ? 'bg-accent-50' : 'bg-slate-50'}`}>
                <div className="text-[11px] text-slate-500">
                  {i === 0 && <span className="mr-1 font-semibold text-accent-700">current ·</span>}
                  {d.decidedBy} · {appTime(d.decidedAt)}{d.traceRunId ? ` · run #${d.traceRunId}` : ''}
                </div>
                <div className="font-medium text-slate-700">{OUTCOME_LABEL[d.outcome]}</div>
                <div className="whitespace-pre-wrap text-slate-600">{d.rationale}</div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
