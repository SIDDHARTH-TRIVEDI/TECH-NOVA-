import { ArrowRight, Bot, Check, ClipboardCheck, FileLock2, Fingerprint, Network, Plus, ShieldAlert, ShieldCheck, ShieldQuestion, type LucideIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { OriginBadge, StatusBadge, TlpBadge, When } from '../components/bits'
import { CountChart, SeverityBar, TrendChart } from '../components/charts'
import { IncidentForm, IncidentRow, ProgressLine } from '../components/incidents'
import { IndiaMap } from '../components/IndiaMap'
import { FeedSource, VulnerabilityItem } from '../components/vulnerabilities'
import { Button, Card, cn, Empty, LinkButton, Loaded, Loading, PageHeader } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { count, CATEGORIES } from '../lib/format'
import type { Activity, Alert, Feed, Incident, Investigation, Overview as Data, Role, Task, Transfer, Vulnerability } from '../lib/types'

const more = (to: string, label = 'See all') => <Link to={to} className="flex items-center gap-1 text-[13px] text-muted hover:text-signal">{label}<ArrowRight size={13} aria-hidden /></Link>

function Metrics({ data }: { data: Data }) {
  const m = data.metrics
  const items: [string, number | null, string, string?][] = [
    ['Total incidents', m.incidents, '/app/incidents'], ['Open critical incidents', m.critical, '/app/incidents?severity=critical', m.critical ? 'text-critical' : undefined],
    ['Investigations in progress', m.investigations, '/app/investigations'], ['Evidence records', m.evidence, '/app/evidence'], ['Verified evidence', m.verified, '/app/evidence?status=verified', 'text-signal'],
    ['Pending response tasks', m.pending_tasks, '/app/response'], ['Tasks assigned to you', m.my_tasks, '/app/response?mine=1'],
  ]
  const shown = items.filter(([, value]) => value !== null)
  return (
    <div className="card grid grid-cols-2 overflow-hidden sm:grid-cols-3 lg:flex">
      {shown.map(([label, value, to, color]) => (
        <Link key={label} to={to} className="group -mb-px -ml-px flex-1 border-b border-l border-line px-5 py-4 transition-colors hover:bg-raised">
          <span className={cn('block text-[28px] leading-none font-semibold tracking-tight tabular-nums', value ? color : undefined)}>{value}</span><span className="mt-2 block text-[13px] leading-tight text-muted">{label}</span>
        </Link>
      ))}
    </div>
  )
}

function MapPanel({ className }: { className?: string }) {
  const navigate = useNavigate()
  const { data } = useApi<{ incidents: Incident[]; states: Record<string, number> }>('/radar', 30_000)
  return (
    <Card title="Threat map" description="Choose a state or marker for details" action={more('/app/radar', 'Open the radar')} className={className} bodyClass="p-2 pt-3">
      {data ? <IndiaMap className="h-[430px]" incidents={data.incidents} counts={data.states} onState={(s) => navigate(`/app/radar?state=${encodeURIComponent(s)}`)} onIncident={(i) => navigate(i.id ? `/app/incidents/${i.id}` : `/app/radar?state=${encodeURIComponent(i.state)}`)} /> : <Loading rows={5} />}
    </Card>
  )
}

const LINK_NAMES: Record<string, string> = { incident: 'Incident', custody: 'Custody', investigation: 'Investigation', room: 'Emergency room' }
function ActivityPanel({ only, title = 'Live activity', className }: { only?: string; title?: string; className?: string }) {
  const { data } = useApi<Activity[]>(`/activity?limit=${only ? 50 : 10}`, 20_000)
  const items = data?.filter((a) => !only || a.kind === only).slice(0, only ? 6 : 10)
  return (
    <Card title={title} description={only ? undefined : 'Updates every 20 seconds'} className={className}>
      {!items ? <Loading rows={4} /> : items.length ? (
        <ol className="grid gap-3.5">{items.map((item) => (
          <li key={item.id} className="text-sm"><Link to={item.link} className="block hover:text-signal"><span className="line-clamp-2">{item.text}</span></Link>
            <span className="text-[13px] text-faint">{item.user}, {LINK_NAMES[item.kind].toLowerCase()} <span className="font-mono text-xs">{item.reference}</span> <When at={item.created_at} className="ml-1" /></span></li>))}</ol>
      ) : <Empty title="No activity yet">Actions on records you can see appear here.</Empty>}
    </Card>
  )
}

function EvidencePanel({ data, className }: { data: Data; className?: string }) {
  if (!data.evidence_status) return null
  const total = data.evidence_status.reduce((n, i) => n + i.count, 0)
  const looks: Record<string, [string, LucideIcon, string]> = { verified: ['Verified', ShieldCheck, 'text-signal'], unverified: ['Not verified yet', ShieldQuestion, 'text-muted'], mismatch: ['Mismatch found', ShieldAlert, 'text-critical'] }
  return (
    <Card title="Evidence verification" className={className} action={more('/app/evidence', 'Open the vault')}>
      {total ? <ul className="grid gap-3">{data.evidence_status.map((item) => {
        const [label, Icon, color] = looks[item.key]
        return <li key={item.key}><Link to={`/app/evidence?status=${item.key}`} className="flex items-center gap-3 rounded-lg border border-line px-4 py-3 hover:border-line-strong"><Icon size={19} className={color} aria-hidden /><span className="flex-1 text-sm">{label}</span><span className="font-mono text-lg">{item.count}</span></Link></li>
      })}</ul> : <Empty icon={FileLock2} title="No evidence yet">Evidence is added inside an investigation.</Empty>}
    </Card>
  )
}

function OperationsPanel({ data, className }: { data: Data; className?: string }) {
  return (
    <Card title="Active response" description="Most severe first" className={className} action={more('/app/response')} bodyClass="px-2 pt-2">
      {data.operations.length ? data.operations.slice(0, 5).map((o) => <IncidentRow key={o.id} incident={o} extra={<div className="mt-2 max-w-72"><ProgressLine progress={o.progress} /></div>} />) : <Empty title="No active response">Incidents with a response plan appear here.</Empty>}
    </Card>
  )
}

function IntelPanel({ data, className }: { data: Data; className?: string }) {
  return (
    <Card title="Recent intelligence" className={className} action={more('/app/sharing')}>
      {data.intel.length ? <ul className="grid gap-4">{data.intel.map((item) => (
        <li key={item.id}><Link to={`/app/sharing?open=${item.id}`} className="text-sm font-medium hover:text-signal">{item.title}</Link><div className="mt-1.5 flex flex-wrap items-center gap-2"><TlpBadge value={item.tlp} /><OriginBadge value={item.origin} /><When at={item.created_at} className="text-[13px]" /></div></li>))}</ul>
        : <Empty title="Nothing shared yet">Intelligence from other organizations appears here.</Empty>}
    </Card>
  )
}

function TransfersPanel({ className }: { className?: string }) {
  const me = useMe()
  const { data } = useApi<Transfer[]>('/custody/transfers')
  const { busy, error, run } = useAction()
  const waiting = data?.filter((t) => t.status === 'pending' && t.to.id === me.id) ?? []
  const decide = (id: string, decision: string) => run(() => change('POST', `/custody/transfers/${id}?decision=${decision}`))
  return (
    <Card title="Custody waiting for you" className={className} action={more('/app/custody')}>
      {waiting.length ? <ul className="grid gap-3">{waiting.map((t) => (
        <li key={t.id} className="rounded-lg border border-medium/30 bg-medium/5 p-4"><p className="text-sm font-medium"><Link to={`/app/evidence/${t.evidence.id}`} className="hover:text-signal">{t.evidence.reference}: {t.evidence.filename}</Link></p><p className="mt-1 text-[13px] text-muted">From {t.from.name}: {t.reason}</p>
          <div className="mt-3 flex gap-2"><Button size="sm" variant="primary" busy={busy} onClick={() => void decide(t.id, 'accepted')}>Accept custody</Button><Button size="sm" disabled={busy} onClick={() => void decide(t.id, 'rejected')}>Reject</Button></div></li>))}</ul>
        : <Empty icon={Check} title="Nothing is waiting">Transfers from other people appear here for you to accept.</Empty>}
      {error && <p role="alert" className="mt-3 text-sm text-critical">{error.message}</p>}
    </Card>
  )
}

function CasesPanel({ className }: { className?: string }) {
  const { data } = useApi<Investigation[]>('/investigations')
  return (
    <Card title="Your investigations" className={className} action={more('/app/investigations')}>
      {!data ? <Loading rows={2} /> : data.length ? <ul className="grid gap-3">{data.slice(0, 4).map((c) => (
        <li key={c.id}><Link to={`/app/investigations/${c.id}`} className="block rounded-lg border border-line px-4 py-3 hover:border-line-strong"><span className="flex items-start justify-between gap-3"><span className="text-sm font-medium">{c.title}</span><StatusBadge value={c.status} /></span>
          <span className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-faint"><span className="font-mono">{c.reference}</span>{count(c.evidence_count, 'evidence file')}, {count(c.incident_count, 'incident')}<OriginBadge value={c.origin} /></span></Link></li>))}</ul>
        : <Empty title="No investigations yet">You will see a case here once you are assigned to it.</Empty>}
    </Card>
  )
}

function TasksPanel({ className }: { className?: string }) {
  const { data } = useApi<Task[]>('/tasks?mine=true')
  const open = data?.filter((t) => t.status !== 'done')
  return (
    <Card title="Your tasks" className={className} action={more('/app/response?mine=1')}>
      {!open ? <Loading rows={2} /> : open.length ? <ul className="grid gap-3">{open.slice(0, 6).map((t) => <li key={t.id}><Link to={`/app/incidents/${t.incident!.id}?tab=response`} className="block text-sm hover:text-signal">{t.title}<span className="block text-[13px] text-faint">{t.incident!.reference}: {t.incident!.title}</span></Link></li>)}</ul>
        : <Empty icon={ClipboardCheck} title="No open tasks">Work assigned to you appears here.</Empty>}
    </Card>
  )
}

function AlertsPanel({ className }: { className?: string }) {
  const { data } = useApi<Alert[]>('/alerts')
  const active = data?.filter((a) => a.status === 'active')
  return (
    <Card title="Early warnings" description="Patterns in reports, not predictions" className={className} action={more('/app/early-warning')}>
      {!active ? <Loading rows={2} /> : active.length ? <ul className="grid gap-3.5">{active.slice(0, 4).map((a) => <li key={a.id}><Link to="/app/early-warning" className="text-sm font-medium hover:text-signal">{a.title}</Link><p className="mt-0.5 line-clamp-2 text-[13px] text-muted">{a.observations[0]}</p></li>)}</ul>
        : <Empty title="No active warnings" />}
    </Card>
  )
}

function FeedPanel() {
  const { data } = useApi<Feed & { items: Vulnerability[] }>('/vulnerabilities?limit=4', 60_000)
  return (
    <Card title="Actively used vulnerabilities" description="Worldwide, newest first" action={more('/app/vulnerabilities')}>
      {!data ? <Loading rows={3} /> : data.items.length ? <><ul>{data.items.map((item) => <VulnerabilityItem key={item.cve} item={item} />)}</ul><FeedSource feed={data} className="mt-4 border-t border-line pt-3" /></>
        : <Empty title={data.enabled ? 'The list is being downloaded' : 'The feed is turned off'} />}
    </Card>
  )
}

interface Focus { text: string; actions: [string, string, LucideIcon][] }
const FOCUS: Record<Role, Focus> = {
  admin: { text: 'The national picture across all member organizations.', actions: [['Relationship graph', '/app/graph', Network], ['Emergency rooms', '/app/emergency', ShieldAlert]] },
  police: { text: 'Your cases, the evidence you hold and the incidents open to investigators.', actions: [['Investigations', '/app/investigations', FileLock2], ['Relationship graph', '/app/graph', Network]] },
  forensic: { text: 'Evidence and cases assigned to you.', actions: [['Evidence vault', '/app/evidence', FileLock2], ['Tamper detection lab', '/app/integrity-lab', Fingerprint]] },
  org_officer: { text: 'The security situation of your organization.', actions: [['Analyse a message', '/app/copilot', Bot], ['Response tasks', '/app/response', ClipboardCheck]] },
  legal: { text: 'Cases you were asked to review, with the state of their evidence. Your access is read-only.', actions: [['Chain of custody', '/app/custody', FileLock2], ['Tamper detection lab', '/app/integrity-lab', Fingerprint]] },
  analyst: { text: 'Patterns and connections across incidents open to analysts.', actions: [['Relationship graph', '/app/graph', Network], ['Analyse a report', '/app/copilot', Bot]] },
}

export function Overview() {
  const me = useMe()
  const request = useApi<Data>('/overview', 30_000)
  const [reporting, setReporting] = useState(false)
  const focus = FOCUS[me.role]
  return (
    <>
      <PageHeader title={me.role === 'org_officer' ? me.org : me.role === 'admin' ? 'National overview' : 'Overview'} description={focus.text} help={request.data && `Numbers are counted from saved records. Your view covers: ${request.data.scope}.`}
        actions={<>{focus.actions.map(([label, to, Icon]) => <LinkButton key={to} to={to} icon={Icon}>{label}</LinkButton>)}{me.can('incident.create') && <Button variant="primary" icon={Plus} onClick={() => setReporting(true)}>Report incident</Button>}</>} />
      <Loaded request={request} rows={6}>{(data) => {
        const categories = <CountChart title="Attack types" items={data.categories} names={CATEGORIES} />
        const severity = <Card title="Severity"><SeverityBar items={data.severities} /></Card>
        const cases = <ActivityPanel only="investigation" title="Latest investigation activity" />
        const custody = <ActivityPanel only="custody" title="Latest custody events" />
        const trend = <TrendChart trend={data.trend} />
        const pair = (a: ReactNode, b: ReactNode) => <div className="grid gap-4 md:grid-cols-2">{a}{b}</div>
        const layouts: Record<Role, [ReactNode, ReactNode]> = {
          admin: [<><MapPanel /><OperationsPanel data={data} />{trend}{pair(categories, severity)}</>, <><ActivityPanel /><FeedPanel /><EvidencePanel data={data} /><IntelPanel data={data} />{cases}</>],
          police: [<><CasesPanel /><MapPanel /><OperationsPanel data={data} />{trend}</>, <><TransfersPanel /><EvidencePanel data={data} />{cases}<IntelPanel data={data} />{severity}</>],
          forensic: [<><CasesPanel />{custody}{cases}</>, <><TransfersPanel /><EvidencePanel data={data} /><TasksPanel /><AlertsPanel /></>],
          org_officer: [<><OperationsPanel data={data} /><MapPanel />{trend}{pair(categories, severity)}</>, <><TasksPanel /><AlertsPanel /><FeedPanel /><IntelPanel data={data} /><ActivityPanel /></>],
          legal: [<><CasesPanel />{custody}</>, <><EvidencePanel data={data} />{cases}</>],
          analyst: [<><MapPanel />{trend}{pair(categories, severity)}</>, <><AlertsPanel /><FeedPanel /><IntelPanel data={data} /><ActivityPanel /></>],
        }
        const [main, side] = layouts[me.role]
        return (
          <div className="grid gap-4">
            <Metrics data={data} />
            <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]"><div className="grid min-w-0 gap-4">{main}</div><div className="grid min-w-0 gap-4">{side}</div></div>
          </div>
        )
      }}</Loaded>
      <IncidentForm open={reporting} onClose={() => setReporting(false)} />
    </>
  )
}
