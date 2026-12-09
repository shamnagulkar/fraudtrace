import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { endpoints } from '../api/endpoints'
import type { TransactionRecord } from '../api/types'
import { Banner, Button, Card, Empty, Field, inputClass, RiskBadge, Spinner } from '../components/ui'
import { dataTime, usd } from '../lib/format'

const LIMIT = 50
const EMPTY = { bank: '', account: '', from_ts: '', to_ts: '', min_usd: '', max_usd: '' }

/** S3 New case: find the reported transaction, then open a case for it. */
export default function NewCasePage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [form, setForm] = useState(EMPTY)
  const [filters, setFilters] = useState<typeof EMPTY | null>(null)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<TransactionRecord | null>(null)
  // Selecting a row (the list can be 50 rows long) brings the "Open a case" form into view.
  const createRef = useRef<HTMLDivElement>(null)
  const summaryRef = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (!selected) return
    createRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    summaryRef.current?.focus({ preventScroll: true })
  }, [selected])
  const [summary, setSummary] = useState('')

  const search = useQuery({
    queryKey: ['tx-search', filters, offset],
    queryFn: () => endpoints.searchTransactions({ ...filters!, limit: LIMIT, offset }),
    enabled: filters !== null,
  })
  const create = useMutation({
    mutationFn: () => endpoints.createCase(selected!.tx_id, summary),
    onSuccess: (c) => { qc.invalidateQueries({ queryKey: ['cases'] }); navigate(`/cases/${c.id}`) },
  })

  function submit(e: FormEvent) {
    e.preventDefault()
    setSelected(null)
    setOffset(0)
    setFilters({ ...form })
  }
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value })

  return (
    <div className="space-y-4">
      <Card title="Find the reported transaction">
        <form onSubmit={submit} className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
          <Field label="Bank"><input className={inputClass} value={form.bank} onChange={set('bank')} placeholder="e.g. 70" /></Field>
          <Field label="Account"><input className={inputClass} value={form.account} onChange={set('account')} placeholder="e.g. 100428660" /></Field>
          <Field label="From time"><input className={inputClass} type="datetime-local" value={form.from_ts} onChange={set('from_ts')} /></Field>
          <Field label="To time"><input className={inputClass} type="datetime-local" value={form.to_ts} onChange={set('to_ts')} /></Field>
          <Field label="Min USD"><input className={inputClass} type="number" min="0" value={form.min_usd} onChange={set('min_usd')} /></Field>
          <Field label="Max USD"><input className={inputClass} type="number" min="0" value={form.max_usd} onChange={set('max_usd')} /></Field>
          <div className="flex items-end"><Button variant="primary" type="submit" className="w-full justify-center">Search</Button></div>
        </form>
        <p className="mt-2 text-xs text-slate-400">Bank and account match either side of a transfer. Times are dataset times (UTC, Sep 2022).</p>
      </Card>

      {filters && (
        <Card title={<>Results {search.data && <span className="font-normal text-slate-400">· {search.data.total.toLocaleString()} transactions</span>}</>}>
          {search.isLoading && <Spinner label="Searching…" />}
          {search.error && <Banner tone="error">{search.error.message}</Banner>}
          {search.data && search.data.items.length === 0 && <Empty>No transactions match.</Empty>}
          {search.data && search.data.items.length > 0 && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-2 pr-3 font-medium">Tx</th><th className="pr-3 font-medium">Time</th><th className="pr-3 font-medium">From</th>
                  <th className="pr-3 font-medium">To</th><th className="pr-3 text-right font-medium">Amount</th>
                  <th className="pr-3 text-right font-medium">USD</th><th className="pr-3 font-medium">Format</th><th className="pr-3 font-medium">Risk</th><th /></tr>
              </thead>
              <tbody>
                {search.data.items.map((t) => (
                  <tr key={t.tx_id}
                    className={`border-b border-slate-100 ${t.is_self_transfer ? 'text-slate-400' : 'cursor-pointer hover:bg-slate-50'} ${selected?.tx_id === t.tx_id ? 'bg-accent-50' : ''}`}
                    onClick={() => !t.is_self_transfer && setSelected(t)}
                    title={t.is_self_transfer ? 'Self-transfer: moves no money between accounts, cannot be traced' : 'Select'}>
                    <td className="py-1.5 pr-3 tabular-nums">{t.tx_id}</td>
                    <td className="pr-3">{dataTime(t.ts)}</td>
                    <td className="pr-3 font-mono text-xs">{t.from_key}</td>
                    <td className="pr-3 font-mono text-xs">{t.to_key}</td>
                    <td className="pr-3 text-right tabular-nums">{usd(t.amount_paid)} {t.payment_currency}</td>
                    <td className="pr-3 text-right tabular-nums">{usd(t.amount_usd)}</td>
                    <td className="pr-3">{t.payment_format}</td>
                    <td className="pr-3"><RiskBadge score={t.risk_score} status={t.risk_score_status} /></td>
                    <td className="text-right">
                      {t.is_self_transfer
                        ? <span className="text-xs">self-transfer</span>
                        : <button type="button" className="text-xs font-medium text-accent-700 hover:underline" aria-label={`Select transaction ${t.tx_id}`}
                          onClick={(e) => { e.stopPropagation(); setSelected(t) }}>{selected?.tx_id === t.tx_id ? 'Selected' : 'Select'}</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {search.data && search.data.total > LIMIT && (
            <div className="mt-3 flex items-center justify-end gap-2 text-xs text-slate-500">
              <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Previous</Button>
              {offset + 1}–{Math.min(offset + LIMIT, search.data.total)} of {search.data.total.toLocaleString()}
              <Button disabled={offset + LIMIT >= search.data.total} onClick={() => setOffset(offset + LIMIT)}>Next</Button>
            </div>
          )}
        </Card>
      )}

      {selected && (
        <div ref={createRef}><Card title={`Open a case for transaction ${selected.tx_id}`}>
          <div className="space-y-3">
            <p className="text-slate-600">{dataTime(selected.ts)} · {selected.from_key} → {selected.to_key} · {usd(selected.amount_usd)} USD</p>
            <Field label="Complaint summary" hint="What the customer reported, in neutral words (max 1000 characters).">
              <textarea ref={summaryRef} className={`${inputClass} h-20`} maxLength={1000} value={summary} onChange={(e) => setSummary(e.target.value)} />
            </Field>
            {create.error && <Banner tone="error">{create.error.message}</Banner>}
            <Button variant="primary" disabled={create.isPending} onClick={() => create.mutate()}>
              {create.isPending ? 'Creating…' : 'Create case'}
            </Button>
          </div>
        </Card></div>
      )}
    </div>
  )
}
