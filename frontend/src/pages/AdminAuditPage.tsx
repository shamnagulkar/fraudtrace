import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { endpoints } from '../api/endpoints'
import { Banner, Button, Card, Empty, Field, inputClass, Spinner } from '../components/ui'
import { appTime } from '../lib/format'

const ACTIONS = ['LOGIN_SUCCESS', 'LOGIN_FAILURE', 'ACCESS_DENIED', 'CASE_CREATE', 'CASE_VIEW', 'CASE_UPDATE', 'TRACE_RUN',
  'TRACE_SENSITIVITY', 'NOTE_ADD', 'MESSAGE_ADD', 'DECISION_SET', 'REPORT_GENERATE', 'USER_CREATE', 'USER_UPDATE', 'USER_DISABLE', 'USER_ENABLE']
const SIZE = 50

/** S6 Admin: audit log, newest first. */
export default function AdminAuditPage() {
  const [form, setForm] = useState({ user: '', action: '', from: '', to: '' })
  const [filters, setFilters] = useState(form)
  const [page, setPage] = useState(0)
  const toIso = (v: string) => (v ? new Date(v).toISOString() : undefined)
  const q = useQuery({
    queryKey: ['audit', filters, page],
    queryFn: () => endpoints.audit({ user: filters.user || undefined, action: filters.action || undefined,
      from: toIso(filters.from), to: toIso(filters.to), page, size: SIZE }),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); setPage(0); setFilters(form) }
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / SIZE)) : 1

  return (
    <Card title={<>Audit log {q.data && <span className="font-normal text-slate-400">· {q.data.total} entries</span>}</>}>
      <form onSubmit={submit} className="mb-3 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Field label="User"><input className={inputClass} value={form.user} onChange={(e) => setForm({ ...form, user: e.target.value })} /></Field>
        <Field label="Action">
          <select className={inputClass} value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })}>
            <option value="">All</option>{ACTIONS.map((a) => <option key={a}>{a}</option>)}
          </select>
        </Field>
        <Field label="From"><input className={inputClass} type="datetime-local" value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} /></Field>
        <Field label="To"><input className={inputClass} type="datetime-local" value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} /></Field>
        <div className="flex items-end"><Button variant="primary" type="submit">Filter</Button></div>
      </form>
      {q.isLoading && <Spinner />}
      {q.error && <Banner tone="error">{q.error.message}</Banner>}
      {q.data && q.data.items.length === 0 && <Empty>No entries.</Empty>}
      {q.data && q.data.items.length > 0 && (
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="py-2 pr-3 font-medium">Time</th><th className="pr-3 font-medium">User</th><th className="pr-3 font-medium">Action</th>
              <th className="pr-3 font-medium">Entity</th><th className="pr-3 font-medium">Result</th><th className="pr-3 font-medium">Details</th><th className="font-medium">IP</th></tr>
          </thead>
          <tbody>
            {q.data.items.map((a) => (
              <tr key={a.id} className="border-b border-slate-100 align-top [&>td]:py-1.5">
                <td className="pr-3 whitespace-nowrap text-slate-500">{appTime(a.createdAt)}</td>
                <td className="pr-3">{a.username ?? '—'}</td>
                <td className="pr-3 font-mono text-xs">{a.action}</td>
                <td className="pr-3 whitespace-nowrap text-slate-600">{a.entityType ? `${a.entityType.toLowerCase().replace('_', ' ')} ${a.entityId ?? ''}` : '—'}</td>
                <td className="pr-3">{a.success ? <span className="text-emerald-700">ok</span> : <span className="text-red-700">failed</span>}</td>
                <td className="pr-3 font-mono text-xs break-all text-slate-500">{a.detailsJson ?? ''}</td>
                <td className="text-xs text-slate-400">{a.ip}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {q.data && pages > 1 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-xs text-slate-500">
          <Button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
          Page {page + 1} of {pages}
          <Button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </Card>
  )
}
