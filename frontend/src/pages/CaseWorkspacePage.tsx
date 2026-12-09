import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { endpoints, type TraceParamsInput } from '../api/endpoints'
import type { CaseDetail, ReportDto, SensitivityResponse, TraceRun, TraceRunSummary } from '../api/types'
import ReportsTable from '../components/ReportsTable'
import { useAuth } from '../auth/AuthContext'
import EvidencePanel from '../components/evidence/EvidencePanel'
import Legend from '../components/graph/Legend'
import TraceGraph, { type GraphSelection } from '../components/graph/TraceGraph'
import { buildGraph, nodeId, patternElements } from '../components/graph/graphModel'
import { Banner, Button, Card, SourceRisk, Spinner, StatusPill } from '../components/ui'
import MoneyNow from '../components/workspace/MoneyNow'
import DecisionForm from '../components/workspace/DecisionForm'
import MessagePanel from '../components/workspace/MessagePanel'
import NotesPanel from '../components/workspace/NotesPanel'
import ParametersPanel from '../components/workspace/ParametersPanel'
import SensitivityTable from '../components/workspace/SensitivityTable'
import Timeline from '../components/workspace/Timeline'
import { GRAPH_MAX_NODES, GRAPH_TOP_N } from '../config'
import { appTime, originalAmount, usd } from '../lib/format'

/** Shows seconds since a trace started, so a long trace does not look frozen. */
function Elapsed({ label }: { label: string }) {
  const [start] = useState(() => Date.now())
  const [now, setNow] = useState(start)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 250); return () => clearInterval(t) }, [])
  return <Spinner label={`${label} ${((now - start) / 1000).toFixed(1)} s`} />
}

const toSummary = (r: TraceRun, createdBy: string): TraceRunSummary => ({
  id: r.id, method: r.method, totalAttributedHeldUsd: r.totalAttributedHeldUsd, accounts: r.accounts, edges: r.edges,
  truncated: r.truncated, dataVersion: r.dataVersion, engineVersion: r.engineVersion, modelVersion: r.modelVersion,
  createdBy, createdAt: r.createdAt,
})

/** S4 Case workspace. */
export default function CaseWorkspacePage() {
  const caseId = Number(useParams().id)
  const { user } = useAuth()
  const qc = useQueryClient()
  const [search, setSearch] = useSearchParams()
  // Opening the case is audited (CASE_VIEW) by the backend; the page then updates its cache
  // from each action's answer instead of re-fetching, so one visit = one CASE_VIEW row.
  const caseQ = useQuery({ queryKey: ['case', caseId], queryFn: () => endpoints.case(caseId), staleTime: Infinity })
  const c = caseQ.data
  const runId = Number(search.get('run')) || c?.traceRuns[0]?.id || null
  const runQ = useQuery({ queryKey: ['run', runId], queryFn: () => endpoints.traceRun(runId!), enabled: runId !== null, staleTime: Infinity })
  const sourceQ = useQuery({ queryKey: ['tx', c?.sourceTxId], queryFn: () => endpoints.transaction(c!.sourceTxId), enabled: !!c, staleTime: Infinity })
  const riskQ = useQuery({ queryKey: ['risk', runId], queryFn: () => endpoints.risk(runId!), enabled: runId !== null && runQ.isSuccess, staleTime: Infinity })

  const [selection, setSelection] = useState<GraphSelection>(null)
  const [pattern, setPattern] = useState<number | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [sensitivity, setSensitivity] = useState<SensitivityResponse | null>(null)
  // Opening another run starts with a clean view (compared during render, no effect needed).
  const [viewedRun, setViewedRun] = useState(runId)
  if (viewedRun !== runId) {
    setViewedRun(runId)
    setSelection(null)
    setPattern(null)
    setExpanded(new Set())
  }

  const scores = useMemo(() => new Map((riskQ.data?.items ?? []).map((i) => [i.tx_id, i.score])), [riskQ.data])
  const run = runQ.data
  const model = useMemo(() => (run ? buildGraph(run.result, scores, expanded, GRAPH_MAX_NODES, GRAPH_TOP_N) : null), [run, scores, expanded])
  const highlight = useMemo(() => {
    if (!model || !run || pattern === null) return null
    const p = run.result.patterns[pattern]
    return p ? patternElements(model, p.accounts, p.tx_ids) : null
  }, [model, run, pattern])

  // A transfer inside a merged edge is shown selected through the edge that carries it.
  const graphSelectedId = selection?.id.startsWith('tx:') && model
    ? model.edgeOfTx.get(Number(selection.id.slice(3))) ?? selection.id
    : selection?.id ?? null

  const patchCase = (f: (d: CaseDetail) => CaseDetail) => qc.setQueryData<CaseDetail>(['case', caseId], (d) => (d ? f(d) : d))
  const addMessage = async (text: string) => {
    const m = await endpoints.addMessage(caseId, text)
    patchCase((d) => ({ ...d, messageEvidence: [...d.messageEvidence, m] }))
  }
  const openRun = (id: number) => setSearch({ run: String(id) })
  const addRuns = (runs: TraceRun[]) => {
    runs.forEach((r) => qc.setQueryData(['run', r.id], r))
    patchCase((d) => ({ ...d, traceRuns: [...runs.map((r) => toSummary(r, user!.username)).reverse(), ...d.traceRuns] }))
    qc.invalidateQueries({ queryKey: ['cases'] })
  }
  const trace = useMutation({
    mutationFn: (p: TraceParamsInput) => endpoints.runTrace(caseId, p),
    onSuccess: (r) => { addRuns([r]); openRun(r.id) },
  })
  const sens = useMutation({
    mutationFn: (p: TraceParamsInput) => endpoints.runSensitivity(caseId, p),
    onSuccess: (s) => { addRuns(s.runs); setSensitivity(s); openRun(s.runs[0].id) },
  })
  const reportsQ = useQuery({ queryKey: ['caseReports', caseId], queryFn: () => endpoints.caseReports(caseId) })
  const report = useMutation({
    mutationFn: (traceRunId: number) => endpoints.generateReport(caseId, traceRunId),
    onSuccess: (r) => {
      qc.setQueryData<ReportDto[]>(['caseReports', caseId], (old) => [r, ...(old ?? [])])
      qc.invalidateQueries({ queryKey: ['reports'] })
    },
  })
  const update = useMutation({
    mutationFn: (body: { status?: string; assignedTo?: number | null }) => endpoints.updateCase(caseId, body),
    onSuccess: (s) => { patchCase((d) => ({ ...d, status: s.status, assignedTo: s.assignedTo })); qc.invalidateQueries({ queryKey: ['cases'] }) },
  })

  if (caseQ.isLoading) return <Spinner label="Opening case…" />
  if (caseQ.error || !c) return (
    <div className="space-y-3">
      <Banner tone="error">{caseQ.error?.message ?? 'Case not found'}</Banner>
      <Link to="/cases" className="text-sm text-accent-700 hover:underline">← Back to the case queue</Link>
    </div>
  )
  const running = trace.isPending || sens.isPending
  const actionError = trace.error ?? sens.error ?? update.error ?? report.error

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-2.5">
        <Link to="/cases" className="text-xs text-slate-500 hover:text-slate-700">← Queue</Link>
        <h1 className="text-base font-semibold text-slate-800">{c.caseRef}</h1>
        <StatusPill value={c.status} />
        <select aria-label="Case status" className="rounded-md border border-slate-300 px-2 py-1 text-xs" value={c.status}
          onChange={(e) => update.mutate({ status: e.target.value })}>
          <option value="OPEN">Open</option><option value="IN_REVIEW">In review</option><option value="CLOSED">Closed</option>
        </select>
        <span className="text-xs text-slate-500">Assigned to: <strong className="text-slate-700">{c.assignedTo ?? 'nobody'}</strong></span>
        {c.assignedTo === user?.username
          ? <Button variant="ghost" onClick={() => update.mutate({ assignedTo: null })}>Unassign</Button>
          : <Button variant="ghost" onClick={() => update.mutate({ assignedTo: user!.id })}>Assign to me</Button>}
        <div className="ml-auto flex items-center gap-3 text-xs text-slate-500">
          <span data-testid="reported-amount">Reported payment <strong className="text-slate-700">tx {c.sourceTxId}</strong> · {sourceQ.data
            ? originalAmount(sourceQ.data.amount_paid, sourceQ.data.payment_currency, sourceQ.data.amount_usd)
            : `${usd(c.sourceAmountUsd)} USD`}</span>
          <SourceRisk score={c.sourceRiskScore} />
          <Button variant="primary" disabled={!runId || report.isPending} onClick={() => report.mutate(runId!)}
            title={runId ? `PDF evidence report for trace run #${runId}` : 'Run a trace first'}>
            {report.isPending ? 'Generating…' : 'Generate report'}
          </Button>
        </div>
      </div>
      {c.complaintSummary && <p className="px-1 text-xs text-slate-500">Complaint: {c.complaintSummary} <span className="text-slate-400">· {c.origin === 'SIMULATED_COMPLAINT' ? 'simulated complaint' : 'manual case'}, opened {appTime(c.createdAt)} by {c.createdBy}</span></p>}
      {actionError && <Banner tone="error">{actionError.message}</Banner>}
      {report.data && !report.isPending && (
        <Banner tone="success">
          Report generated for run #{report.data.traceRunId}{report.data.reviewed ? '' : ' (marked NOT REVIEWED: no decision yet)'}.{' '}
          <button className="font-medium underline" onClick={() => endpoints.downloadReport(report.data!).catch((e: Error) => window.alert(e.message))}>Download PDF</button>
        </Banner>
      )}
      {run?.truncated && (
        <Banner tone="warning">
          <strong>This trace stopped at the size cap</strong> of {String(run.params.max_accounts)} accounts, so some suspected funds were not followed
          (shown as "left at size cap"). To follow them, raise <em>Max accounts</em> (up to 1000) and run the trace again.
        </Banner>
      )}

      {/* Three columns */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-[260px_minmax(0,1fr)_380px]">
        <Card className="self-start"><ParametersPanel running={running} onRun={(p) => trace.mutate(p)} onSensitivity={(p) => sens.mutate(p)}
          runs={c.traceRuns} currentRunId={runId} onOpenRun={openRun} /></Card>

        <div className="min-w-0 space-y-3">
          {run && !running && <MoneyNow run={run} onSelectAccount={(a) => setSelection({ kind: 'node', id: nodeId(a) })} />}
          <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2 text-xs text-slate-500">
              <span className="font-semibold text-slate-700">Fund flow{run && ` · run #${run.id}`}</span>
              {model?.grouped && <span>{model.hiddenAccounts} smaller accounts grouped (click a grouped box to expand)</span>}
              {pattern !== null && <button className="text-accent-700 hover:underline" onClick={() => setPattern(null)}>Clear pattern highlight</button>}
            </div>
            <div className="h-[max(460px,calc(100vh-330px))]">
              {running && <div className="flex h-full items-center justify-center"><Elapsed label={sens.isPending ? 'Running 3 methods…' : 'Tracing…'} /></div>}
              {!running && !runId && <div className="flex h-full items-center justify-center text-slate-400">No trace yet: set the parameters and run a trace.</div>}
              {!running && runQ.isLoading && <div className="flex h-full items-center justify-center"><Spinner label="Loading trace…" /></div>}
              {!running && runQ.error && <div className="p-4"><Banner tone="error">{runQ.error.message}</Banner></div>}
              {!running && model && <TraceGraph model={model} selectedId={graphSelectedId} highlight={highlight} onSelect={setSelection}
                onExpandGroup={(members) => setExpanded(new Set([...expanded, ...members]))} />}
            </div>
            <Legend />
          </section>
          {sensitivity && <Card><SensitivityTable data={sensitivity} onClose={() => setSensitivity(null)} /></Card>}
          {run && run.result.edges.length > 1 && (
            <Card title="Fund-flow timeline (traced transfers by hop; dot size = attributed USD)">
              <Timeline run={run} scores={scores} selectedId={selection?.id ?? null} onSelect={(id) => setSelection({ kind: 'edge', id })} />
            </Card>
          )}
        </div>

        <section className="h-[max(600px,calc(100vh-180px))] overflow-hidden rounded-lg border border-slate-200 bg-white xl:sticky xl:top-3">
          {run && model ? (
            <EvidencePanel run={run} model={model} risk={{ data: riskQ.data, error: riskQ.error?.message ?? null, loading: riskQ.isLoading }}
              selection={selection} onSelect={setSelection} highlightedPattern={pattern} onHighlightPattern={setPattern}
              loadTransaction={endpoints.transaction} loadAccount={endpoints.account}
              messages={c.messageEvidence} onAddMessage={addMessage} />
          ) : (
            <div className="space-y-3 overflow-y-auto p-4">
              <p className="text-slate-400">Evidence appears here after a trace.</p>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Victim-supplied message</h3>
              <MessagePanel messages={c.messageEvidence} onAdd={addMessage} />
            </div>
          )}
        </section>
      </div>

      {/* Notes and decision */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        <Card title="Notes">
          <NotesPanel notes={c.notes} onAdd={async (body) => {
            const n = await endpoints.addNote(caseId, body)
            patchCase((d) => ({ ...d, notes: [...d.notes, n] }))
          }} />
        </Card>
        <Card title="Decision">
          <DecisionForm runs={c.traceRuns} currentRunId={runId} history={c.decisions} onSubmit={async (outcome, rationale, traceRunId) => {
            const d = await endpoints.decide(caseId, outcome, rationale, traceRunId)
            patchCase((x) => ({ ...x, latestDecision: d, decisions: [d, ...x.decisions] }))
            qc.invalidateQueries({ queryKey: ['cases'] })
          }} />
        </Card>
      </div>
      <Card title="Reports for this case">
        {reportsQ.data ? <ReportsTable reports={reportsQ.data} onDownload={endpoints.downloadReport} showCase={false} />
          : reportsQ.error ? <Banner tone="error">{reportsQ.error.message}</Banner> : <Spinner />}
      </Card>
    </div>
  )
}
