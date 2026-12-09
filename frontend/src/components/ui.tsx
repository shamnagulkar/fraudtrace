import { cloneElement, useId, type ButtonHTMLAttributes, type ReactElement, type ReactNode } from 'react'
import { riskBand, RISK_COLOURS } from '../lib/format'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-accent-600 text-white hover:bg-accent-700 disabled:bg-slate-300',
  secondary: 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 disabled:text-slate-400',
  ghost: 'text-slate-600 hover:bg-slate-100 disabled:text-slate-300',
  danger: 'bg-white text-red-700 border border-red-200 hover:bg-red-50',
}

/** For a link that should look like a primary button (a link must not contain a button). */
export const primaryLinkClass = `inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium ${VARIANTS.primary}`

export function Button({ variant = 'secondary', className = '', ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      {...rest}
    />
  )
}

export function Card({ title, actions, children, className = '' }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-slate-200 bg-white ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
          <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
          <div className="flex gap-2">{actions}</div>
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-slate-500" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-accent-600" />
      {label}
    </span>
  )
}

type Tone = 'info' | 'warning' | 'error' | 'success'
const TONES: Record<Tone, string> = {
  info: 'border-accent-100 bg-accent-50 text-accent-700',
  warning: 'border-amber-200 bg-amber-50 text-amber-900',
  error: 'border-red-200 bg-red-50 text-red-800',
  success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
}
export function Banner({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  return <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-md border px-3 py-2 text-sm ${TONES[tone]}`}>{children}</div>
}

/** A missing score is "not available", never 0 or "safe" (CLAUDE.md rule 6). */
export function RiskBadge({ score, status }: { score: number | null | undefined; status?: string }) {
  if (score === null || score === undefined) {
    const text = status === 'NOT_SCORED_SELF_TRANSFER' ? 'not scored: self-transfer' : 'not available'
    return <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">{text}</span>
  }
  const band = riskBand(score)
  return (
    <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium tabular-nums"
      style={{ color: RISK_COLOURS[band], backgroundColor: `${RISK_COLOURS[band]}1a` }} title={`risk band: ${band} (display band, not a decision)`}>
      {score.toFixed(3)}
    </span>
  )
}

/** The case header's risk score of the reported payment: "Risk score 0.08", or NOT AVAILABLE. */
export function SourceRisk({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) {
    return <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500" data-testid="source-risk">Risk score <strong>NOT AVAILABLE</strong></span>
  }
  const band = riskBand(score)
  return (
    <span className="rounded px-1.5 py-0.5 text-xs font-medium tabular-nums" data-testid="source-risk"
      style={{ color: RISK_COLOURS[band], backgroundColor: `${RISK_COLOURS[band]}1a` }} title="Supporting evidence only (display band, not a decision)">
      Risk score {score.toFixed(2)}
    </span>
  )
}

export function StatusPill({ value }: { value: string }) {
  const tone: Record<string, string> = {
    OPEN: 'bg-sky-50 text-sky-700', IN_REVIEW: 'bg-amber-50 text-amber-800', CLOSED: 'bg-slate-100 text-slate-600',
  }
  return <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${tone[value] ?? 'bg-slate-100'}`}>{value.replace('_', ' ').toLowerCase()}</span>
}

/**
 * A labelled form control. The label points at the control by id (htmlFor) instead of wrapping it,
 * so the control's accessible name is just the label: a wrapped <select> would otherwise be named
 * after all its options too. The hint is linked with aria-describedby.
 */
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactElement<{ id?: string; 'aria-describedby'?: string }> }) {
  const id = useId()
  const hintId = `${id}-hint`
  return (
    <div className="block">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">{label}</label>
      {cloneElement(children, { id, 'aria-describedby': hint ? hintId : undefined })}
      {hint && <span id={hintId} className="mt-0.5 block text-[11px] text-slate-400">{hint}</span>}
    </div>
  )
}

export const inputClass =
  'w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm focus:border-accent-600 focus:outline-none focus:ring-2 focus:ring-accent-100'

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-400">{children}</p>
}

export function KeyValue({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(7rem,auto)_1fr] gap-x-3 gap-y-1 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-slate-500">{k}</dt>
          <dd className="break-all text-slate-800">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
