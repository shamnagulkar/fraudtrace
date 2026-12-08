import { RISK_BANDS } from '../config'

export const usd = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** Short form for graph labels: 950, 10.0k, 1.25M. */
export function shortUsd(v: number): string {
  const a = Math.abs(v)
  if (a >= 1e6) return `${(v / 1e6).toFixed(2)}M`
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}k`
  return v.toFixed(0)
}

/** Dataset times are UTC without a zone (02 §6): show them as written, e.g. 2022-09-03 10:15. */
export const dataTime = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 16) : '—')

/** App times (created at, ...) are real instants: show them in the user's local time. */
export const appTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '—'

export type RiskBand = 'high' | 'medium' | 'low' | 'none'

export function riskBand(score: number | null | undefined): RiskBand {
  if (score === null || score === undefined) return 'none'
  if (score > RISK_BANDS.highFrom) return 'high'
  if (score >= RISK_BANDS.mediumFrom) return 'medium'
  return 'low'
}

export const RISK_COLOURS: Record<RiskBand, string> = {
  high: '#c0392b', medium: '#c28a1b', low: '#3f8f6b', none: '#94a3b8',
}

export const METHOD_LABEL: Record<string, string> = {
  PROPORTIONAL: 'Proportional', FIFO: 'FIFO', SUSPECTED_FIRST: 'Suspected-first',
}

export const OUTCOME_LABEL: Record<string, string> = {
  ESCALATE: 'Escalate', NO_FURTHER_ACTION: 'No further action', NEEDS_MORE_INFO: 'Needs more info',
}

export const EXIT_LABEL: Record<string, string> = {
  EXIT_RETURNED_TO_VICTIM: 'Returned to victim',
  EXIT_HOP_LIMIT: 'Left at hop limit',
  EXIT_BELOW_THRESHOLD: 'Below follow threshold',
  EXIT_SIZE_CAP: 'Left at size cap',
}

/** Pattern types as plain words. */
export const PATTERN_LABEL = (t: string) => t.replace(/_/g, ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase())
