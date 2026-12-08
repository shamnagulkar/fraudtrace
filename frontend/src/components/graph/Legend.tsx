import { RISK_BANDS } from '../../config'
import { RISK_COLOURS } from '../../lib/format'
import { RETURNED_COLOUR } from './graphModel'

const Line = ({ colour, dashed, width = 3 }: { colour: string; dashed?: boolean; width?: number }) => (
  <svg width="26" height="8" aria-hidden><line x1="1" y1="4" x2="25" y2="4" stroke={colour} strokeWidth={width} strokeDasharray={dashed ? '4 3' : undefined} /></svg>
)

/** Always visible next to the graph (05_UI). */
export default function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 px-3 py-2 text-[11px] text-slate-600">
      <span className="flex items-center gap-1"><span className="inline-block h-3 w-3 rounded-sm border border-slate-500 bg-slate-300" />victim</span>
      <span className="flex items-center gap-1"><span className="inline-block h-3 w-3 rounded-full border-2 border-accent-600 bg-accent-100" />account (size = amount still held)</span>
      <span className="flex items-center gap-1"><span className="inline-block h-3 w-3 rounded-sm border border-dashed border-slate-500 bg-slate-100" />grouped smaller branches (click to expand)</span>
      <span className="flex items-center gap-1"><Line colour="#64748b" width={1} /><Line colour="#64748b" width={5} />width = attributed USD</span>
      <span className="flex items-center gap-1"><Line colour={RISK_COLOURS.high} />risk &gt; {RISK_BANDS.highFrom}</span>
      <span className="flex items-center gap-1"><Line colour={RISK_COLOURS.medium} />{RISK_BANDS.mediumFrom}–{RISK_BANDS.highFrom}</span>
      <span className="flex items-center gap-1"><Line colour={RISK_COLOURS.low} />&lt; {RISK_BANDS.mediumFrom}</span>
      <span className="flex items-center gap-1"><Line colour={RISK_COLOURS.none} />no score</span>
      <span className="flex items-center gap-1"><Line colour="#64748b" dashed />exit (hop limit, threshold, size cap)</span>
      <span className="flex items-center gap-1"><Line colour={RETURNED_COLOUR} dashed />returned to victim</span>
      <span className="text-slate-400">Risk bands are display bands, not decisions.</span>
    </div>
  )
}
