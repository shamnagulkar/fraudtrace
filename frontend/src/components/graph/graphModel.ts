/**
 * Turns a TraceResult into graph elements (pure function, no Cytoscape here, so it is unit-tested).
 *
 * Rules (05_UI "Graph rules"):
 * - The victim (sender of the reported payment) is a grey root node; v0 is hop 1.
 * - Node size ~ attributed amount still held; edge width ~ attributed amount; edge colour = risk band.
 * - Exits are dashed. Money returned to the victim points back to the victim node in its own colour.
 *   Other exits are summed per (account, exit type) into one dashed edge to a small marker node.
 * - Above maxNodes accounts: keep the topN accounts by amount (plus v0 and any expanded ones); every
 *   other account joins a "+N smaller branches" group under its nearest visible ancestor. A group
 *   can be expanded. Amounts on edges into a group are summed, so no money disappears from view.
 */
import type { TraceResult } from '../../api/types'
import { EXIT_LABEL, riskBand, RISK_COLOURS, shortUsd } from '../../lib/format'

export const RETURNED_COLOUR = '#7c3aed'

export type NodeKind = 'victim' | 'account' | 'group' | 'exit'
export interface GNode {
  id: string; kind: NodeKind; label: string; account?: string; hop: number; held: number; size: number
  members?: string[]; isEntry?: boolean
}
export type EdgeKind = 'source' | 'traced' | 'group' | 'exit' | 'returned'
export interface GEdge {
  id: string; kind: EdgeKind; source: string; target: string; txIds: number[]; attributed: number; observed: number
  ts: string; width: number; colour: string; dashed: boolean; label: string; score: number | null; exitStatus?: string
}
export interface GraphModel { nodes: GNode[]; edges: GEdge[]; grouped: boolean; hiddenAccounts: number }

export const nodeId = (account: string) => `acct:${account}`

const sqrtScale = (max: number, lo: number, hi: number) => (v: number) =>
  max <= 0 ? lo : lo + (hi - lo) * Math.sqrt(Math.max(0, v) / max)

export function buildGraph(
  result: TraceResult,
  scores: Map<number, number | null>,
  expanded: Set<string>,
  maxNodes: number,
  topN: number,
): GraphModel {
  const entry = result.source.to_account
  const victim = result.source.from_account
  const byAccount = new Map(result.nodes.map((n) => [n.account, n]))
  const moneyEdges = result.edges

  // --- which accounts are visible
  let visible: Set<string>
  if (result.nodes.length <= maxNodes) {
    visible = new Set(result.nodes.map((n) => n.account))
  } else {
    const ranked = [...result.nodes].sort((a, b) =>
      Math.max(b.received_attributed_usd, b.held_attributed_usd) - Math.max(a.received_attributed_usd, a.held_attributed_usd)
      || a.account.localeCompare(b.account))
    visible = new Set(ranked.slice(0, topN).map((n) => n.account))
    visible.add(entry)
    expanded.forEach((a) => byAccount.has(a) && visible.add(a))
  }

  // --- hidden account -> its group (the nearest visible ancestor along the largest incoming edge)
  const parent = new Map<string, string>()
  const bestIn = new Map<string, number>()
  for (const e of moneyEdges) {
    if (e.to === entry || !byAccount.has(e.to)) continue
    if (e.attributed_usd > (bestIn.get(e.to) ?? -1)) {
      bestIn.set(e.to, e.attributed_usd)
      parent.set(e.to, e.from)
    }
  }
  const groupOf = new Map<string, string>()
  for (const n of result.nodes) {
    if (visible.has(n.account)) continue
    let a = n.account
    const seen = new Set<string>()
    while (!visible.has(a) && parent.has(a) && !seen.has(a)) { seen.add(a); a = parent.get(a)! }
    const anchor = visible.has(a) ? a : entry
    groupOf.set(n.account, `group:${anchor}`)
  }
  const endpoint = (account: string) =>
    visible.has(account) ? nodeId(account) : groupOf.get(account) ?? nodeId(account)

  // --- nodes
  const nodes: GNode[] = [{ id: nodeId(victim), kind: 'victim', label: `Victim\n${victim}`, account: victim, hop: 0, held: 0, size: 26 }]
  const maxHeld = Math.max(0, ...result.nodes.map((n) => n.held_attributed_usd))
  const sizeOf = sqrtScale(maxHeld, 22, 64)
  for (const n of result.nodes) {
    if (!visible.has(n.account)) continue
    nodes.push({ id: nodeId(n.account), kind: 'account', account: n.account, hop: n.hop, held: n.held_attributed_usd,
      size: sizeOf(n.held_attributed_usd), isEntry: n.account === entry,
      label: `${n.account}\nheld ${shortUsd(n.held_attributed_usd)}` })
  }
  const groups = new Map<string, string[]>()
  groupOf.forEach((g, account) => groups.set(g, [...(groups.get(g) ?? []), account]))
  groups.forEach((members, id) => {
    const held = members.reduce((s, a) => s + byAccount.get(a)!.held_attributed_usd, 0)
    nodes.push({ id, kind: 'group', hop: Math.min(...members.map((a) => byAccount.get(a)!.hop)), held,
      size: Math.max(28, sizeOf(held)), members: [...members].sort(),
      label: `+${members.length} smaller branches\nheld ${shortUsd(held)}` })
  })

  // --- money edges (SOURCE and TRACED); edges touching a group are summed per (from, to)
  const maxAttr = Math.max(0, ...moneyEdges.map((e) => e.attributed_usd), ...result.exit_edges.map((e) => e.attributed_usd))
  const widthOf = sqrtScale(maxAttr, 1, 10)
  const colourOf = (score: number | null) => RISK_COLOURS[riskBand(score)]
  const maxScore = (ids: number[]) => {
    const s = ids.map((id) => scores.get(id)).filter((v): v is number => typeof v === 'number')
    return s.length ? Math.max(...s) : null
  }
  const edges: GEdge[] = []
  const merged = new Map<string, GEdge>()
  for (const e of moneyEdges) {
    const source = e.status === 'SOURCE' ? nodeId(victim) : endpoint(e.from)
    const target = endpoint(e.to)
    if (source === target) continue                               // inside one group
    const grouped = source.startsWith('group:') || target.startsWith('group:')
    if (!grouped) {
      const score = scores.get(e.tx_id) ?? null
      edges.push({ id: `tx:${e.tx_id}`, kind: e.status === 'SOURCE' ? 'source' : 'traced', source, target, txIds: [e.tx_id],
        attributed: e.attributed_usd, observed: e.observed_usd, ts: e.ts, width: widthOf(e.attributed_usd),
        colour: colourOf(score), dashed: false, label: shortUsd(e.attributed_usd), score })
      continue
    }
    const key = `${source}->${target}`
    const m = merged.get(key) ?? { id: `grp:${key}`, kind: 'group' as const, source, target, txIds: [], attributed: 0,
      observed: 0, ts: e.ts, width: 1, colour: '', dashed: false, label: '', score: null }
    m.txIds.push(e.tx_id)
    m.attributed += e.attributed_usd
    m.observed += e.observed_usd
    if (e.ts < m.ts) m.ts = e.ts
    merged.set(key, m)
  }

  // --- exits, summed per (from endpoint, exit type)
  for (const x of result.exit_edges) {
    const source = endpoint(x.from)
    const returned = x.status === 'EXIT_RETURNED_TO_VICTIM'
    const target = returned ? nodeId(victim) : `exit:${x.status}:${source}`
    const key = `${source}->${target}`
    const m = merged.get(key) ?? { id: `exit:${key}`, kind: returned ? 'returned' as const : 'exit' as const, source, target,
      txIds: [], attributed: 0, observed: 0, ts: x.ts, width: 1, colour: '', dashed: true, label: '', score: null,
      exitStatus: x.status }
    m.txIds.push(x.tx_id)
    m.attributed += x.attributed_usd
    m.observed += x.observed_usd
    if (x.ts < m.ts) m.ts = x.ts
    merged.set(key, m)
    if (!returned && !nodes.some((n) => n.id === target)) {
      nodes.push({ id: target, kind: 'exit', hop: 0, held: 0, size: 12, label: EXIT_LABEL[x.status] })
    }
  }
  merged.forEach((m) => {
    m.score = maxScore(m.txIds)
    m.width = widthOf(m.attributed)
    m.colour = m.kind === 'returned' ? RETURNED_COLOUR : colourOf(m.score)
    m.label = m.txIds.length > 1 ? `${shortUsd(m.attributed)} (${m.txIds.length} tx)` : shortUsd(m.attributed)
    edges.push(m)
  })

  return { nodes, edges, grouped: groups.size > 0, hiddenAccounts: groupOf.size }
}

/** Element ids to highlight for a pattern: its accounts and the edges that carry its transactions. */
export function patternElements(model: GraphModel, accounts: string[], txIds: number[]): Set<string> {
  const ids = new Set<string>()
  const acc = new Set(accounts.map(nodeId))
  model.nodes.forEach((n) => {
    if (acc.has(n.id) || (n.members && n.members.some((m) => acc.has(nodeId(m))))) ids.add(n.id)
  })
  const tx = new Set(txIds)
  model.edges.forEach((e) => { if (e.txIds.some((t) => tx.has(t))) ids.add(e.id) })
  return ids
}
