import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { endpoints } from '../api/endpoints'
import { Banner, Button, Card, Empty, inputClass, primaryLinkClass, RiskBadge, Spinner, StatusPill } from '../components/ui'
import { appTime, METHOD_LABEL, OUTCOME_LABEL, usd } from '../lib/format'

const PAGE_SIZE = 20

/** S2 Case queue: highest source risk first by default. */
export default function CaseQueuePage() {
  const navigate = useNavigate()
  const [status, setStatus] = useState('')
  const [origin, setOrigin] = useState('')
  const [sort, setSort] = useState('risk')
  const [page, setPage] = useState(0)
  const q = useQuery({
    queryKey: ['cases', status, origin, sort, page],
    queryFn: () => endpoints.cases({ status, origin, sort, page, size: PAGE_SIZE }),
  })
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / PAGE_SIZE)) : 1
  const select = (setter: (v: string) => void) => (e: React.ChangeEvent<HTMLSelectElement>) => { setter(e.target.value); setPage(0) }

  return (
    <Card
      title={<>Case queue {q.data && <span className="font-normal text-slate-400">· {q.data.total} cases</span>}</>}
      actions={<Link to="/cases/new" className={primaryLinkClass}>New case</Link>}
    >
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <label className="text-xs text-slate-600">Status
          <select className={`${inputClass} mt-1 w-36`} value={status} onChange={select(setStatus)}>
            <option value="">All</option><option value="OPEN">Open</option><option value="IN_REVIEW">In review</option><option value="CLOSED">Closed</option>
          </select>
        </label>
        <label className="text-xs text-slate-600">Origin
          <select className={`${inputClass} mt-1 w-44`} value={origin} onChange={select(setOrigin)}>
            <option value="">All</option><option value="SIMULATED_COMPLAINT">Simulated complaint</option><option value="MANUAL">Manual</option>
          </select>
        </label>
        <label className="text-xs text-slate-600">Sort by
          <select className={`${inputClass} mt-1 w-44`} value={sort} onChange={select(setSort)}>
            <option value="risk">Source risk score</option><option value="date">Newest first</option>
          </select>
        </label>
      </div>
      {q.isLoading && <Spinner label="Loading cases…" />}
      {q.error && <Banner tone="error">{q.error.message}</Banner>}
      {q.data && q.data.items.length === 0 && <Empty>No cases match these filters.</Empty>}
      {q.data && q.data.items.length > 0 && (
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="py-2 pr-3 font-medium">Case</th><th className="pr-3 font-medium">Status</th>
              <th className="pr-3 font-medium">Created</th><th className="pr-3 text-right font-medium">Source amount (USD)</th>
              <th className="pr-3 font-medium">Source risk</th><th className="pr-3 font-medium">Last trace</th>
              <th className="pr-3 font-medium">Decision</th><th className="font-medium">Assigned</th>
            </tr>
          </thead>
          <tbody>
            {q.data.items.map((c) => (
              <tr key={c.id} className="cursor-pointer border-b border-slate-100 hover:bg-slate-50" onClick={() => navigate(`/cases/${c.id}`)}>
                <td className="py-2 pr-3 font-medium text-accent-700"><Link to={`/cases/${c.id}`}>{c.caseRef}</Link></td>
                <td className="pr-3"><StatusPill value={c.status} /></td>
                <td className="pr-3 text-slate-500">{appTime(c.createdAt)}</td>
                <td className="pr-3 text-right tabular-nums">{usd(c.sourceAmountUsd)}</td>
                <td className="pr-3"><RiskBadge score={c.sourceRiskScore} /></td>
                <td className="pr-3 text-slate-600">{c.lastTrace ? `${METHOD_LABEL[c.lastTrace.method]} · ${c.lastTrace.accounts} accounts` : '—'}</td>
                <td className="pr-3 text-slate-600">{c.decision ? OUTCOME_LABEL[c.decision] : <span className="text-slate-400">not reviewed</span>}</td>
                <td className="text-slate-600">{c.assignedTo ?? '—'}</td>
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
