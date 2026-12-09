import { useState } from 'react'
import { Link } from 'react-router'
import type { ReportDto } from '../api/types'
import { appTime, METHOD_LABEL } from '../lib/format'
import { Banner, Empty } from './ui'

/** S5: created, case, trace run, reviewed?, SHA-256 (short), Download. */
export default function ReportsTable({ reports, onDownload, showCase = true }: {
  reports: ReportDto[]; onDownload: (r: ReportDto) => Promise<void>; showCase?: boolean
}) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  if (reports.length === 0) return <Empty>{showCase
    ? 'No reports yet. Open a case, run a trace and press "Generate report".'
    : 'No reports for this case yet. Run a trace and press "Generate report".'}</Empty>
  async function download(r: ReportDto) {
    setError(null)
    setBusy(r.id)
    try {
      await onDownload(r)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Download failed')
    } finally {
      setBusy(null)
    }
  }
  return (
    <div>
      {error && <div className="mb-2"><Banner tone="error">{error}</Banner></div>}
      <table className="w-full text-left text-sm">
        <thead className="text-xs uppercase tracking-wide text-slate-500">
          <tr className="border-b border-slate-200">
            <th className="py-1.5 font-medium">Created</th>
            {showCase && <th className="font-medium">Case</th>}
            <th className="font-medium">Trace run</th><th className="font-medium">Review status</th>
            <th className="font-medium">SHA-256</th><th className="font-medium">By</th><th />
          </tr>
        </thead>
        <tbody>
          {reports.map((r) => (
            <tr key={r.id} className="border-b border-slate-100">
              <td className="py-1.5 text-slate-600">{appTime(r.createdAt)}</td>
              {showCase && <td><Link className="font-medium text-accent-700 hover:underline" to={`/cases/${r.caseId}?run=${r.traceRunId}`}>{r.caseRef}</Link></td>}
              <td className="text-slate-600">#{r.traceRunId}{r.method ? ` ${METHOD_LABEL[r.method]}` : ''}</td>
              <td>{r.reviewed
                ? <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-xs font-medium text-emerald-700">Reviewed</span>
                : <span className="rounded bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800">NOT REVIEWED</span>}</td>
              <td><code className="text-xs text-slate-600" title={r.sha256}>{r.sha256.slice(0, 12)}…</code></td>
              <td className="text-slate-600">{r.generatedBy}</td>
              <td className="text-right">
                <button className="text-sm font-medium text-accent-700 hover:underline disabled:text-slate-400" disabled={busy === r.id}
                  onClick={() => download(r)} aria-label={`Download report ${r.id}`}>{busy === r.id ? 'Downloading…' : 'Download PDF'}</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
