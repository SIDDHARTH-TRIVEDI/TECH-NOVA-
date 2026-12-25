import { ClipboardCheck } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { OriginBadge, SeverityBadge, StatusBadge } from '../components/bits'
import { ProgressLine } from '../components/incidents'
import { Card, cn, Empty, Loaded, PageHeader, Select, Tabs } from '../components/ui'
import { useApi } from '../lib/api'
import { PHASES } from '../lib/format'
import type { Incident, IncidentDetail, Task } from '../lib/types'
import { ResponsePlan } from './IncidentPage'

function TaskList({ tasks }: { tasks: Task[] }) {
  if (!tasks.length) return <div className="card"><Empty icon={ClipboardCheck} title="No tasks here">Tasks assigned to you show up here with the incident they belong to.</Empty></div>
  return (
    <Card bodyClass="px-5 py-2">
      <ul>{tasks.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line py-3 last:border-0">
          <div className="min-w-0 flex-1 basis-64"><Link to={`/app/response?incident=${t.incident!.id}`} className="text-sm font-medium hover:text-signal">{t.title}</Link><p className="text-[13px] text-faint">{PHASES[t.phase]}, {t.incident!.reference}: {t.incident!.title}</p></div>
          <SeverityBadge value={t.incident!.severity} /><StatusBadge value={t.status} />
        </li>))}</ul>
    </Card>
  )
}

function Plan({ id }: { id: string }) {
  const request = useApi<IncidentDetail>(`/incidents/${id}`)
  return <Loaded request={request}>{(incident) => <div className="grid gap-4"><div className="flex flex-wrap items-center gap-2"><h2 className="mr-2 text-lg font-semibold"><Link to={`/app/incidents/${incident.id}`} className="hover:text-signal">{incident.title}</Link></h2><SeverityBadge value={incident.severity} /><StatusBadge value={incident.status} /><OriginBadge value={incident.origin} /></div><ResponsePlan incident={incident} /></div>}</Loaded>
}

export function Response() {
  const [params, setParams] = useSearchParams()
  const mine = useApi<Task[]>('/tasks?mine=true')
  const all = useApi<Task[]>('/tasks')
  const incidents = [...new Map((all.data ?? []).map((t) => [t.incident!.id!, t.incident!])).values()] as (Incident & { id: string })[]
  const active = incidents.filter((i) => !['resolved', 'closed'].includes(i.status))
  const order = { critical: 0, high: 1, medium: 2, low: 3 }
  active.sort((a, b) => order[a.severity] - order[b.severity])
  const chosen = params.get('incident') ?? active[0]?.id
  const progress = (id: string) => {
    const own = all.data!.filter((t) => t.incident!.id === id)
    const done = own.filter((t) => t.status === 'done').length
    return { done, total: own.length, percent: Math.round((100 * done) / own.length) }
  }
  const open = mine.data?.filter((t) => t.status !== 'done') ?? []
  return (
    <>
      <PageHeader title="Incident Response Copilot" crumbs={[['Incident Response Copilot']]} description="A plan for each incident, based on proven response steps. Assign tasks, finish them and follow the progress."
        help="Plans come from built-in playbooks for each attack type. They are advice: the platform never blocks, deletes or isolates anything itself." />
      <Tabs value={params.get('mine') ? 'mine' : 'plans'} onChange={(tab) => setParams(tab === 'mine' ? { mine: '1' } : {}, { replace: true })} tabs={[
        { key: 'plans', label: 'Active plans', count: active.length, content: (
          <Loaded request={all}>{() => !chosen ? <div className="card"><Empty icon={ClipboardCheck} title="No active response">A plan is prepared when an incident is reported.</Empty></div> : (
            <div className="grid gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
              <div className="lg:hidden"><Select label="Incident" value={chosen} onChange={(e) => setParams({ incident: e.target.value }, { replace: true })} options={Object.fromEntries(active.map((i) => [i.id, `${i.reference}: ${i.title}`]))} /></div>
              <ul className="hidden content-start gap-2 lg:grid">{active.map((i) => (
                <li key={i.id}><button type="button" aria-pressed={i.id === chosen} onClick={() => setParams({ incident: i.id }, { replace: true })} className={cn('card w-full p-4 text-left transition-colors hover:border-line-strong', i.id === chosen && 'border-signal/50 bg-signal/5')}>
                  <span className="flex items-center justify-between gap-2"><span className="font-mono text-xs text-faint">{i.reference}</span><SeverityBadge value={i.severity} /></span><span className="mt-2 mb-3 line-clamp-2 block text-sm font-medium">{i.title}</span><ProgressLine progress={progress(i.id)} /></button></li>))}</ul>
              <Plan key={chosen} id={chosen} />
            </div>
          )}</Loaded>
        ) },
        { key: 'mine', label: 'Your tasks', count: open.length, content: <Loaded request={mine}>{() => <TaskList tasks={open} />}</Loaded> },
      ]} />
    </>
  )
}
