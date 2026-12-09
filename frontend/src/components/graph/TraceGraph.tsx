import cytoscape, { type Core, type ElementDefinition } from 'cytoscape'
import dagre from 'cytoscape-dagre'
import { useEffect, useRef, useState } from 'react'
import { dataTime, usd } from '../../lib/format'
import type { GEdge, GraphModel } from './graphModel'

cytoscape.use(dagre)

const FIT_PADDING = 30

export type GraphSelection = { kind: 'node'; id: string } | { kind: 'edge'; id: string } | null

interface Props {
  model: GraphModel
  selectedId: string | null
  highlight: Set<string> | null
  onSelect: (s: GraphSelection) => void
  onExpandGroup: (members: string[]) => void
}

const STYLE: cytoscape.StylesheetJson = [
  { selector: 'node', style: {
    width: 'data(size)', height: 'data(size)', label: 'data(label)', 'font-size': 11, 'text-wrap': 'wrap',
    'text-valign': 'bottom', 'text-margin-y': 4, color: '#334155', 'background-color': '#dbe7fe',
    'border-width': 1.5, 'border-color': '#2557c7', 'text-background-color': '#ffffff', 'text-background-opacity': 0.8,
    'text-background-padding': '1px' } },
  { selector: 'node[kind = "victim"]', style: { 'background-color': '#cbd5e1', 'border-color': '#64748b', shape: 'round-rectangle' } },
  { selector: 'node[?isEntry]', style: { 'border-width': 3 } },
  { selector: 'node[kind = "group"]', style: { 'background-color': '#f1f5f9', 'border-style': 'dashed', 'border-color': '#64748b', shape: 'round-rectangle' } },
  { selector: 'node[kind = "exit"]', style: { 'background-color': '#ffffff', 'border-color': '#94a3b8', 'border-style': 'dashed', 'font-size': 8, color: '#64748b' } },
  { selector: 'edge', style: {
    width: 'data(width)', 'line-color': 'data(colour)', 'target-arrow-color': 'data(colour)', 'target-arrow-shape': 'triangle',
    'arrow-scale': 0.8, 'curve-style': 'bezier', label: 'data(label)', 'font-size': 10, color: '#475569',
    'text-background-color': '#ffffff', 'text-background-opacity': 0.85, 'text-background-padding': '1px', 'text-rotation': 'autorotate' } },
  { selector: 'edge[?dashed]', style: { 'line-style': 'dashed' } },
  { selector: '.selected', style: { 'overlay-color': '#2557c7', 'overlay-opacity': 0.18, 'overlay-padding': 4 } },
  { selector: '.faded', style: { opacity: 0.12 } },
]

function elements(model: GraphModel): ElementDefinition[] {
  return [
    ...model.nodes.map((n) => ({ group: 'nodes' as const, data: { ...n } })),
    ...model.edges.map((e) => ({ group: 'edges' as const, data: { ...e } })),
  ]
}

/** The fund-flow graph: dagre layout, left to right by hop. */
export default function TraceGraph({ model, selectedId, highlight, onSelect, onExpandGroup }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const cy = useRef<Core | null>(null)
  const [tip, setTip] = useState<{ x: number; y: number; edge: GEdge } | null>(null)
  // Cytoscape keeps its event handlers; they call the latest props through this ref.
  const handlers = useRef({ onSelect, onExpandGroup })
  useEffect(() => { handlers.current = { onSelect, onExpandGroup } })

  useEffect(() => {
    if (!box.current) return
    const instance = cytoscape({ container: box.current, elements: elements(model), style: STYLE,
      wheelSensitivity: 0.3, minZoom: 0.1, maxZoom: 1.6 })   // max zoom keeps a 2-node graph from filling the screen
    // After every run the layout fits the whole graph into the box; a resize of the box fits it again.
    instance.layout({ name: 'dagre', rankDir: 'LR', nodeSep: 22, rankSep: 100, edgeSep: 6, fit: true, padding: FIT_PADDING } as cytoscape.LayoutOptions).run()
    const observer = new ResizeObserver(() => { instance.resize(); instance.fit(undefined, FIT_PADDING) })
    observer.observe(box.current)
    instance.on('tap', 'node', (ev) => {
      const d = ev.target.data()
      if (d.kind === 'group') handlers.current.onExpandGroup(d.members)
      else handlers.current.onSelect({ kind: 'node', id: d.id })
    })
    instance.on('tap', 'edge', (ev) => handlers.current.onSelect({ kind: 'edge', id: ev.target.id() }))
    instance.on('tap', (ev) => { if (ev.target === instance) handlers.current.onSelect(null) })
    instance.on('mouseover', 'edge', (ev) => {
      const p = ev.renderedPosition ?? ev.target.renderedMidpoint()
      setTip({ x: p.x, y: p.y, edge: ev.target.data() as GEdge })
    })
    instance.on('mouseout', 'edge', () => setTip(null))
    cy.current = instance
    return () => { observer.disconnect(); instance.destroy(); cy.current = null }
  }, [model])

  useEffect(() => {
    const c = cy.current
    if (!c) return
    c.elements().removeClass('selected faded')
    if (selectedId) c.getElementById(selectedId).addClass('selected')
    if (highlight) c.elements().forEach((el) => { if (!highlight.has(el.id())) el.addClass('faded') })
  }, [selectedId, highlight, model])

  return (
    <div className="relative h-full w-full">
      <div ref={box} className="h-full w-full" data-testid="trace-graph" data-node-count={model.nodes.length} />
      <div className="absolute right-2 top-2 flex gap-1">
        <button className="rounded border border-slate-200 bg-white px-2 py-0.5 text-xs text-slate-600 hover:bg-slate-50"
          onClick={() => cy.current?.fit(undefined, FIT_PADDING)}>Fit</button>
      </div>
      {tip && (
        <div className="pointer-events-none absolute z-10 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs shadow"
          style={{ left: tip.x + 12, top: tip.y + 12 }}>
          <div className="font-medium text-slate-700">{tip.edge.txIds.length > 1 ? `${tip.edge.txIds.length} transfers (click to list them)` : `tx ${tip.edge.txIds[0]}`}</div>
          <div className="text-slate-500">{tip.edge.txIds.length > 1 ? 'first ' : ''}{dataTime(tip.edge.ts)}</div>
          <div>observed {usd(tip.edge.observed)} · attributed {usd(tip.edge.attributed)} USD</div>
        </div>
      )}
    </div>
  )
}
