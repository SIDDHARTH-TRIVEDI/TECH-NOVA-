import { Bot, ClipboardCheck, Network, Pencil, Plus, Share2, Siren } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Category, CopyText, EngineBadge, OriginBadge, SeverityBadge, StatusBadge, Timeline, useToast } from '../components/bits'
import { IncidentRegistration } from '../components/chain'
import { Risk } from '../components/datalab'
import { ProgressLine, RelatedIncident, TaskBoard } from '../components/incidents'
import { Badge, Button, Card, Empty, ErrorNote, Facts, FormDialog, Input, LinkButton, Loaded, Note, PageHeader, Select, Tabs, TextArea } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { formatTime, INDICATORS, SEVERITIES, STATUSES, VISIBILITY, words } from '../lib/format'
import type { IncidentDetail, Org, Person, RoomDetail } from '../lib/types'

export function ResponsePlan({ incident, orgs }: { incident: IncidentDetail; orgs?: Org[] }) {
  const me = useMe()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const manage = incident.can_edit && me.can('incident.manage')
  const own = orgs ?? [{ ...(incident.org as Org) }]
  if (!incident.plan)
    return (
      <div className="card"><Empty icon={ClipboardCheck} title="No response plan yet" action={manage && <Button variant="primary" busy={busy} onClick={() => void run(async () => { await change('POST', `/incidents/${incident.id}/plan`); toast('Response plan created') })}>Create the plan</Button>}>
        {manage ? 'The copilot prepares steps for this type of incident. People carry them out: nothing runs automatically.' : 'The reporting organization can create one.'}</Empty><ErrorNote error={error} className="m-4" /></div>
    )
  return (
    <div className="grid gap-4">
      <Card title="Assessment" action={<EngineBadge label={incident.plan.engine} usesAi={incident.plan.uses_ai} />}>
        <p className="max-w-3xl text-sm leading-relaxed whitespace-pre-line text-muted">{incident.plan.assessment}</p>
        <div className="mt-4 flex flex-wrap items-center gap-2 text-[13px]"><span className="text-faint">Teams to involve</span>{incident.plan.teams.map((t) => <Badge key={t}>{t}</Badge>)}</div>
        <div className="mt-5 max-w-lg"><ProgressLine progress={incident.progress} /></div>
        <Note className="mt-4">This is advice for people. The platform never changes other systems by itself.</Note>
      </Card>
      <TaskBoard tasks={incident.tasks} incidentId={incident.id} orgs={own} canManage={incident.can_edit && me.can('task.manage')} open={!['resolved', 'closed'].includes(incident.status)} />
    </div>
  )
}

function Manage({ incident }: { incident: IncidentDetail }) {
  const me = useMe()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const { data: people } = useApi<Person[]>(`/incidents/${incident.id}/people`)
  const save = (body: object, text: string) => void run(async () => { await change('PATCH', `/incidents/${incident.id}`, body); toast(text) })
  return (
    <Card title="Manage">
      <div className="grid gap-4">
        <Select label="Status" value={incident.status} disabled={busy} options={STATUSES} onChange={(e) => save({ status: e.target.value }, 'Status saved')} />
        <Select label="Severity" value={incident.severity} disabled={busy} options={Object.fromEntries(SEVERITIES.map((s) => [s, words(s)]))} onChange={(e) => save({ severity: e.target.value }, 'Severity saved')} />
        <Select label="Responsible person" value={incident.assignee?.id ?? ''} disabled={busy || !people} onChange={(e) => save({ assignee_id: e.target.value || null }, 'Assignment saved')}>
          <option value="">Nobody</option>{people?.filter((p) => p.can_lead || p.id === incident.assignee?.id).map((p) => <option key={p.id} value={p.id}>{p.name}, {p.org}</option>)}
        </Select>
        {(incident.org.id === me.org_id || me.role === 'admin') && <Select label="Who can see it?" value={incident.visibility} disabled={busy} options={VISIBILITY} onChange={(e) => save({ visibility: e.target.value }, 'Visibility saved')} />}
        <ErrorNote error={error} />
      </div>
    </Card>
  )
}

function Details({ incident }: { incident: IncidentDetail }) {
  const me = useMe()
  const toast = useToast()
  const note = useAction()
  const [adding, setAdding] = useState(false)
  const manage = incident.can_edit && me.can('incident.manage')
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    void note.run(async () => { await change('POST', `/incidents/${incident.id}/notes`, { text: new FormData(form).get('text') }); form.reset(); toast('Note added') })
  }
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="grid content-start gap-4">
        <Card title="What happened"><p className="text-sm leading-relaxed break-words whitespace-pre-line">{incident.description}</p></Card>
        <Card title="Indicators" description="Technical traces from the report. They are compared with every other incident." action={manage && <Button size="sm" icon={Plus} onClick={() => setAdding(true)}>Add</Button>}>
          {incident.indicators.length ? <ul className="grid gap-2">{incident.indicators.map((i) => <li key={i.id} className="flex items-start gap-3 text-sm"><Badge className="w-28 shrink-0 justify-center">{INDICATORS[i.type]}</Badge><CopyText value={i.value} label={INDICATORS[i.type]} /></li>)}</ul> : <Empty title="No indicators">Add a domain, address or file hash so the platform can find related incidents.</Empty>}
        </Card>
        <Card title="Activity">
          {manage && <form onSubmit={send} className="mb-6 grid gap-3"><TextArea label="Add a note" name="text" required minLength={3} rows={2} /><ErrorNote error={note.error} /><Button type="submit" size="sm" busy={note.busy} className="justify-self-start">Add note</Button></form>}
          <Timeline items={[...incident.events].reverse()} />
        </Card>
      </div>
      <div className="grid content-start gap-4">
        {manage && <Manage incident={incident} />}
        <IncidentRegistration id={incident.id} />
        <Card title="Record"><Facts className="sm:grid-cols-1" items={[['Risk score', <Risk key="r" value={incident.risk} />], ['Reported by', `${incident.reporter.name}, ${incident.reporter.org}`], ['Occurred', formatTime(incident.occurred_at)], ['Recorded', formatTime(incident.created_at!)], ['Place', [incident.city, incident.state].filter(Boolean).join(', ')], ['Visible to', VISIBILITY[incident.visibility!]], ...(incident.assignee && !manage ? [['Responsible', incident.assignee.name] as [string, string]] : []), ...(incident.dataset_id && me.can('datalab.use') ? [['Dataset', <Link key="d" to={`/app/data-lab/datasets/${incident.dataset_id}`} className="text-cyan hover:underline">Open in the Data Lab</Link>] as [string, React.ReactNode]] : [])]} /></Card>
        {incident.campaign && <Card title="Possible campaign"><p className="text-sm font-medium">{incident.campaign.name}</p><p className="mt-1 text-[13px] leading-relaxed text-muted">{incident.campaign.description}</p></Card>}
        {(incident.investigations.length > 0 || incident.rooms.length > 0) && <Card title="Used in"><ul className="grid gap-2.5 text-sm">{incident.investigations.map((i) => <li key={i.id}><Link to={`/app/investigations/${i.id}`} className="hover:text-signal"><span className="font-mono text-[13px] text-faint">{i.reference}</span> {i.title}</Link></li>)}{incident.rooms.map((r) => <li key={r.id}>{me.can('room.view') ? <Link to={`/app/emergency/${r.id}`} className="hover:text-signal"><span className="font-mono text-[13px] text-faint">{r.reference}</span> {r.name}</Link> : r.name}</li>)}</ul></Card>}
      </div>
      <FormDialog open={adding} onClose={() => setAdding(false)} title="Add an indicator" submit="Add indicator" onSubmit={async (data) => { await change('POST', `/incidents/${incident.id}/indicators`, [Object.fromEntries(data)]); toast('Indicator added and compared with other incidents') }}>
        <Select label="Type" name="type" options={INDICATORS} /><Input label="Value" name="value" required maxLength={200} hint="Written like example[.]test is fine too" />
      </FormDialog>
    </div>
  )
}

export function IncidentPage() {
  const { id } = useParams()
  const me = useMe()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [editing, setEditing] = useState(false)
  const request = useApi<IncidentDetail>(`/incidents/${id}`, 30_000)
  const activeRoom = request.data?.rooms.find((r) => r.status === 'active')
  const { data: room } = useApi<RoomDetail>(activeRoom && me.can('room.view') ? `/rooms/${activeRoom.id}` : null)
  return (
    <Loaded request={request} rows={6}>{(incident) => {
      const manage = incident.can_edit && me.can('incident.manage')
      const mayShare = me.can('intel.share') && (incident.org.id === me.org_id || me.role === 'admin' || me.role === 'police')
      return (
        <>
          <PageHeader title={incident.title} crumbs={[['Incident Management', '/app/incidents'], [incident.reference]]}
            badges={<><SeverityBadge value={incident.severity} /><StatusBadge value={incident.status} /><Badge><Category value={incident.category} /></Badge><OriginBadge value={incident.origin} /></>} description={`${incident.org.name}, ${[incident.city, incident.state].filter(Boolean).join(', ')}`}
            actions={<>
              {me.can('copilot.use') && <LinkButton to={`/app/copilot?incident=${incident.id}`} icon={Bot}>Analyse</LinkButton>}
              {me.can('alert.view') && <LinkButton to={`/app/graph?focus=${incident.id}`} icon={Network}>Graph</LinkButton>}
              {mayShare && <LinkButton to={`/app/sharing?incident=${incident.id}`} icon={Share2}>Share</LinkButton>}
              {me.can('room.manage') && !activeRoom && !['resolved', 'closed'].includes(incident.status) && <LinkButton to={`/app/emergency?incident=${incident.id}`} icon={Siren}>Open a room</LinkButton>}
              {manage && <Button icon={Pencil} onClick={() => setEditing(true)}>Edit</Button>}
            </>} />
          <Tabs value={params.get('tab') ?? 'details'} onChange={(tab) => setParams({ tab }, { replace: true })} tabs={[
            { key: 'details', label: 'Details', content: <Details incident={incident} /> },
            { key: 'response', label: 'Response plan', count: incident.progress.total, content: <ResponsePlan incident={incident} orgs={room?.members.map((m) => m.org)} /> },
            { key: 'related', label: 'Related incidents', count: incident.related.length, content: incident.related.length ? (
              <div className="grid gap-3"><Note>These incidents share indicators or wording. That suggests a connection, but it does not prove the same attacker is responsible.</Note>{incident.related.map((r, i) => <RelatedIncident key={i} {...r} />)}</div>
            ) : <div className="card"><Empty icon={Network} title="No related incidents">New reports are compared with this one automatically.</Empty></div> },
          ]} />
          <FormDialog open={editing} onClose={() => setEditing(false)} title="Edit the incident" submit="Save changes" wide onSubmit={async (data) => { await change('PATCH', `/incidents/${incident.id}`, Object.fromEntries(data)); toast('Incident saved') }}>
            <Input label="Title" name="title" required minLength={3} maxLength={200} defaultValue={incident.title} /><TextArea label="What happened?" name="description" required minLength={3} rows={8} defaultValue={incident.description} />
          </FormDialog>
        </>
      )
    }}</Loaded>
  )
}
