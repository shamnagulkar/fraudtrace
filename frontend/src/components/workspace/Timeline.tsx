import type { TraceRun } from '../../api/types'
import { dataTime, riskBand, RISK_COLOURS, usd } from '../../lib/format'

const W = 900, LANE = 26, LEFT = 56, RIGHT = 40, TOP = 8

const minutes = (iso: string) => Date.parse(`${iso.length === 16 ? `${iso}:00` : iso}Z`) / 60000

/** Fund-flow timeline: every traced transfer on a time axis, one lane per hop. Click a dot to select it. */
export default function Timeline({ run, scores, selectedId, onSelect }: {
  run: TraceRun; scores: Map<number, number | null>; selectedId: string | null; onSelect: (id: string) => void
}) {
  const edges = run.result.edges
  if (edges.length === 0) return null
  const t0 = minutes(run.result.source.ts)
  const t1 = Math.max(t0 + 60, ...edges.map((e) => minutes(e.ts)))
  const hops = Math.max(...edges.map((e) => e.hop))
  const h = TOP + hops * LANE + 26
  const x = (iso: string) => LEFT + ((minutes(iso) - t0) / (t1 - t0)) * (W - LEFT - RIGHT)
  const maxAttr = Math.max(...edges.map((e) => e.attributed_usd), 1)
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => t0 + f * (t1 - t0))
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className="w-full" role="img" aria-label="Fund-flow timeline">
      {Array.from({ length: hops }, (_, i) => (
        <g key={i}>
          <line x1={LEFT} x2={W - RIGHT} y1={TOP + i * LANE + LANE / 2} y2={TOP + i * LANE + LANE / 2} stroke="#e2e8f0" />
          <text x={4} y={TOP + i * LANE + LANE / 2 + 3} fontSize="12" fill="#64748b">hop {i + 1}</text>
        </g>
      ))}
      {ticks.map((t) => {
        const tx = LEFT + ((t - t0) / (t1 - t0)) * (W - LEFT - RIGHT)
        const label = dataTime(new Date(t * 60000).toISOString())
        return <text key={t} x={tx} y={h - 6} fontSize="12" fill="#64748b" textAnchor="middle">{label.slice(5)}</text>
      })}
      {edges.map((e) => {
        const id = `tx:${e.tx_id}`
        const r = 2.5 + 7 * Math.sqrt(e.attributed_usd / maxAttr)
        const colour = RISK_COLOURS[riskBand(scores.get(e.tx_id) ?? null)]
        return (
          <circle key={e.tx_id} cx={x(e.ts)} cy={TOP + (e.hop - 1) * LANE + LANE / 2} r={r} fill={colour} fillOpacity={0.75}
            stroke={selectedId === id ? '#0f172a' : 'white'} strokeWidth={selectedId === id ? 2 : 0.8} className="cursor-pointer"
            onClick={() => onSelect(id)}>
            <title>{`tx ${e.tx_id} · ${dataTime(e.ts)} · ${e.from} → ${e.to} · attributed ${usd(e.attributed_usd)} USD`}</title>
          </circle>
        )
      })}
    </svg>
  )
}
