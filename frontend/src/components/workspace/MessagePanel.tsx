import { useState, type FormEvent, type ReactNode } from 'react'
import type { MessageAnalysis, MessageDto } from '../../api/types'
import { appTime } from '../../lib/format'
import { Banner, Button, inputClass } from '../ui'

const IDENTIFIER_LABEL: Record<string, string> = { URL: 'Link', PHONE: 'Phone number', UPI_ID: 'UPI ID', ACCOUNT_NUMBER: 'Account-like number' }
const BAND_LABEL: Record<string, string> = { LIKELY_SCAM: 'likely spam/scam', UNCLEAR: 'unclear', LIKELY_GENUINE: 'likely genuine' }

const Heading = ({ n, children }: { n: number; children: ReactNode }) => (
  <h4 className="mt-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{n}. {children}</h4>
)

/**
 * The checker's analysis, in the order agreed with the team (D52): (1) scam cues, (2) identifiers
 * mentioned in the message, (3) the spam-likelihood score last, with its caveat.
 */
export function MessageAnalysisView({ a }: { a: MessageAnalysis }) {
  return (
    <div className="text-xs">
      <Heading n={1}>Scam cues</Heading>
      {a.cues.length === 0 ? <p className="text-slate-400">None found.</p> : (
        <ul className="space-y-0.5">
          {a.cues.map((c) => <li key={c.code}><strong className="text-slate-700">{c.description}</strong> <span className="text-slate-500">“{c.evidence}”</span></li>)}
        </ul>
      )}
      <Heading n={2}>Identifiers mentioned in the message</Heading>
      {a.identifiers.length === 0 ? <p className="text-slate-400">None found.</p> : (
        <ul className="space-y-0.5">
          {a.identifiers.map((x) => <li key={x.type + x.value}><span className="text-slate-500">{IDENTIFIER_LABEL[x.type] ?? x.type}:</span> <span className="font-mono">{x.value}</span></li>)}
        </ul>
      )}
      <p className="mt-0.5 text-[11px] text-slate-400">Not matched to the trace automatically: compare them with the accounts yourself.</p>
      <Heading n={3}>{a.score_title}</Heading>
      <p><strong className="text-slate-700">{a.score.toFixed(2)}</strong> · {BAND_LABEL[a.score_band] ?? a.score_band}</p>
      <p className="text-slate-500">Top contributing words: {a.top_terms.length === 0 ? 'none' : a.top_terms.map((t) => `${t.term} (${t.weight > 0 ? '+' : ''}${t.weight.toFixed(2)})`).join(', ')}</p>
      <p className="mt-1 text-[11px] text-slate-400">Checker {a.checker_version}. {a.note}</p>
    </div>
  )
}

const NotAvailable = ({ children }: { children: ReactNode }) => (
  <div className="rounded border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-500"><strong className="text-slate-600">NOT AVAILABLE</strong> · {children}</div>
)

/**
 * Optional O1: messages the victim received, pasted by the investigator. A message is attached to
 * the case only; nothing here links it to a transaction (TC15). Append-only, like notes.
 */
export default function MessagePanel({ messages, onAdd }: { messages: MessageDto[]; onAdd: (text: string) => Promise<void> }) {
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    setError(null)
    try {
      await onAdd(text.trim())
      setText('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save the message')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-3">
      {messages.length === 0 && <NotAvailable>No message supplied by the victim is attached to this case. This is not evidence either way.</NotAvailable>}
      {messages.map((m) => (
        <article key={m.id} aria-label={`Message ${m.id}`} className="rounded-md border border-slate-200 p-2">
          <div className="text-[11px] text-slate-500">Victim-supplied · added by {m.addedBy} · {appTime(m.createdAt)}</div>
          <blockquote className="my-1 whitespace-pre-wrap border-l-2 border-slate-300 pl-2 text-slate-700">{m.text}</blockquote>
          {m.analysis ? <MessageAnalysisView a={m.analysis} />
            : <NotAvailable>Analysis not available{m.analysisProblem ? `: ${m.analysisProblem}` : ''}. The message itself is still evidence.</NotAvailable>}
        </article>
      ))}
      <form onSubmit={submit} className="space-y-2">
        <textarea aria-label="Paste message the victim received" className={`${inputClass} h-20`} maxLength={2000} value={text}
          onChange={(e) => setText(e.target.value)} placeholder="Paste message the victim received…" />
        {error && <Banner tone="error">{error}</Banner>}
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] text-slate-400">Attached to this case, not to a transaction. Cannot be edited or deleted.</span>
          <Button type="submit" disabled={busy || !text.trim()}>Add and analyse</Button>
        </div>
      </form>
    </div>
  )
}
