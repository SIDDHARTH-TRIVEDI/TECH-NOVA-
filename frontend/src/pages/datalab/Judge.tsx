import { ArrowLeft, ArrowRight, Check, CirclePlay, ListChecks, Network, RotateCcw, Timer, WandSparkles } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Category, SeverityBadge, StatusBadge, useToast } from '../../components/bits'
import { DataLabelBadge, ResetDialog, ResultMark, Risk, RunDownloads, RunSummary, Tile, useTestRun } from '../../components/datalab'
import { AnalysisPanel, CustodyPanel, IndicatorTable, TamperPanel } from '../../components/datalab-case'
import { TaskBoard } from '../../components/incidents'
import { Badge, Button, Card, cn, Empty, ErrorNote, LinkButton, Loaded, Note, PageHeader } from '../../components/ui'
import { change, useAction, useApi } from '../../lib/api'
import { useMe } from '../../lib/auth'
import type { Dataset, DatasetDetail, LabOverview } from '../../lib/datalab'
import { count } from '../../lib/format'
import type { IncidentDetail } from '../../lib/types'

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

function Reports({ data }: { data: DatasetDetail }) {
  return (
    <><div className="card mb-5 grid grid-cols-2 overflow-hidden sm:grid-cols-4"><Tile label="Organizations" value={data.counts.organizations} /><Tile label="Reports" value={data.counts.incidents} /><Tile label="Shared indicators" value={data.indicators.filter((i) => i.incidents.length > 1).length} /><Tile label="Evidence files" value={data.counts.evidence} /></div>
      <ul className="grid gap-3">{data.incidents.map((i) => <li key={i.id} className="rounded-xl border border-line p-4"><div className="flex flex-wrap items-center gap-2"><span className="font-mono text-[13px] text-faint">{i.reference}</span><SeverityBadge value={i.severity} /><StatusBadge value={i.status} /><span className="text-[13px] text-muted"><Category value={i.category} /></span><span className="ml-auto text-[13px] text-muted">Risk <Risk value={i.risk} /></span></div>
        <Link to={`/app/incidents/${i.id}`} className="mt-2 block font-medium hover:text-signal">{i.title}</Link><p className="text-[13px] text-faint">{i.organization}</p></li>)}</ul></>
  )
}

function Response({ data }: { data: DatasetDetail }) {
  const me = useMe()
  const lead = data.incidents.find((i) => i.status === 'investigating') ?? data.incidents[0]
  const request = useApi<IncidentDetail>(`/incidents/${lead.id}`)
  return (
    <Loaded request={request}>{(incident) => <><p className="mb-4 text-sm text-muted">The plan for <Link to={`/app/incidents/${incident.id}?tab=response`} className="text-cyan hover:underline">{incident.reference}: {incident.title}</Link>. {incident.progress.done} of {incident.progress.total} tasks are done. Change one here and it is saved.</p>
      {data.investigations.map((i) => <Note key={i.id} className="mb-4">Investigation <Link to={`/app/investigations/${i.id}`} className="text-cyan hover:underline">{i.reference}</Link> brings the reports together. Lead: {i.lead}.</Note>)}
      <TaskBoard tasks={incident.tasks} incidentId={incident.id} canManage={incident.can_edit && me.can('task.manage')} /></>}</Loaded>
  )
}

function Finale({ data, overview }: { data: DatasetDetail; overview: LabOverview }) {
  const [, setParams] = useSearchParams()
  const test = useTestRun()
  const [resetting, setResetting] = useState(false)
  return (
    <div className="grid gap-5">
      <Card title="Test the platform now" description="Real checks against the running system" action={<Button size="sm" variant="primary" icon={ListChecks} busy={test.busy} onClick={() => void test.start([])}>{test.busy ? 'Running…' : 'Run all tests'}</Button>}>
        <ErrorNote error={test.error} className="mb-3" />
        {test.run ? <><RunSummary run={test.run} busy={test.busy} /><ul className="mt-5 grid gap-x-8 gap-y-2 sm:grid-cols-2">{[...test.run.results].reverse().slice(0, 12).map((r) => <li key={r.code} className="flex items-center gap-3 text-sm"><ResultMark value={r.status} /><span className="min-w-0 truncate">{r.code} {r.name}</span></li>)}</ul>{!test.busy && <div className="mt-5 flex flex-wrap gap-2"><RunDownloads run={test.run} /><LinkButton size="sm" variant="ghost" to="/app/data-lab/tests">Every result in detail</LinkButton></div>}</> : <Empty icon={ListChecks} title="Nothing has run yet">The results appear one by one as the server finishes each test.</Empty>}
      </Card>
      <Card title="Clean up" description="Deletes the datasets you choose, and nothing else">{overview.can_reset ? <Button variant="danger" icon={RotateCcw} onClick={() => setResetting(true)}>Reset demo data</Button> : <p className="text-sm text-muted">Only an administrator can delete datasets.</p>}</Card>
      <ResetDialog open={resetting} onClose={() => setResetting(false)} datasets={overview.datasets} chosen={[data.id]} onDone={() => setParams({})} />
    </div>
  )
}

interface Step { title: string; seconds: number; say: string; show: (data: DatasetDetail, overview: LabOverview) => ReactNode }
const noEvidence = <Empty title="Your role cannot open evidence">Sign in as the administrator or the police investigator to show this step.</Empty>
const STEPS: Step[] = [
  { title: 'Three organizations report', seconds: 45, say: 'A bank, a hospital and a university each see only their own problem. These are synthetic records, but they are stored in the real system.', show: (d) => <Reports data={d} /> },
  { title: 'Read the message', seconds: 60, say: 'The copilot explains why the message is suspicious. The badge says whether an AI model or the built-in rules answered.', show: (d) => d.options.analysis && <AnalysisPanel datasetId={d.id} input={d.options.analysis} /> },
  { title: 'Find the connection', seconds: 45, say: 'The same domain, sender, address and file appear in several reports. That connects the reports. It does not prove who is behind them.', show: (d) => <><IndicatorTable items={d.indicators.filter((i) => i.incidents.length > 1)} />{d.incidents[0] && <LinkButton className="mt-5" icon={Network} to={`/app/graph?focus=${d.incidents[0].id}`}>Open the relationship graph</LinkButton>}</> },
  { title: 'Respond together', seconds: 45, say: 'Every report gets a plan with tasks for people. The platform recommends, and people decide.', show: (d) => <Response data={d} /> },
  { title: 'Protect the evidence', seconds: 60, say: 'Each file is hashed with SHA-256, encrypted, and its hash is recorded. The file itself never goes onto the blockchain.', show: (d) => (d.sees_evidence ? <CustodyPanel datasetId={d.id} /> : noEvidence) },
  { title: 'Try to tamper', seconds: 60, say: 'Change a single byte in a copy and the hash is completely different. The original in the vault stays as it was.', show: (d) => (d.sees_evidence ? <TamperPanel datasetId={d.id} files={d.evidence} /> : noEvidence) },
  { title: 'Prove that it works', seconds: 45, say: 'These tests run against the live system in front of you. Skipped means that it does not apply here, and it is never counted as passed.', show: (d, o) => <Finale data={d} overview={o} /> },
]
const TOTAL = STEPS.reduce((n, s) => n + s.seconds, 0)

function Walkthrough({ id, overview }: { id: string; overview: LabOverview }) {
  const [params, setParams] = useSearchParams()
  const request = useApi<DatasetDetail>(`/data-lab/datasets/${id}`)
  const index = Math.min(STEPS.length, Math.max(1, Number(params.get('step')) || 1)) - 1
  const [seconds, setSeconds] = useState<number | undefined>(index ? undefined : 0)
  const running = seconds !== undefined
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setSeconds((n) => (n ?? 0) + 1), 1000)
    return () => clearInterval(timer)
  }, [running])
  const go = (next: number) => { setParams({ dataset: id, step: String(next + 1) }, { replace: true }); window.scrollTo({ top: 0 }) }
  const step = STEPS[index]
  const planned = STEPS.slice(0, index + 1).reduce((n, s) => n + s.seconds, 0)
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[270px_minmax(0,1fr)]">
      <aside className="card p-4 xl:sticky xl:top-20">
        <div className="flex items-center justify-between gap-3 px-2"><span className={cn('flex items-center gap-2 font-mono text-lg', running && seconds > planned ? 'text-medium' : 'text-ink')}><Timer size={17} aria-hidden />{clock(seconds ?? 0)}<span className="text-[13px] text-faint">of {clock(TOTAL)}</span></span><Button size="sm" variant="ghost" onClick={() => setSeconds(running ? undefined : 0)}>{running ? 'Stop' : 'Start'}</Button></div>
        <ol className="mt-3 grid gap-1 sm:grid-cols-2 xl:grid-cols-1">{STEPS.map((s, i) => <li key={s.title}><button type="button" aria-current={i === index ? 'step' : undefined} onClick={() => go(i)} className={cn('flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm', i === index ? 'bg-signal/10 font-medium' : 'text-muted hover:bg-raised hover:text-ink')}><span className={cn('grid size-6 shrink-0 place-items-center rounded-md font-mono text-xs', i < index ? 'bg-signal text-[#04150f]' : i === index ? 'border border-signal text-signal' : 'border border-line-strong')}>{i < index ? <Check size={13} aria-hidden /> : i + 1}</span><span className="flex-1">{s.title}</span><span className="font-mono text-xs text-faint">{clock(s.seconds)}</span></button></li>)}</ol>
      </aside>
      <Loaded request={request} rows={6}>{(data) => (
        <section aria-label={step.title}>
          <div className="mb-5 border-l-2 border-signal pl-4"><h2 className="text-xl font-semibold tracking-tight">{step.title}</h2><p className="mt-1 max-w-3xl leading-relaxed text-muted">{step.say}</p></div>
          <div className={cn(index !== STEPS.length - 1 && 'card p-5')}>{step.show(data, overview)}</div>
          <div className="mt-5 flex justify-between gap-3"><Button icon={ArrowLeft} disabled={!index} onClick={() => go(index - 1)}>Back</Button>{index < STEPS.length - 1 && <Button variant="primary" onClick={() => { if (!running) setSeconds(0); go(index + 1) }}>Next: {STEPS[index + 1].title}<ArrowRight size={16} aria-hidden /></Button>}</div>
        </section>
      )}</Loaded>
    </div>
  )
}

function Prepare({ overview }: { overview: LabOverview }) {
  const [, setParams] = useSearchParams()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [making, setMaking] = useState('')
  const make = async (keys: string[]) => {
    let first: Dataset | undefined
    for (const key of keys) {
      setMaking(overview.scenarios.find((s) => s.key === key)?.title ?? key)
      const dataset = await change<Dataset>('POST', `/data-lab/scenarios/${key}`)
      if (key === 'phishing') first = dataset
    }
    setMaking('')
    return first
  }
  const ready = (key: string) => overview.datasets.find((d) => d.scenario === key)
  const phishing = ready('phishing')
  const missing = overview.scenarios.filter((s) => !ready(s.key)).map((s) => s.key)
  const env = overview.environment
  const checks: [string, boolean, string][] = [
    ['Database', true, env.database === 'postgresql' ? 'PostgreSQL' : 'SQLite'], ['Blockchain', env.is_blockchain && env.ledger_online, env.is_blockchain ? (env.ledger_online ? `${env.ledger}, online` : 'The node is offline. Records stay pending') : 'Not used here. The development ledger is not a blockchain'],
    ['AI model', env.uses_ai, env.uses_ai ? env.ai : 'Not set up. The rules answer, labelled RULE_BASED_DEMO'],
  ]
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Card title="Prepare the demonstration" description="Creates the phishing scenario with its organizations, evidence and tasks">
        <div className="flex flex-wrap gap-3">
          {phishing && <Button size="lg" variant="primary" icon={CirclePlay} disabled={busy} onClick={() => setParams({ dataset: phishing.id, step: '1' })}>Start with {phishing.reference}</Button>}
          <Button size="lg" variant={phishing ? 'secondary' : 'primary'} icon={WandSparkles} busy={busy} onClick={() => void run(async () => { const made = await make(['phishing']); if (made) { toast('The demonstration is ready'); setParams({ dataset: made.id, step: '1' }) } })}>{phishing ? 'Make a fresh copy' : 'Prepare and start'}</Button>
          {missing.length > 0 && <Button size="lg" variant="ghost" disabled={busy} onClick={() => void run(async () => { await make(missing); toast('The scenarios are ready') })}>Prepare {missing.length === overview.scenarios.length ? 'all four scenarios' : `the other ${count(missing.length, 'scenario')}`}</Button>}
        </div>
        {making && <p role="status" className="mt-3 text-sm text-muted">Creating: {making}</p>}<ErrorNote error={error} className="mt-4" />
        <ul className="mt-6 grid gap-2">{overview.scenarios.map((s) => { const made = ready(s.key); return <li key={s.key} className="flex flex-wrap items-center gap-3 rounded-lg border border-line px-4 py-3 text-sm"><span className="font-mono text-faint">{s.letter}</span><span className="flex-1">{s.title}</span>{made ? <><DataLabelBadge value={made.label} /><Link to={`/app/data-lab/datasets/${made.id}`} className="font-mono text-[13px] text-cyan hover:underline">{made.reference}</Link></> : <span className="text-[13px] text-faint">Not created yet</span>}</li> })}</ul>
      </Card>
      <Card title="What is available today"><ul className="grid gap-4">{checks.map(([label, good, text]) => <li key={label} className="flex items-start gap-3 text-sm"><span className={cn('mt-1.5 size-2.5 shrink-0 rounded-full', good ? 'bg-signal' : 'bg-medium')} aria-hidden /><span><span className="font-medium">{label}</span><span className="block text-[13px] text-muted">{text}</span></span></li>)}</ul>
        <Note className="mt-5">The walkthrough has {STEPS.length} steps and takes about {Math.round(TOTAL / 60)} minutes. You can jump between steps at any time.</Note></Card>
    </div>
  )
}

export function Judge() {
  const [params, setParams] = useSearchParams()
  const request = useApi<LabOverview>('/data-lab')
  const id = params.get('dataset')
  const known = request.data?.datasets.find((d) => d.id === id && d.scenario === 'phishing')
  return (
    <>
      <PageHeader title="TECH INNOVEXA EXPO 2027 — LIVE DEMONSTRATION MODE" crumbs={[['Data Lab', '/app/data-lab'], ['Judge Mode']]} description="From three separate reports to protected evidence, with live results at every step."
        badges={known && <><DataLabelBadge value={known.label} /><Badge className="font-mono">{known.reference}</Badge></>} actions={known && <Button variant="ghost" onClick={() => setParams({})}>Back to the start</Button>} />
      <Loaded request={request} rows={5}>{(overview) => (known ? <Walkthrough key={known.id} id={known.id} overview={overview} /> : <>{id && <Note tone="medium" className="mb-4">That dataset no longer exists. Prepare a new one.</Note>}<Prepare overview={overview} /></>)}</Loaded>
    </>
  )
}
