import { useState, type FormEvent } from 'react'
import type { NoteDto } from '../../api/types'
import { appTime } from '../../lib/format'
import { Banner, Button, inputClass } from '../ui'

/** Append-only notes: they can be added, never edited or deleted. */
export default function NotesPanel({ notes, onAdd }: { notes: NoteDto[]; onAdd: (body: string) => Promise<void> }) {
  const [body, setBody] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!body.trim()) return
    setBusy(true)
    setError(null)
    try {
      await onAdd(body.trim())
      setBody('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save the note')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div>
      <ul className="mb-3 max-h-56 space-y-2 overflow-y-auto">
        {notes.length === 0 && <li className="text-xs text-slate-400">No notes yet.</li>}
        {notes.map((n) => (
          <li key={n.id} className="rounded-md bg-slate-50 px-2.5 py-1.5">
            <div className="text-[11px] text-slate-500">{n.author} · {appTime(n.createdAt)}</div>
            <div className="whitespace-pre-wrap text-slate-700">{n.body}</div>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="space-y-2">
        <textarea aria-label="New note" className={`${inputClass} h-16`} maxLength={5000} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a note…" />
        {error && <Banner tone="error">{error}</Banner>}
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-slate-400">Notes cannot be edited or deleted.</span>
          <Button type="submit" disabled={busy || !body.trim()}>Add note</Button>
        </div>
      </form>
    </div>
  )
}
