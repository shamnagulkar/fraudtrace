import { useState } from 'react'
import type { TraceRun } from '../../api/types'
import { usd } from '../../lib/format'

const SHOWN = 6

/**
 * "Where the money is now": the reported amount, then every account still holding attributed
 * suspected funds (largest first), then what left the trace. These lines add up to the source
 * amount (the conservation check).
 */
export default function MoneyNow({ run, onSelectAccount }: { run: TraceRun; onSelectAccount: (account: string) => void }) {
  const [all, setAll] = useState(false)
  const s = run.result.summary
  const holders = run.result.nodes.filter((n) => n.held_attributed_usd > 0.005)
    .sort((a, b) => b.held_attributed_usd - a.held_attributed_usd || a.account.localeCompare(b.account))
  const pct = (v: number) => (s.source_amount_usd > 0 ? `${((100 * v) / s.source_amount_usd).toFixed(1)}%` : '')
  const exits = ([
    ['Returned to victim', s.returned_to_victim_usd],
    ['Left at hop limit (not followed further)', s.exited_hop_limit_usd],
    ['Below follow threshold (not followed)', s.exited_below_threshold_usd],
    ['Left at size cap (not followed)', s.exited_size_cap_usd],
  ] as const).filter(([, v]) => v > 0.005)
  const shown = all ? holders : holders.slice(0, SHOWN)
  const row = 'flex items-baseline justify-between gap-3 py-0.5'
  return (
    <section aria-label="Where the money is now" className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
      <div className="flex items-baseline justify-between">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Where the money is now</h2>
        <span className="text-xs text-slate-500">Reported payment <strong className="tabular-nums text-slate-800">{usd(s.source_amount_usd)} USD</strong></span>
      </div>
      <div className="mt-1 grid grid-cols-1 gap-x-6 md:grid-cols-2">
        <ul>
          <li className="text-[11px] font-medium text-slate-500">Held in {holders.length} account{holders.length === 1 ? '' : 's'} · {usd(s.held_in_traced_accounts_usd)} USD ({pct(s.held_in_traced_accounts_usd)})</li>
          {shown.map((n) => (
            <li key={n.account} className={row}>
              <button className="truncate font-mono text-xs text-accent-700 hover:underline" onClick={() => onSelectAccount(n.account)}>{n.account}</button>
              <span className="text-[11px] text-slate-400">hop {n.hop}</span>
              <span className="ml-auto tabular-nums">{usd(n.held_attributed_usd)}</span>
            </li>
          ))}
          {holders.length > SHOWN && (
            <li><button className="text-xs text-accent-700 hover:underline" onClick={() => setAll(!all)}>
              {all ? 'Show fewer' : `Show all ${holders.length} accounts`}
            </button></li>
          )}
        </ul>
        <ul>
          {exits.length === 0 && <li className="text-xs text-slate-400">Nothing left the trace or went back to the victim.</li>}
          {exits.map(([label, v]) => (
            <li key={label} className={row}>
              <span className={`text-xs ${label === 'Returned to victim' ? 'text-violet-700' : 'text-slate-600'}`}>{label}</span>
              <span className="ml-auto tabular-nums">{usd(v)} <span className="text-[11px] text-slate-400">({pct(v)})</span></span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
