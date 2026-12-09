import type { TraceRun } from '../api/types'

/**
 * The engine never sees messages (TC15), so its "Victim-supplied message" check is always NOT AVAILABLE.
 * If a person attached a message to the case, that one row is filled in from the case (D52).
 */
export function withCaseMessages(ec: TraceRun['result']['evidence_completeness'], messageCount: number) {
  if (messageCount === 0) return ec
  let added = 0
  const checks = ec.checks.map((c) => {
    if (c.name !== 'Victim-supplied message' || c.status !== 'NOT_AVAILABLE') return c
    added = 1
    return { ...c, status: 'YES', detail: `${messageCount} attached to the case (not to a transaction)` }
  })
  const [present, total] = ec.score.split('/').map(Number)
  return { checks, score: added ? `${present + added}/${total}` : ec.score }
}
