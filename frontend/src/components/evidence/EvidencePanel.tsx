import { useMemo, useState, type ReactNode } from 'react'
import type { AccountSummary, MessageDto, RiskItem, RiskResponse, TraceRun, TransactionRecord } from '../../api/types'
import { LIMITATIONS, RISK_BANDS } from '../../config'
import { dataTime, EXIT_LABEL, METHOD_LABEL, PATTERN_LABEL, plural, usd } from '../../lib/format'
import { withCaseMessages } from '../../lib/evidence'
import { useAsync } from '../../lib/useAsync'
import type { GraphSelection } from '../graph/TraceGraph'
import type { GEdge, GraphModel } from '../graph/graphModel'
import { Banner, Empty, KeyValue, RiskBadge, Spinner } from '../ui'
import MessagePanel from '../workspace/MessagePanel'

export type TabId = 'summary' | 'selected' | 'patterns' | 'risk' | 'message' | 'assumptions'
const TABS: [TabId, string][] = [['summary', 'Summary'], ['selected', 'Selected item'], ['patterns', 'Patterns'], ['risk', 'Risk'], ['message', 'Message'], ['assumptions', 'Assumptions']]

export interface EvidencePanelProps {
  run: TraceRun
  model: GraphModel
  risk: { data?: RiskResponse; error?: string | null; loading?: boolean }
  selection: GraphSelection
  onSelect: (s: GraphSelection) => void
  highlightedPattern: number | null
  onHighlightPattern: (i: number | null) => void
  loadTransaction: (txId: number) => Promise<TransactionRecord>
  loadAccount: (key: string) => Promise<AccountSummary>
  /** Optional O1: the case's victim-supplied messages and how to add one. */
  messages?: MessageDto[]
  onAddMessage?: (text: string) => Promise<void>
}

/** The right-hand evidence panel of the case workspace (05_UI S4). */
export default function EvidencePanel(props: EvidencePanelProps) {
  // A new selection in the graph opens the "Selected item" tab (compared during render, no effect needed).
  const [tab, setTab] = useState<TabId>(props.selection ? 'selected' : 'summary')
  const [seen, setSeen] = useState(props.selection)
  if (seen !== props.selection) {
    setSeen(props.selection)
    if (props.selection) setTab('selected')
  }
  const riskById = useMemo(() => new Map((props.risk.data?.items ?? []).map((i) => [i.tx_id, i])), [props.risk.data])

  return (
    <div className="flex h-full flex-col">
      <div role="tablist" className="flex border-b border-slate-200 px-2">
        {TABS.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
            className={`-mb-px border-b-2 px-1.5 py-2 text-xs font-medium ${tab === id ? 'border-accent-600 text-accent-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
            {label}
            {id === 'patterns' && props.run.result.patterns.length > 0 && <span className="ml-1 rounded bg-slate-100 px-1 text-[10px]">{props.run.result.patterns.length}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" className="flex-1 overflow-y-auto p-3">
        {tab === 'summary' && <SummaryTab run={props.run} messageCount={props.messages?.length ?? 0} />}
        {tab === 'selected' && <SelectedTab {...props} riskById={riskById} />}
        {tab === 'patterns' && <PatternsTab {...props} />}
        {tab === 'risk' && <RiskTab {...props} riskById={riskById} />}
        {tab === 'message' && <MessagePanel messages={props.messages ?? []} onAdd={props.onAddMessage ?? (async () => { throw new Error('Messages cannot be added here') })} />}
        {tab === 'assumptions' && <AssumptionsTab run={props.run} />}
      </div>
    </div>
  )
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="mb-4"><h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</h3>{children}</div>
)

const CHECK_TONE: Record<string, string> = {
  YES: 'text-emerald-700', NO: 'text-amber-700', ESTIMATED: 'text-sky-700', ASSUMED_ZERO: 'text-sky-700', NOT_AVAILABLE: 'text-slate-400',
}

function SummaryTab({ run, messageCount }: { run: TraceRun; messageCount: number }) {
  const s = run.result.summary
  const pct = (v: number) => (s.source_amount_usd > 0 ? ` (${((100 * v) / s.source_amount_usd).toFixed(1)}%)` : '')
  const ec = withCaseMessages(run.result.evidence_completeness, messageCount)
  return (
    <>
      <Section title="Suspected funds">
        <KeyValue rows={[
          ['Reported payment', `${usd(s.source_amount_usd)} USD`],
          ['Held in traced accounts', `${usd(s.held_in_traced_accounts_usd)}${pct(s.held_in_traced_accounts_usd)}`],
          ['Returned to victim', `${usd(s.returned_to_victim_usd)}${pct(s.returned_to_victim_usd)}`],
          ['Left at hop limit', `${usd(s.exited_hop_limit_usd)}${pct(s.exited_hop_limit_usd)}`],
          ['Below follow threshold', `${usd(s.exited_below_threshold_usd)}${pct(s.exited_below_threshold_usd)}`],
          ['Left at size cap', `${usd(s.exited_size_cap_usd)}${pct(s.exited_size_cap_usd)}`],
          ['Conservation check', <span key="c" className={s.conservation_check === 'PASS' ? 'font-medium text-emerald-700' : 'font-medium text-red-700'}>{s.conservation_check}</span>],
        ]} />
      </Section>
      <Section title="Trace">
        <KeyValue rows={[
          ['Method', METHOD_LABEL[run.method]],
          ['Accounts / transfers', `${s.accounts} / ${s.edges}`],
          ['Furthest hop', String(s.max_hop_reached)],
          ['Stopped at size cap', s.truncated ? <span key="t" className="font-medium text-amber-700">yes</span> : 'no'],
          ['Engine time', `${s.runtime_ms} ms`],
        ]} />
      </Section>
      <Section title={`Evidence completeness · ${ec.score}`}>
        <ul className="space-y-1">
          {ec.checks.map((c) => (
            <li key={c.name} className="flex justify-between gap-2">
              <span className="text-slate-600">{c.name}</span>
              <span title={c.detail ?? undefined} className={`text-xs font-medium ${CHECK_TONE[c.status] ?? ''}`}>{c.status.replace('_', ' ')}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section title={`Flags · ${run.result.flags.length}`}>
        {run.result.flags.length === 0 ? <p className="text-slate-400">None.</p> : (
          <ul className="space-y-1.5">
            {run.result.flags.slice(0, 50).map((f, i) => (
              <li key={i} className="rounded border border-slate-100 bg-slate-50 px-2 py-1 text-xs">
                <span className="font-mono text-[10px] text-slate-500">{f.code}</span>{f.account && <span className="ml-1 font-mono text-[10px]">{f.account}</span>}
                <div className="text-slate-700">{f.message}</div>
              </li>
            ))}
            {run.result.flags.length > 50 && <li className="text-xs text-slate-400">…and {run.result.flags.length - 50} more</li>}
          </ul>
        )}
      </Section>
    </>
  )
}

function SelectedTab(p: EvidencePanelProps & { riskById: Map<number, RiskItem> }) {
  const { selection, model } = p
  if (!selection) return <Empty>Click an account or a transfer in the graph.</Empty>
  if (selection.kind === 'node') {
    const node = model.nodes.find((n) => n.id === selection.id)
    if (!node) return <Empty>Not in this graph.</Empty>
    if (node.kind === 'exit') return <p className="text-slate-600">{node.label}: money that left the trace here is not followed further. Click the dashed transfer for its transactions.</p>
    if (node.kind === 'victim') return <AccountDetail {...p} account={node.account!} victim />
    return <AccountDetail {...p} account={node.account!} />
  }
  const edge = model.edges.find((e) => e.id === selection.id)
  if (!edge) {
    // one transfer of a merged edge, chosen in the timeline or the Risk tab
    const txId = Number(selection.id.replace(/^tx:/, ''))
    if (selection.id.startsWith('tx:') && model.edgeOfTx.has(txId)) return <TxDetail key={txId} {...p} txId={txId} />
    return <Empty>Not in this graph.</Empty>
  }
  return <EdgeDetail key={edge.id} {...p} edge={edge} />
}

function AccountDetail(p: EvidencePanelProps & { account: string; victim?: boolean }) {
  const node = p.run.result.nodes.find((n) => n.account === p.account)
  const summary = useAsync(() => p.loadAccount(p.account), p.account)
  return (
    <>
      <Section title={p.victim ? 'Victim account' : 'Account'}>
        <div className="mb-2 font-mono text-xs">{p.account}</div>
        {p.victim && <p className="mb-2 text-slate-600">Sender of the reported payment. It is the starting point and is never traced itself.</p>}
        {summary.loading && <Spinner />}
        {summary.error && <p className="text-xs text-slate-400">Account details not available: {summary.error}</p>}
        {summary.data && <KeyValue rows={[
          ['Bank', `${summary.data.bank}${summary.data.bank_name ? ` · ${summary.data.bank_name}` : ''}`],
          ['Entity name', summary.data.entity_name ?? '—'],
          ['Active in data', `${dataTime(summary.data.first_seen)} → ${dataTime(summary.data.last_seen)}`],
          ['All payments in', `${summary.data.in_count} · ${usd(summary.data.in_usd)} USD`],
          ['All payments out', `${summary.data.out_count} · ${usd(summary.data.out_usd)} USD`],
        ]} />}
      </Section>
      {node && (
        <Section title="In this trace">
          <KeyValue rows={[
            ['Hop', String(node.hop)],
            ['First received suspected funds', dataTime(node.first_activated_ts)],
            ['Opening balance (estimated)', `${usd(node.opening_balance_usd)} USD`],
            ['Received (attributed)', `${usd(node.received_attributed_usd)} USD`],
            ['Sent on (attributed)', `${usd(node.sent_attributed_usd)} USD`],
            ['Still held (attributed)', <strong key="h">{usd(node.held_attributed_usd)} USD</strong>],
            ['Flags', node.flags.length ? node.flags.join(', ') : 'none'],
          ]} />
        </Section>
      )}
    </>
  )
}

function EdgeDetail(p: EvidencePanelProps & { edge: GEdge; riskById: Map<number, RiskItem> }) {
  const [focus, setFocus] = useState<number | null>(p.edge.txIds.length === 1 ? p.edge.txIds[0] : null)
  if (focus !== null) {
    return (
      <>
        {p.edge.txIds.length > 1 && <button className="mb-2 text-xs text-accent-700 hover:underline" onClick={() => setFocus(null)}>← all {p.edge.txIds.length} transfers</button>}
        <TxDetail {...p} txId={focus} />
      </>
    )
  }
  const rows = p.edge.txIds.map((id) => p.run.result.edges.find((e) => e.tx_id === id) ?? p.run.result.exit_edges.find((e) => e.tx_id === id)!)
    .sort((a, b) => a.ts.localeCompare(b.ts) || a.tx_id - b.tx_id)
  return (
    <Section title={`${p.edge.txIds.length} transfers · ${usd(p.edge.attributed)} USD attributed`}>
      {p.edge.exitStatus && <p className="mb-2 text-slate-600">{EXIT_LABEL[p.edge.exitStatus]}: not followed further.</p>}
      <ul className="divide-y divide-slate-100">
        {rows.map((r) => (
          <li key={r.tx_id}>
            <button className="flex w-full items-center justify-between gap-2 py-1 text-left hover:bg-slate-50" onClick={() => setFocus(r.tx_id)}>
              <span className="tabular-nums text-accent-700">tx {r.tx_id}</span>
              <span className="text-slate-500">{dataTime(r.ts)}</span>
              <span className="tabular-nums">{usd(r.attributed_usd)}</span>
              <RiskBadge score={p.riskById.get(r.tx_id)?.score ?? null} status={p.riskById.get(r.tx_id)?.status} />
            </button>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function TxDetail(p: EvidencePanelProps & { txId: number; riskById: Map<number, RiskItem> }) {
  const traced = p.run.result.edges.find((e) => e.tx_id === p.txId)
  const exit = p.run.result.exit_edges.find((e) => e.tx_id === p.txId)
  const record = useAsync(() => p.loadTransaction(p.txId), p.txId)
  const risk = p.riskById.get(p.txId)
  const observed = traced?.observed_usd ?? exit?.observed_usd ?? 0
  const parts = traced
    ? [['attributed', traced.attributed_usd, '#2557c7'], ['unattributed', traced.unattributed_usd, '#cbd5e1'], ['unresolved', traced.unresolved_usd, '#c28a1b']] as const
    : [['attributed', exit?.attributed_usd ?? 0, '#2557c7'], ['not attributed', observed - (exit?.attributed_usd ?? 0), '#cbd5e1']] as const
  return (
    <>
      <Section title={`Transaction ${p.txId}${traced?.status === 'SOURCE' ? ' · reported payment' : exit ? ` · ${EXIT_LABEL[exit.status]}` : ''}`}>
        <div className="mb-1 flex h-3 overflow-hidden rounded bg-slate-100" aria-label="split of the observed amount">
          {parts.map(([name, v, c]) => observed > 0 && v > 0 && <div key={name} title={`${name}: ${usd(v)} USD`} style={{ width: `${(100 * v) / observed}%`, backgroundColor: c }} />)}
        </div>
        <div className="mb-3 flex flex-wrap gap-x-3 text-[11px] text-slate-600">
          <span>observed {usd(observed)}</span>
          {parts.map(([name, v, c]) => <span key={name}><span className="mr-1 inline-block h-2 w-2 rounded-sm" style={{ backgroundColor: c }} />{name} {usd(v)}</span>)}
        </div>
        {record.loading && <Spinner label="Loading the original record…" />}
        {record.error && <Banner tone="warning">Original record not available: {record.error}</Banner>}
        {record.data && <KeyValue rows={[
          ['Time', dataTime(record.data.ts)],
          ['From', `${record.data.from_bank} / ${record.data.from_account}`],
          ['To', `${record.data.to_bank} / ${record.data.to_account}`],
          ['Amount paid', `${usd(record.data.amount_paid)} ${record.data.payment_currency}`],
          ['Amount received', `${usd(record.data.amount_received)} ${record.data.receiving_currency}`],
          ['Amount in USD', usd(record.data.amount_usd)],
          ['Payment format', record.data.payment_format],
          ['Self-transfer', record.data.is_self_transfer ? 'yes' : 'no'],
        ]} />}
      </Section>
      <Section title="Risk score (supporting evidence)">
        <RiskDetail item={risk} error={p.risk.error} />
      </Section>
    </>
  )
}

function RiskDetail({ item, error }: { item?: RiskItem; error?: string | null }) {
  if (error) return <NotAvailable>{error}</NotAvailable>
  if (!item) return <NotAvailable>Not scored.</NotAvailable>
  if (item.status !== 'SCORED') return <RiskBadge score={null} status={item.status} />
  return (
    <div>
      <RiskBadge score={item.score} />
      <ol className="mt-1.5 list-decimal space-y-0.5 pl-4 text-slate-700">
        {item.top_reasons.map((r) => <li key={r.feature}>{r.text}</li>)}
        {item.top_reasons.length === 0 && <li className="list-none text-slate-400">No feature raised this score.</li>}
      </ol>
    </div>
  )
}

const NotAvailable = ({ children }: { children: ReactNode }) => (
  <div className="rounded border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-500"><strong className="text-slate-600">NOT AVAILABLE</strong> · {children}</div>
)

function PatternsTab(p: EvidencePanelProps) {
  const patterns = p.run.result.patterns
  return (
    <>
      {patterns.length === 0 && <Empty>No patterns detected in this trace.</Empty>}
      <ul className="space-y-2">
        {patterns.map((pat, i) => {
          const on = p.highlightedPattern === i
          return (
            <li key={i}>
              <button onClick={() => p.onHighlightPattern(on ? null : i)} aria-pressed={on}
                className={`w-full rounded-md border px-2.5 py-2 text-left ${on ? 'border-accent-600 bg-accent-50' : 'border-slate-200 hover:bg-slate-50'}`}>
                <div className="flex justify-between text-xs font-semibold text-slate-700">
                  <span>{PATTERN_LABEL(pat.type)}</span>
                  <span className="font-normal text-slate-400">{plural(pat.accounts.length, 'account')} · {plural(pat.tx_ids.length, 'transfer')}</span>
                </div>
                <div className="mt-0.5 text-slate-600">{pat.explanation}</div>
              </button>
            </li>
          )
        })}
      </ul>
      <p className="mt-3 border-t border-slate-100 pt-2 text-xs text-slate-500">Patterns are leads, not proof. Click one to highlight it in the graph.</p>
    </>
  )
}

function RiskTab(p: EvidencePanelProps & { riskById: Map<number, RiskItem> }) {
  const label = <p className="mb-2 rounded bg-slate-50 px-2 py-1 text-xs text-slate-600">Supporting evidence only; risk scores do not affect amounts. Colour bands (low &lt; {RISK_BANDS.mediumFrom}, high &gt; {RISK_BANDS.highFrom}) are for display, not decisions.</p>
  if (p.risk.loading) return <>{label}<Spinner label="Loading risk scores…" /></>
  if (p.risk.error) return <>{label}<NotAvailable>{p.risk.error}</NotAvailable></>
  const edges = p.run.result.edges
    .map((e) => ({ e, item: p.riskById.get(e.tx_id) }))
    .sort((a, b) => (b.item?.score ?? -1) - (a.item?.score ?? -1))
  return (
    <>
      {label}
      {p.risk.data && <p className="mb-2 text-[11px] text-slate-400">Model {p.risk.data.modelVersion}</p>}
      <ul className="space-y-2">
        {edges.map(({ e, item }) => (
          <li key={e.tx_id} className="rounded border border-slate-100 px-2 py-1.5">
            <div className="flex items-center justify-between">
              <button className="text-xs font-medium text-accent-700 hover:underline" onClick={() => p.onSelect({ kind: 'edge', id: `tx:${e.tx_id}` })}>
                tx {e.tx_id} · hop {e.hop} · {usd(e.attributed_usd)} USD
              </button>
              <RiskBadge score={item?.score ?? null} status={item?.status} />
            </div>
            {item?.status === 'SCORED' && item.top_reasons.length > 0 && (
              <ul className="mt-1 list-disc pl-4 text-xs text-slate-600">{item.top_reasons.map((r) => <li key={r.feature}>{r.text}</li>)}</ul>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}

function AssumptionsTab({ run }: { run: TraceRun }) {
  const p = run.params as Record<string, unknown>
  return (
    <>
      <Section title="Parameters used">
        <KeyValue rows={[
          ['Method', METHOD_LABEL[String(p.method)] ?? String(p.method)],
          ['Window', `${p.window_hours} h`], ['Hop limit', String(p.hop_limit)],
          ['Follow threshold', `${usd(Number(p.min_follow_usd))} USD`], ['Max accounts', String(p.max_accounts)],
          ['Opening balance', String(p.opening_balance_mode).toLowerCase()],
        ]} />
      </Section>
      <Section title="Assumptions of this trace">
        <ul className="list-disc space-y-1 pl-4 text-slate-700">{run.result.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
      </Section>
      <Section title="Limitations">
        <ul className="list-disc space-y-1 pl-4 text-slate-600">{LIMITATIONS.map((l) => <li key={l}>{l}</li>)}</ul>
      </Section>
      <Section title="Versions">
        <KeyValue rows={[['Data', <span key="d" className="font-mono text-[11px]">{run.dataVersion}</span>], ['Engine', run.engineVersion], ['Risk model', run.modelVersion ?? 'NOT AVAILABLE']]} />
      </Section>
    </>
  )
}
