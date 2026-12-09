import { useState, type FormEvent } from 'react'
import type { TraceParamsInput } from '../../api/endpoints'
import type { Method, TraceRunSummary } from '../../api/types'
import { BOUNDS } from '../../config'
import { appTime, METHOD_LABEL, plural, usd } from '../../lib/format'
import { Button, Field, inputClass } from '../ui'

const RUNS_SHOWN = 5

interface Props {
  running: boolean
  onRun: (p: TraceParamsInput) => void
  onSensitivity: (p: TraceParamsInput) => void
  runs: TraceRunSummary[]
  currentRunId: number | null
  onOpenRun: (id: number) => void
}

/** Left column: trace parameters (with the allowed ranges) and the list of earlier runs. */
export default function ParametersPanel({ running, onRun, onSensitivity, runs, currentRunId, onOpenRun }: Props) {
  const [method, setMethod] = useState<Method>('PROPORTIONAL')
  const [windowHours, setWindowHours] = useState(String(BOUNDS.windowHours.default))
  const [hopLimit, setHopLimit] = useState(String(BOUNDS.hopLimit.default))
  const [minFollow, setMinFollow] = useState('')
  const [maxAccounts, setMaxAccounts] = useState(String(BOUNDS.maxAccounts.default))
  const [mode, setMode] = useState<'ESTIMATED' | 'ZERO'>('ESTIMATED')
  const [allRuns, setAllRuns] = useState(false)
  // the latest 5, plus the run on screen if it is older
  const shownRuns = allRuns ? runs : runs.filter((r, i) => i < RUNS_SHOWN || r.id === currentRunId)

  const params = (): TraceParamsInput => ({
    windowHours: Number(windowHours), hopLimit: Number(hopLimit), maxAccounts: Number(maxAccounts),
    minFollowUsd: minFollow === '' ? null : Number(minFollow), openingBalanceMode: mode,
  })
  const submit = (e: FormEvent) => { e.preventDefault(); onRun({ method, ...params() }) }


  return (
    <div className="space-y-4">
      <form onSubmit={submit} className="space-y-2.5">
        <h2 className="text-sm font-semibold text-slate-700">Trace parameters</h2>
        <Field label="Allocation method">
          <select className={inputClass} value={method} onChange={(e) => setMethod(e.target.value as Method)}>
            <option value="PROPORTIONAL">Proportional (default)</option>
            <option value="FIFO">FIFO (oldest money leaves first)</option>
            <option value="SUSPECTED_FIRST">Suspected-first (upper bound)</option>
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Window (h)" hint={`${BOUNDS.windowHours.min}–${BOUNDS.windowHours.max}`}>
            <input className={inputClass} type="number" min={BOUNDS.windowHours.min} max={BOUNDS.windowHours.max} step="any" value={windowHours} onChange={(e) => setWindowHours(e.target.value)} required />
          </Field>
          <Field label="Hop limit" hint={`${BOUNDS.hopLimit.min}–${BOUNDS.hopLimit.max}`}>
            <input className={inputClass} type="number" min={BOUNDS.hopLimit.min} max={BOUNDS.hopLimit.max} value={hopLimit} onChange={(e) => setHopLimit(e.target.value)} required />
          </Field>
          <Field label="Min follow (USD)" hint="blank = automatic">
            <input className={inputClass} type="number" min={0} step="any" value={minFollow} onChange={(e) => setMinFollow(e.target.value)} placeholder="auto" />
          </Field>
          <Field label="Max accounts" hint={`${BOUNDS.maxAccounts.min}–${BOUNDS.maxAccounts.max}`}>
            <input className={inputClass} type="number" min={BOUNDS.maxAccounts.min} max={BOUNDS.maxAccounts.max} value={maxAccounts} onChange={(e) => setMaxAccounts(e.target.value)} required />
          </Field>
        </div>
        <Field label="Opening balance">
          <select className={inputClass} value={mode} onChange={(e) => setMode(e.target.value as 'ESTIMATED' | 'ZERO')}>
            <option value="ESTIMATED">Estimated (default)</option>
            <option value="ZERO">Assume zero</option>
          </select>
        </Field>
        <div className="flex gap-2 pt-1">
          <Button variant="primary" type="submit" disabled={running}>Run trace</Button>
          <Button type="button" disabled={running} onClick={() => onSensitivity(params())} title="Run all three methods with these parameters">
            Sensitivity
          </Button>
        </div>
      </form>

      <div>
        <h2 className="mb-1.5 text-sm font-semibold text-slate-700">Trace runs</h2>
        {runs.length === 0 && <p className="text-xs text-slate-400">No trace run yet.</p>}
        <ul className="space-y-1">
          {shownRuns.map((r) => (
            <li key={r.id}>
              <button onClick={() => onOpenRun(r.id)}
                className={`w-full rounded-md border px-2 py-1.5 text-left text-xs ${r.id === currentRunId ? 'border-accent-600 bg-accent-50' : 'border-slate-200 hover:bg-slate-50'}`}>
                <div className="flex justify-between font-medium text-slate-700"><span>#{r.id} {METHOD_LABEL[r.method]}</span><span>{plural(r.accounts, 'account')}</span></div>
                <div className="flex justify-between text-slate-500"><span>{appTime(r.createdAt)} · {r.createdBy}</span><span>held {usd(r.totalAttributedHeldUsd)}</span></div>
                {r.truncated && <div className="text-amber-700">stopped at size cap</div>}
              </button>
            </li>
          ))}
        </ul>
        {runs.length > RUNS_SHOWN && (
          <button className="mt-1 text-xs text-accent-700 hover:underline" onClick={() => setAllRuns(!allRuns)}>
            {allRuns ? 'Show latest 5' : `Show all ${runs.length} runs`}
          </button>
        )}
      </div>
    </div>
  )
}
