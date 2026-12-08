import { describe, expect, it } from 'vitest'
import type { TraceResult } from '../../api/types'
import { parallelResult, risk, result } from '../../test/fixtures'
import { buildGraph, nodeId, patternElements, RETURNED_COLOUR } from './graphModel'

const scores = new Map(risk.items.map((i) => [i.tx_id, i.score]))

describe('buildGraph', () => {
  it('has a grey victim root, sized accounts, risk-coloured edges and dashed exits', () => {
    const m = buildGraph(result, scores, new Set(), 300, 150)
    expect(m.nodes.map((n) => `${n.kind}:${n.id}`)).toEqual(['victim:acct:70-V', 'account:acct:12-A', 'account:acct:15-B',
      'exit:exit:EXIT_BELOW_THRESHOLD:acct:12-A'])
    const a = m.nodes.find((n) => n.id === nodeId('12-A'))!
    const b = m.nodes.find((n) => n.id === nodeId('15-B'))!
    expect(b.size).toBeGreaterThan(a.size)                                        // holds more
    const source = m.edges.find((e) => e.id === 'tx:1')!
    const traced = m.edges.find((e) => e.id === 'tx:2')!
    expect(source.source).toBe(nodeId('70-V'))
    expect(source.width).toBeGreaterThan(traced.width)                            // 1000 > 600 attributed
    expect(traced.colour).toBe('#c0392b')                                         // 0.91 -> high band
    expect(traced.label).toBe('600')
    const exit = m.edges.find((e) => e.kind === 'exit')!
    expect(exit.dashed).toBe(true)
    expect(m.grouped).toBe(false)
  })

  it('money returned to the victim points back to the victim in its own colour', () => {
    const r: TraceResult = { ...result, exit_edges: [{ ...result.exit_edges[0], to: '70-V', status: 'EXIT_RETURNED_TO_VICTIM' }] }
    const e = buildGraph(r, scores, new Set(), 300, 150).edges.find((x) => x.kind === 'returned')!
    expect(e.target).toBe(nodeId('70-V'))
    expect(e.colour).toBe(RETURNED_COLOUR)
    expect(e.dashed).toBe(true)
  })

  it('above the limit it keeps the top accounts, groups the rest without losing money, and can expand', () => {
    // A fans out to 400 accounts; account i gets i+1 USD.
    const nodes = [result.nodes[0], ...Array.from({ length: 400 }, (_, i) => ({
      ...result.nodes[1], account: `9-${i}`, received_attributed_usd: i + 1, held_attributed_usd: i + 1 }))]
    const edges = [result.edges[0], ...Array.from({ length: 400 }, (_, i) => ({
      ...result.edges[1], tx_id: 100 + i, to: `9-${i}`, attributed_usd: i + 1, observed_usd: i + 1, unattributed_usd: 0, unresolved_usd: 0 }))]
    const big: TraceResult = { ...result, nodes, edges, exit_edges: [] }
    const m = buildGraph(big, new Map(), new Set(), 300, 150)
    const accounts = m.nodes.filter((n) => n.kind === 'account')
    expect(accounts).toHaveLength(150)
    expect(accounts.some((n) => n.account === '9-399')).toBe(true)               // the biggest stay visible
    const group = m.nodes.find((n) => n.kind === 'group')!
    expect(group.members).toHaveLength(251)
    expect(group.label).toContain('+251 smaller branches')
    const total = (xs: { attributed: number }[]) => xs.reduce((s, e) => s + e.attributed, 0)
    expect(total(m.edges)).toBeCloseTo(total(edges.map((e) => ({ attributed: e.attributed_usd }))), 6)
    const expanded = buildGraph(big, new Map(), new Set(['9-0', '9-1']), 300, 150)
    expect(expanded.nodes.filter((n) => n.kind === 'account')).toHaveLength(152)
  })

  it('parallel transfers between two accounts are one edge with the count and the attributed total', () => {
    const m = buildGraph(parallelResult, scores, new Set(), 300, 150)
    const ab = m.edges.filter((e) => e.source === nodeId('12-A') && e.target === nodeId('15-B'))
    expect(ab).toHaveLength(1)
    expect(ab[0].txIds).toEqual([2, 4])
    expect(ab[0].attributed).toBe(1000)
    expect(ab[0].label).toBe('2 transfers · 1.0k')
    expect(ab[0].colour).toBe('#c0392b')                                          // highest band among them (tx 2: 0.91)
    expect(m.edgeOfTx.get(4)).toBe(ab[0].id)
    expect(m.edges.find((e) => e.id === 'tx:1')).toBeDefined()                     // a single transfer keeps its tx id
  })

  it('pattern highlight covers the pattern accounts and its transfers', () => {
    const m = buildGraph(result, scores, new Set(), 300, 150)
    expect([...patternElements(m, ['12-A'], [1, 2])].sort()).toEqual(['acct:12-A', 'tx:1', 'tx:2'])
  })
})
