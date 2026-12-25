import { motion } from 'framer-motion'
import { Database, FastForward, Landmark, Mail, Monitor, Pause, Play, RotateCcw, Save, ShieldCheck, SkipForward, UserKey, UserRoundX, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, Check, cn, ErrorNote, Loaded, Note, PageHeader } from '../components/ui'
import { useToast } from '../components/bits'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { words } from '../lib/format'
import type { Incident } from '../lib/types'

interface Outcome { compromised: number; detected_minute: number; contained_minute: number }
interface NodeInfo { id: string; label: string; kind: string; x: number; y: number }
interface Scenario { title: string; email: string; nodes: NodeInfo[]; edges: { source: string; target: string }[]; baseline: Outcome; controls: { key: string; label: string; description: string; outcome: Outcome }[] }
interface Step { stage: string; title: string; text: string; minute: number; states: Record<string, string>; edge: [string, string] | null; facts: string[] }
interface Run { id: string; controls: Record<string, boolean>; position: number; total: number; steps: Step[]; states: Record<string, string>; finished: boolean; outcome: Outcome | null; incident_id: string | null }

const COLORS: Record<string, string> = { normal: '#5c718f', at_risk: '#f0cb55', bypassed: '#ff9f59', hostile: '#ff6474', compromised: '#ff6474', protected: '#2ee6a0', active: '#45d4ef', isolated: '#ff9f59', blocked: '#7a8da7', recovered: '#2ee6a0' }
const ICONS: Record<string, LucideIcon> = { attacker: UserRoundX, gateway: Mail, workstation: Monitor, soc: ShieldCheck }
const SERVERS: Record<string, LucideIcon> = { identity: UserKey, files: Database, finance: Landmark }
const STAGES = ['attack', 'compromise', 'spread', 'detection', 'reporting', 'response', 'evidence', 'investigation']
const duration = (minutes: number) => (minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`)

function Network({ scenario, states, step }: { scenario: Scenario; states: Record<string, string>; step?: Step }) {
  const place = (id: string) => { const n = scenario.nodes.find((i) => i.id === id)!; return [n.x + 75, n.y + 50] as const }
  return (
    <div className="relative overflow-x-auto">
      <p className="pt-2 text-[13px] text-faint sm:hidden">Swipe sideways to see the whole network.</p>
      <svg viewBox="0 0 1035 410" className="min-w-[720px]" role="img" aria-label="Simulated network">
        {scenario.edges.map(({ source, target }) => { const [x1, y1] = place(source); const [x2, y2] = place(target); return <line key={source + target} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#243650" strokeWidth="1.5" /> })}
        {step?.edge && (() => { const [x1, y1] = place(step.edge[0]); const [x2, y2] = place(step.edge[1]); const color = ['attack', 'compromise', 'spread'].includes(step.stage) ? '#ff6474' : '#45d4ef'; return <motion.g key={step.title}><motion.line x1={x1} y1={y1} x2={x2} y2={y2} stroke={color} strokeWidth="2.5" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.6 }} /><motion.circle r="6" fill={color} initial={{ cx: x1, cy: y1 }} animate={{ cx: x2, cy: y2 }} transition={{ duration: 0.9, ease: 'easeInOut' }} /></motion.g> })()}
        {scenario.nodes.map((node) => {
          const state = states[node.id] ?? 'normal'
          const color = COLORS[state]
          const Icon = SERVERS[node.id] ?? ICONS[node.kind] ?? Monitor
          const [x, y] = place(node.id)
          return (
            <g key={node.id} transform={`translate(${x} ${y})`}>
              {['compromised', 'hostile'].includes(state) && <motion.circle r="30" fill={color} initial={{ opacity: 0.1 }} animate={{ opacity: [0.06, 0.2, 0.06] }} transition={{ duration: 2, repeat: Infinity }} />}
              <motion.rect x="-24" y="-24" width="48" height="48" rx="12" initial={false} animate={{ stroke: color }} fill="#0b1220" strokeWidth="2" strokeDasharray={['isolated', 'blocked'].includes(state) ? '5 4' : undefined} />
              <Icon x={-11} y={-11} width={22} height={22} color={color} strokeWidth={1.8} aria-hidden />
              <text y="42" textAnchor="middle" fill="#e8eef7" fontSize="12.5" paintOrder="stroke" stroke="#0b1220" strokeWidth="5">{node.label}</text><text y="57" textAnchor="middle" fill={color} fontSize="11.5" paintOrder="stroke" stroke="#0b1220" strokeWidth="5">{words(state)}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export function Twin() {
  const me = useMe()
  const toast = useToast()
  const request = useApi<Scenario>('/twin/scenario')
  const [controls, setControls] = useState<Record<string, boolean>>({})
  const [run, setRun] = useState<Run>()
  const [playing, setPlaying] = useState(false)
  const action = useAction()
  const list = useRef<HTMLOListElement>(null)

  const start = async () => run ?? (await change<Run>('POST', '/twin/runs', controls))
  const step = () => action.run(async () => { const current = await start(); const next = await change<Run>('POST', `/twin/runs/${current.id}/step`); setRun(next); return next })
  useEffect(() => {
    if (!playing) return
    let stopped = false
    const timer = setTimeout(() => void step().then((next) => { if (!stopped && (!next || next.finished)) setPlaying(false) }), run?.position ? 1700 : 200)
    return () => { stopped = true; clearTimeout(timer) }
    // Each finished step changes the run, which schedules the next one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, run])
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight, behavior: 'smooth' }) }, [run?.position])

  const reset = () => { setPlaying(false); if (run) void action.run(async () => setRun(await change<Run>('POST', `/twin/runs/${run.id}/reset`))) }
  const choose = (key: string, on: boolean) => { setControls({ ...controls, [key]: on }); setRun(undefined); setPlaying(false) }
  const save = () => action.run(async () => { const { incident } = await change<{ incident: Incident }>('POST', `/twin/runs/${run!.id}/incident`); setRun({ ...run!, incident_id: incident.id }); toast(`${incident.reference} was saved and marked SIMULATION`) })
  const current = run?.steps.at(-1)
  const reached = run ? STAGES.indexOf(current?.stage ?? '') : -1
  return (
    <>
      <PageHeader title="Cyber Attack Digital Twin" crumbs={[['Attack Digital Twin']]} description="Play a phishing attack on a pretend bank, then switch on defences and see what changes." badges={<Badge tone="cyan" className="font-mono text-[10px]">SIMULATION</Badge>} help="Nothing is sent or executed. A timeline is calculated from the defences you choose. The email score and the evidence hash use the platform's real code." />
      <Loaded request={request}>{(scenario) => (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="grid content-start gap-4">
            <Card title={scenario.title} description={run?.position ? `Step ${run.position} of ${run.total}, simulated time ${duration(current?.minute ?? 0)}` : 'Ready to start'} action={
              <div className="flex flex-wrap gap-2">{playing ? <Button variant="primary" icon={Pause} onClick={() => setPlaying(false)}>Pause</Button> : <Button variant="primary" icon={Play} disabled={run?.finished} onClick={() => setPlaying(true)}>Play</Button>}<Button icon={SkipForward} disabled={playing || action.busy || run?.finished} onClick={() => void step()}>Next step</Button><Button icon={RotateCcw} disabled={!run?.position} onClick={reset}>Reset</Button></div>}>
              <Network scenario={scenario} states={run?.states ?? {}} step={current} />
              <ol className="mt-3 grid grid-cols-4 gap-x-1.5 gap-y-3 sm:grid-cols-8" aria-label="Stages">{STAGES.map((stage, i) => { const seen = run?.steps.some((s) => s.stage === stage); return <li key={stage} aria-current={i === reached ? 'step' : undefined}><span className={cn('block h-1 rounded-full transition-colors', i === reached ? 'bg-cyan' : seen ? 'bg-signal' : 'bg-line')} /><span className={cn('mt-1.5 block text-xs', i === reached ? 'text-ink' : 'text-faint')}>{words(stage)}</span></li> })}</ol>
              <ErrorNote error={action.error} className="mt-4" />
            </Card>
            {run?.outcome && (
              <Card title="Result" className="border-signal/40" action={me.can('incident.create') && (run.incident_id ? <Link to={`/app/incidents/${run.incident_id}`} className="text-sm text-cyan hover:underline">Open the saved incident</Link> : <Button size="sm" icon={Save} busy={action.busy} onClick={() => void save()}>Save as an incident</Button>)}>
                <table className="w-full text-left text-sm"><thead><tr className="text-[13px] text-faint"><th scope="col" className="pb-2 font-medium" /><th scope="col" className="pb-2 font-medium">This run</th><th scope="col" className="pb-2 font-medium">Without defences</th></tr></thead>
                  <tbody>{([['Systems compromised', run.outcome.compromised, scenario.baseline.compromised, String], ['Detected after', run.outcome.detected_minute, scenario.baseline.detected_minute, duration], ['Contained after', run.outcome.contained_minute, scenario.baseline.contained_minute, duration]] as [string, number, number, (n: number) => string][]).map(([label, mine, base, show]) => <tr key={label} className="border-t border-line"><th scope="row" className="py-3 pr-3 font-normal text-muted">{label}</th><td className={cn('py-3 text-lg font-semibold', mine < base && 'text-signal')}>{show(mine)}</td><td className="py-3 text-lg text-muted">{show(base)}</td></tr>)}</tbody></table>
                {!Object.values(run.controls).some(Boolean) && <Note icon={FastForward} className="mt-4">Now switch on a defence and play it again.</Note>}
              </Card>
            )}
          </div>
          <div className="grid content-start gap-4">
            <Card title="Defences" description="Changing one starts a new simulation"><div className="grid gap-2">{scenario.controls.map((c) => <Check key={c.key} label={c.label} hint={c.description} checked={!!controls[c.key]} onChange={(e) => choose(c.key, e.target.checked)} />)}</div></Card>
            <Card title="Event log">{run?.steps.length ? <ol ref={list} aria-live="polite" className="grid max-h-[520px] gap-4 overflow-y-auto pr-1">{run.steps.map((s, i) => <motion.li key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="border-l-2 border-line-strong pl-3.5"><p className="flex justify-between gap-2 text-[13px] text-faint"><span>{words(s.stage)}</span><span className="font-mono">+{duration(s.minute)}</span></p><p className="text-sm font-medium">{s.title}</p><p className="mt-0.5 text-[13px] leading-relaxed text-muted">{s.text}</p>{s.facts.map((f) => <p key={f} className="mt-1 font-mono text-[11.5px] break-all text-cyan">{f}</p>)}</motion.li>)}</ol>
              : <><p className="text-sm text-muted">This simulated message starts the attack:</p><pre className="mt-3 max-h-64 overflow-auto rounded-lg border border-line bg-bg p-3 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-muted">{scenario.email}</pre></>}</Card>
          </div>
        </div>
      )}</Loaded>
    </>
  )
}
