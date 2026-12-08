import type { SensitivityResponse } from '../../api/types'
import { usd } from '../../lib/format'
import { Button } from '../ui'

const COLS = [['proportional', 'Proportional'], ['fifo', 'FIFO'], ['suspected_first', 'Suspected-first']] as const

/** Held amount per account under each method, and the range (04 §2.7). */
export default function SensitivityTable({ data, onClose }: { data: SensitivityResponse; onClose: () => void }) {
  const rows = [...data.ranges.accounts].sort((a, b) => b.held.max - a.held.max)
  const t = data.ranges.total_held
  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-700">Sensitivity across the three methods</h3>
          <p className="text-xs text-slate-500">Allocation methods are assumptions: the amount held per account is shown as a range. The three runs were saved to the run list.</p>
        </div>
        <Button variant="ghost" onClick={onClose}>Close</Button>
      </div>
      <div className="max-h-72 overflow-y-auto">
        <table className="w-full text-right text-xs tabular-nums">
          <thead className="sticky top-0 bg-white text-slate-500">
            <tr className="border-b border-slate-200"><th className="py-1.5 text-left font-medium">Account</th>
              {COLS.map(([, l]) => <th key={l} className="font-medium">{l}</th>)}<th className="font-medium">Range (min–max)</th></tr>
          </thead>
          <tbody>
            <tr className="border-b border-slate-200 font-semibold text-slate-800">
              <td className="py-1.5 text-left">Total held in traced accounts</td>
              {COLS.map(([k]) => <td key={k}>{usd(t.values[k])}</td>)}<td>{usd(t.min)} – {usd(t.max)}</td>
            </tr>
            {rows.slice(0, 200).map((r) => (
              <tr key={r.account} className="border-b border-slate-100">
                <td className="py-1 text-left font-mono text-[11px]">{r.account}</td>
                {COLS.map(([k]) => <td key={k} className={r.traced_by.includes(k) ? '' : 'text-slate-300'}>{usd(r.held.values[k])}</td>)}
                <td>{usd(r.held.min)} – {usd(r.held.max)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length > 200 && <p className="py-1 text-xs text-slate-400">Showing the 200 accounts with the largest amounts of {rows.length}.</p>}
      </div>
    </div>
  )
}
