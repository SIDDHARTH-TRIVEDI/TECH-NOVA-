import { Background, BackgroundVariant, Controls, Handle, Position, ReactFlow, ReactFlowProvider, useReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from 'd3-force'
import { Building2, Crosshair, Flag, Network, ShieldAlert, X, type LucideIcon } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Category, CopyText, OriginBadge, SeverityBadge, StatusBadge } from '../components/bits'
import { Reasons, Strength } from '../components/incidents'
import { Badge, Button, Card, cn, Empty, Facts, LinkButton, Loaded, Note, PageHeader, Select } from '../components/ui'
import { query, useApi } from '../lib/api'
import { formatTime, INDICATORS, ORG_KINDS, SEVERITY_COLOR } from '../lib/format'
import type { GraphData, GraphNode, Incident } from '../lib/types'

const KINDS: Record<GraphNode['type'], { label: string; icon: LucideIcon; color: string }> = {
  incident: { label: 'Incidents', icon: ShieldAlert, color: '#ff9f59' }, indicator: { label: 'Indicators', icon: Crosshair, color: '#45d4ef' },
  organization: { label: 'Organizations', icon: Building2, color: '#9cadc3' }, campaign: { label: 'Possible campaigns', icon: Flag, color: '#d28ee8' },
}
type FlowNode = Node<{ item: GraphNode; dim: boolean; on: boolean }, 'item'>

function GraphItem({ data: { item, dim, on } }: NodeProps<FlowNode>) {
  const { icon: Icon, color } = KINDS[item.type]
  const tint = item.type === 'incident' ? SEVERITY_COLOR[(item.data as unknown as Incident).severity] : color
  return (
    <div className={cn('flex max-w-52 items-center gap-2 rounded-lg border bg-raised px-2.5 py-1.5 text-xs transition-opacity', dim && 'opacity-20', item.type === 'indicator' && 'rounded-full')} style={{ borderColor: on ? tint : `${tint}66`, boxShadow: on ? `0 0 0 3px ${tint}33` : undefined }}>
      <Icon size={14} style={{ color: tint }} className="shrink-0" aria-hidden /><span className={cn('truncate', item.type !== 'organization' && 'font-mono')}>{item.label}</span>
      <Handle type="source" position={Position.Top} style={{ top: '50%', left: '50%' }} /><Handle type="target" position={Position.Top} style={{ top: '50%', left: '50%' }} />
    </div>
  )
}
const nodeTypes = { item: GraphItem }

/** Places the nodes once, with the same result every time. */
/** Nodes are wide labels, not dots. Each overlapping pair is pushed apart along the shorter way. */
function separate(points: { x: number; y: number }[], width = 196, height = 58) {
  for (let round = 0, moved = true; moved && round < 200; round++) {
    moved = false
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        const [a, b] = [points[i], points[j]]
        const [dx, dy] = [b.x - a.x, b.y - a.y]
        const [overX, overY] = [width - Math.abs(dx), height - Math.abs(dy)]
        if (overX <= 0.5 || overY <= 0.5) continue
        moved = true
        const axis = overX < overY ? 'x' : 'y'
        const push = ((axis === 'x' ? overX : overY) / 2) * ((axis === 'x' ? dx : dy) < 0 ? -1 : 1)
        a[axis] -= push
        b[axis] += push
      }
    }
  }
}

function layout(data: GraphData): Map<string, { x: number; y: number }> {
  type Point = SimulationNodeDatum & { id: string }
  const points: Point[] = data.nodes.map((n, i) => ({ id: n.id, x: Math.cos(i * 2.4) * 30 * Math.sqrt(i + 1), y: Math.sin(i * 2.4) * 22 * Math.sqrt(i + 1) }))
  forceSimulation(points)
    .force('link', forceLink<Point, { source: string; target: string }>(data.edges.map((e) => ({ source: e.source, target: e.target }))).id((p) => p.id).distance(120).strength(0.5))
    .force('charge', forceManyBody().strength(-420)).force('collide', forceCollide(46)).force('x', forceX(0).strength(0.05)).force('y', forceY(0).strength(0.12)).stop().tick(320)
  separate(points as { x: number; y: number }[])
  return new Map(points.map((p) => [p.id, { x: p.x!, y: p.y! }]))
}

function Canvas({ data, hidden, selected, pair, onSelect }: { data: GraphData; hidden: string[]; selected?: string; pair?: [string, string]; onSelect: (id?: string) => void }) {
  const places = useMemo(() => layout(data), [data])
  const flow = useReactFlow()
  const lit = useMemo(() => {
    if (pair) {
      const [a, b] = pair
      const near = (id: string) => new Set(data.edges.flatMap((e) => (e.source === id ? [e.target] : e.target === id ? [e.source] : [])))
      const [first, second] = [near(a), near(b)]
      return new Set([a, b, ...[...first].filter((id) => second.has(id))])
    }
    if (selected) return new Set([selected, ...data.edges.flatMap((e) => (e.source === selected ? [e.target] : e.target === selected ? [e.source] : [])), ...data.relationships.flatMap((r) => (r.source === selected ? [r.target] : r.target === selected ? [r.source] : []))])
    return undefined
  }, [data, pair, selected])
  const shown = new Set(data.nodes.filter((n) => !hidden.includes(n.type)).map((n) => n.id))
  const nodes: FlowNode[] = data.nodes.filter((n) => shown.has(n.id)).map((item) => ({ id: item.id, type: 'item', position: places.get(item.id)!, origin: [0.5, 0.5], data: { item, dim: !!lit && !lit.has(item.id), on: item.id === selected || !!pair?.includes(item.id) }, ariaLabel: `${KINDS[item.type].label}: ${item.label}` }))
  const visible = (source: string, target: string) => shown.has(source) && shown.has(target)
  const edges: Edge[] = [
    ...data.edges.filter((e) => visible(e.source, e.target)).map((e) => {
      const on = !lit || (lit.has(e.source) && lit.has(e.target))
      return { id: `${e.source}>${e.target}`, source: e.source, target: e.target, type: 'straight', style: { stroke: e.kind === 'indicator' ? '#2f8fa3' : e.kind === 'campaign' ? '#8a5e99' : '#30415e', strokeWidth: lit && on ? 2 : 1.2, opacity: on ? 1 : 0.12 } }
    }),
    ...data.relationships.filter((r) => visible(r.source, r.target)).map((r) => {
      const on = !lit || (lit.has(r.source) && lit.has(r.target))
      const chosen = pair?.includes(r.source) && pair.includes(r.target)
      return { id: `r:${r.source}>${r.target}`, source: r.source, target: r.target, type: 'straight', animated: chosen, style: { stroke: '#2ee6a0', strokeDasharray: '5 5', strokeWidth: chosen ? 3 : 1.4, opacity: chosen ? 1 : on ? 0.45 : 0.06 } }
    }),
  ]
  useEffect(() => {
    const timer = setTimeout(() => void flow.fitView({ padding: 0.12, duration: 400, nodes: pair && lit ? [...lit].map((id) => ({ id })) : undefined, maxZoom: 1.3 }), 60)
    return () => clearTimeout(timer)
  }, [flow, data, pair, lit])
  return (
    <ReactFlow<FlowNode> nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.15} maxZoom={2} nodesDraggable={false} nodesConnectable={false} edgesFocusable={false} onNodeClick={(_, node) => onSelect(node.id)} onPaneClick={() => onSelect(undefined)}
      onSelectionChange={({ nodes: [first] }) => { if (first && first.id !== selected) onSelect(first.id) }}>
      <Background variant={BackgroundVariant.Dots} gap={26} size={1} color="#1d2a41" /><Controls showInteractive={false} />
    </ReactFlow>
  )
}

function Details({ node, data, onPair }: { node: GraphNode; data: GraphData; onPair: (pair: [string, string]) => void }) {
  if (node.type === 'incident') {
    const i = node.data as unknown as Incident
    const links = data.relationships.filter((r) => r.source === node.id || r.target === node.id)
    return (
      <>
        <p className="font-mono text-[13px] text-faint">{i.reference}</p><h3 className="mt-0.5 font-semibold">{i.title}</h3>
        <div className="my-3 flex flex-wrap gap-2"><SeverityBadge value={i.severity} /><StatusBadge value={i.status} /><OriginBadge value={i.origin} /></div>
        <Facts className="sm:grid-cols-1" items={[['Attack type', <Category key="c" value={i.category} />], ['Organization', i.org.name], ['Occurred', formatTime(i.occurred_at)]]} />
        {i.id && <LinkButton to={`/app/incidents/${i.id}`} size="sm" className="mt-4">Open incident</LinkButton>}
        {links.length > 0 && <div className="mt-5 border-t border-line pt-4"><p className="mb-2 text-[13px] font-medium">Connected to</p><ul className="grid gap-1.5">{links.map((r) => { const other = r.source === node.id ? r.b : r.a; return <li key={r.source + r.target}><button type="button" onClick={() => onPair([r.source, r.target])} className="flex w-full items-center justify-between rounded-lg border border-line px-3 py-2 text-left font-mono text-[13px] hover:border-signal/60">{other}<Strength value={r.strength} /></button></li> })}</ul></div>}
      </>
    )
  }
  if (node.type === 'indicator') {
    const i = node.data as { kind: string; value: string; incidents: number; first_seen: string; last_seen: string }
    return <><Badge tone="cyan">{INDICATORS[i.kind]}</Badge><CopyText value={i.value} label="indicator" className="my-3 text-sm" /><Facts className="sm:grid-cols-1" items={[['Appears in', `${i.incidents} incident${i.incidents === 1 ? '' : 's'}`], ['First seen', formatTime(i.first_seen)], ['Last seen', formatTime(i.last_seen)]]} /><Note className="mt-4">Different attackers can use the same infrastructure. A shared indicator is a reason to look closer, not proof.</Note></>
  }
  if (node.type === 'campaign') return <><Badge>Possible campaign</Badge><h3 className="mt-3 font-semibold">{node.label}</h3><p className="mt-2 text-sm leading-relaxed text-muted">{String(node.data.description)}</p></>
  return <><Badge>{ORG_KINDS[String(node.data.kind)]}</Badge><h3 className="mt-3 font-semibold">{node.label}</h3>{!!node.data.state && <p className="mt-1 text-sm text-muted">{[node.data.city, node.data.state].filter(Boolean).join(', ')}</p>}</>
}

export function Graph() {
  const [params, setParams] = useSearchParams()
  const focus = params.get('focus') ?? ''
  const [days, setDays] = useState('90')
  const [all, setAll] = useState(false)
  const [hidden, setHidden] = useState<string[]>([])
  const [selected, setSelected] = useState<string>()
  const [pair, setPair] = useState<[string, string]>()
  const request = useApi<GraphData>(`/graph${query({ focus, days, linked_only: String(!all) })}`)
  const select = (id?: string) => { setSelected(id); setPair(undefined) }
  return (
    <>
      <PageHeader title="Cyber Attack Relationship Graph" crumbs={[['Threat Relationship Graph']]} description="Select an incident, indicator or organization to see what it is connected to, and why."
        help="Dashed green lines are calculated connections between incidents. Solid lines show what a report contains." actions={focus && <Button icon={X} onClick={() => { select(); setParams({}) }}>Show all incidents</Button>} />
      <Loaded request={request} rows={7}>{(data) => {
        const node = data.nodes.find((n) => n.id === selected)
        const link = pair && data.relationships.find((r) => r.source === pair[0] && r.target === pair[1])
        return (
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
            <div className="card flex flex-col overflow-hidden">
              <div className="flex flex-wrap items-end gap-3 border-b border-line p-3">
                <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show or hide">{(Object.keys(KINDS) as GraphNode['type'][]).map((kind) => { const { label, icon: Icon, color } = KINDS[kind]; const on = !hidden.includes(kind); return <button key={kind} type="button" aria-pressed={on} onClick={() => setHidden(on ? [...hidden, kind] : hidden.filter((h) => h !== kind))} className={cn('flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-[13px]', on ? 'border-line-strong bg-raised' : 'border-line text-faint line-through')}><Icon size={14} style={{ color: on ? color : undefined }} aria-hidden />{label}</button> })}</div>
                {!focus && <div className="ml-auto flex items-center gap-4 text-[13px]"><label className="flex items-center gap-2 text-muted"><input type="checkbox" className="accent-signal" checked={all} onChange={(e) => setAll(e.target.checked)} />Show unconnected</label><Select label={<span className="sr-only">Period</span>} value={days} onChange={(e) => setDays(e.target.value)} options={{ '7': 'Last 7 days', '30': 'Last 30 days', '90': 'Last 90 days', '365': 'Last year' }} /></div>}
              </div>
              <div className="h-[60vh] min-h-[440px] xl:h-[calc(100dvh-300px)]">
                {data.nodes.length ? <ReactFlowProvider><Canvas data={data} hidden={hidden} selected={selected} pair={pair} onSelect={select} /></ReactFlowProvider> : <Empty icon={Network} title="No connections in this period">Incidents appear here when they share an indicator or similar wording. Try a longer period.</Empty>}
              </div>
            </div>
            <div className="grid content-start gap-4">
              {link ? (
                <Card title={`${link.a} and ${link.b}`} action={<button type="button" aria-label="Close" onClick={() => select()} className="text-faint hover:text-ink"><X size={18} aria-hidden /></button>}><Strength value={link.strength} /><p className="mt-4 mb-2 text-[13px] font-medium">Why they may be connected</p><Reasons reasons={link.reasons} /><Note tone="medium" className="mt-4">This does not prove the same attacker is responsible.</Note></Card>
              ) : node && <Card title={KINDS[node.type].label.replace(/s$/, '')} action={<button type="button" aria-label="Close" onClick={() => select()} className="text-faint hover:text-ink"><X size={18} aria-hidden /></button>}><Details node={node} data={data} onPair={(p) => { setSelected(undefined); setPair(p) }} /></Card>}
              <Card title="Connections found" description="Strongest first. Select one to see the reasons." bodyClass="max-h-[60vh] overflow-y-auto">
                {data.relationships.length ? <ul className="grid gap-1.5">{data.relationships.map((r) => { const on = pair?.[0] === r.source && pair[1] === r.target; return <li key={r.source + r.target}><button type="button" aria-pressed={on} onClick={() => { setSelected(undefined); setPair([r.source, r.target]) }} className={cn('flex w-full items-center justify-between gap-2 rounded-lg border border-line px-3 py-2 text-left text-[13px] hover:border-line-strong', on && 'border-signal/60 bg-signal/5')}><span className="font-mono">{r.a} <span className="text-faint">and</span> {r.b}</span><Strength value={r.strength} /></button></li> })}</ul> : <p className="text-sm text-muted">No connected incidents.</p>}
              </Card>
            </div>
          </div>
        )
      }}</Loaded>
    </>
  )
}
