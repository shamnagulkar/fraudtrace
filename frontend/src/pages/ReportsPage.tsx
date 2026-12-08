import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { endpoints } from '../api/endpoints'
import ReportsTable from '../components/ReportsTable'
import { Banner, Button, Card, Spinner } from '../components/ui'

const SIZE = 20

/** S5 Reports: every generated report PDF, newest first. */
export default function ReportsPage() {
  const [page, setPage] = useState(0)
  const q = useQuery({ queryKey: ['reports', page], queryFn: () => endpoints.reports(page, SIZE) })
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / SIZE)) : 1
  return (
    <Card title={`Reports${q.data ? ` · ${q.data.total}` : ''}`}>
      <p className="mb-3 text-xs text-slate-500">
        Each PDF is stored with its SHA-256 fingerprint, which is checked again on every download. A report made before
        any decision is marked NOT REVIEWED.
      </p>
      {q.isLoading && <Spinner />}
      {q.error && <Banner tone="error">{q.error.message}</Banner>}
      {q.data && <ReportsTable reports={q.data.items} onDownload={endpoints.downloadReport} />}
      {pages > 1 && (
        <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">
          <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page + 1} of {pages}</span>
          <Button variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </Card>
  )
}
