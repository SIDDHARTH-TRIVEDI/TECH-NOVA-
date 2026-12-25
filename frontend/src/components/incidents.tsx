// Pieces shared by the pages about incidents and response.
import { Check, ChevronRight, Link2, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { CATEGORIES, formatTime, INDICATORS, localInput, PHASES, SEVERITIES, VISIBILITY, words } from '../lib/format'
import type { Incident, IncidentDetail, Indicator, Org, Person, Phase, Progress, Reason, SystemInfo, Task } from '../lib/types'
import { Category, OriginBadge, SeverityBadge, StatusBadge, useToast, When } from './bits'
import { Badge, Button, cn, Dialog, ErrorNote, FormDialog, Input, Meter, Select, TextArea } from './ui'

export function IncidentRow({ incident, extra }: { incident: Incident; extra?: React.ReactNode }) {
  const content = (
    <>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-faint"><span className="font-mono">{incident.reference}</span><Category value={incident.category} /><OriginBadge value={incident.origin} /></p>
        <p className="mt-0.5 truncate text-sm font-medium">{incident.title}</p>
        <p className="truncate text-[13px] text-muted">{incident.org.name}, {incident.city || incident.state} <When at={incident.occurred_at} className="ml-1" /></p>
        {extra}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5"><SeverityBadge value={incident.severity} /><StatusBadge value={incident.status} /></div>
    </>
  )
  return incident.id
    ? <Link to={`/app/incidents/${incident.id}`} className="flex items-start gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-raised">{content}</Link>
    : <div className="flex items-start gap-3 px-3 py-2.5 opacity-70">{content}</div>
}

export function Reasons({ reasons }: { reasons: Reason[] }) {
  return (
    <ul className="grid gap-1.5 text-[13px]">{reasons.map((reason, i) => (
      <li key={i} className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-signal" aria-hidden /><span className="min-w-0 text-muted">{reason.value && <span className="block font-mono break-all text-ink">{INDICATORS[reason.type!]}: {reason.value}</span>}{reason.text}</span></li>))}
    </ul>
  )
}
export function Strength({ value }: { value: number }) {
  return <span className="flex items-center gap-2 text-[13px] text-muted"><Meter percent={value} label="Strength of the connection" className="w-20" /><span><span className="font-mono text-ink">{value}</span>/100</span></span>
}

export function IncidentForm({ open, onClose, start }: { open: boolean; onClose: () => void; start?: Partial<Incident & { description: string }> }) {
  const me = useMe()
  const navigate = useNavigate()
  const toast = useToast()
  const { data: options } = useApi<{ states: string[]; cities: string[] }>(open ? '/incidents/options' : null)
  const { data: system } = useApi<SystemInfo>(open ? '/settings' : null)
  const [indicators, setIndicators] = useState<Indicator[]>([])
  const [draft, setDraft] = useState<Indicator>({ type: 'domain', value: '' })
  const add = () => {
    if (!draft.value.trim()) return
    setIndicators([...indicators, { ...draft, value: draft.value.trim() }])
    setDraft({ ...draft, value: '' })
  }
  if (!options || !system) return null
  return (
    <FormDialog open={open} onClose={onClose} wide submit="Report incident" title="Report an incident" description={`It will be reported by ${me.org}. A response plan is prepared automatically.`}
      onSubmit={async (data) => {
        const body = Object.fromEntries(data)
        const pending = draft.value.trim() ? [{ ...draft, value: draft.value.trim() }] : []
        const created = await change<IncidentDetail>('POST', '/incidents', { ...body, occurred_at: new Date(String(body.occurred_at)).toISOString(), indicators: [...indicators, ...pending] })
        toast(`${created.reference} was reported`)
        setIndicators([])
        setDraft({ type: 'domain', value: '' })
        navigate(`/app/incidents/${created.id}`)
      }}>
      <Input label="Title" name="title" required minLength={3} maxLength={200} defaultValue={start?.title} placeholder="Fake KYC emails sent to customers" />
      <TextArea label="What happened?" name="description" required minLength={3} rows={5} defaultValue={start?.description} hint="Links, addresses and file hashes in the text are found automatically. Links are never opened." />
      <div className="grid gap-4 sm:grid-cols-2">
        <Select label="Attack type" name="category" options={CATEGORIES} defaultValue={start?.category ?? 'phishing'} />
        <Select label="Severity" name="severity" options={Object.fromEntries(SEVERITIES.map((s) => [s, words(s)]))} defaultValue={start?.severity ?? 'medium'} />
        <Select label="State or union territory" name="state" defaultValue={me.organization.state} options={Object.fromEntries(options.states.map((s) => [s, s]))} />
        <Input label="City" name="city" list="cities" maxLength={60} defaultValue={me.organization.city} hint="Known cities get an exact place on the map" />
        <Input label="When did it happen?" name="occurred_at" type="datetime-local" required defaultValue={localInput()} />
        <Select label="Who can see it?" name="visibility" options={VISIBILITY} defaultValue={system.general.default_visibility} />
      </div>
      <datalist id="cities">{options.cities.map((c) => <option key={c} value={c} />)}</datalist>
      <div>
        <div className="flex items-end gap-2">
          <Select label="Indicator" className="w-36 shrink-0" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })} options={INDICATORS} />
          <Input label="Value (optional)" className="flex-1" value={draft.value} maxLength={200} onChange={(e) => setDraft({ ...draft, value: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }} />
          <Button icon={Plus} onClick={add} className="h-[38px]">Add</Button>
        </div>
        {indicators.length > 0 && <div className="mt-2.5 flex flex-wrap gap-2">{indicators.map((i, n) => (
          <button key={n} type="button" onClick={() => setIndicators(indicators.filter((_, m) => m !== n))} aria-label={`Remove ${i.value}`}><Badge className="font-mono">{i.value} ×</Badge></button>))}</div>}
      </div>
    </FormDialog>
  )
}

export function ProgressLine({ progress }: { progress: Progress }) {
  return <div className="flex items-center gap-3 text-[13px] text-muted"><Meter percent={progress.percent} label="Response progress" className="min-w-16 flex-1" /><span className="whitespace-nowrap"><span className="font-mono text-ink">{progress.done}</span> of {progress.total} tasks</span></div>
}

function TaskItem({ task, incidentId, orgs, canManage, open }: { task: Task; incidentId: string; orgs: Org[]; canManage: boolean; open: boolean }) {
  const me = useMe()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [editing, setEditing] = useState(false)
  const { data: people } = useApi<Person[]>(editing ? `/incidents/${incidentId}/people` : null)
  const may = open && (canManage || task.assignee?.id === me.id || (task.org?.id === me.org_id && me.can('task.manage')))
  const save = (body: object, done?: string) => run(async () => { await change('PATCH', `/tasks/${task.id}`, body); if (done) toast(done) })
  const finished = task.status === 'done'
  return (
    <li className="border-b border-line py-3 last:border-0">
      <div className="flex items-start gap-3">
        <button type="button" role="checkbox" aria-checked={finished} aria-label={`${task.title}: ${finished ? 'done' : 'not done'}`} disabled={!may || busy}
          onClick={() => void save({ status: finished ? 'pending' : 'done' }, finished ? undefined : 'Task finished')}
          className={cn('mt-0.5 grid size-5 shrink-0 place-items-center rounded-md border transition-colors disabled:opacity-50', finished ? 'border-signal bg-signal text-[#04150f]' : 'border-line-strong hover:border-signal')}>
          {finished && <Check size={14} strokeWidth={3} aria-hidden />}
        </button>
        <div className="min-w-0 flex-1">
          <p className={cn('text-sm font-medium', finished && 'text-muted')}>{task.title}</p>
          {task.detail && !finished && <p className="mt-0.5 text-[13px] text-muted">{task.detail}</p>}
          <p className="mt-1 flex flex-wrap items-center gap-x-2 text-[13px] text-faint">
            {finished && task.completed_by ? <>Done by {task.completed_by.name}{task.completed_at && <When at={task.completed_at} />}</> : <>{task.assignee ? task.assignee.name : 'Nobody assigned'}{task.org && `, ${task.org.name}`}</>}
          </p>
        </div>
        {task.status === 'in_progress' && <StatusBadge value="in_progress" />}
        {may && !finished && <Button size="sm" variant="ghost" onClick={() => setEditing(true)} aria-label={`Assign ${task.title}`}>Assign</Button>}
      </div>
      <ErrorNote error={error} className="mt-2" />
      {editing && (
        <Dialog open onClose={() => setEditing(false)} title={task.title} description={task.detail || undefined}>
          <div className="grid gap-4">
            <Select label="Status" value={task.status} disabled={busy} onChange={(e) => void save({ status: e.target.value })} options={{ pending: 'Pending', in_progress: 'In progress', done: 'Done' }} />
            {canManage && orgs.length > 1 && <Select label="Responsible organization" hint="Changing it removes the assigned person" value={task.org?.id ?? ''} disabled={busy} onChange={(e) => void save({ org_id: e.target.value })} options={Object.fromEntries(orgs.map((o) => [o.id, o.name]))} />}
            <Select label="Assigned to" value={task.assignee?.id ?? ''} disabled={busy || !people} onChange={(e) => void save({ assignee_id: e.target.value || null }, 'Assignment saved')}>
              <option value="">Nobody</option>
              {people?.map((p) => <option key={p.id} value={p.id}>{p.name}, {p.org}</option>)}
            </Select>
            <ErrorNote error={error} />
            <Button variant="primary" className="justify-self-end" onClick={() => setEditing(false)}>Done</Button>
          </div>
        </Dialog>
      )}
    </li>
  )
}

/** The response tasks, grouped by phase. Also used in emergency rooms. */
export function TaskBoard({ tasks, incidentId, canManage, orgs = [], open = true }: { tasks: Task[]; incidentId: string; canManage: boolean; orgs?: Org[]; open?: boolean }) {
  const [adding, setAdding] = useState(false)
  const toast = useToast()
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 xl:grid-cols-2">
        {(Object.keys(PHASES) as Phase[]).map((phase) => {
          const items = tasks.filter((t) => t.phase === phase)
          const done = items.filter((t) => t.status === 'done').length
          return items.length > 0 && (
            <section key={phase} className="card px-5 pt-4 pb-2">
              <h3 className="flex items-center justify-between text-[15px] font-semibold">{PHASES[phase]}<span className={cn('font-mono text-xs font-normal', done === items.length ? 'text-signal' : 'text-faint')}>{done}/{items.length}</span></h3>
              <ul className="mt-1">{items.map((task) => <TaskItem key={task.id} {...{ task, incidentId, orgs, canManage, open }} />)}</ul>
            </section>
          )
        })}
      </div>
      {canManage && open && <Button icon={Plus} className="justify-self-start" onClick={() => setAdding(true)}>Add a task</Button>}
      <FormDialog open={adding} onClose={() => setAdding(false)} title="Add a task" submit="Add task" onSubmit={async (data) => {
        await change('POST', `/incidents/${incidentId}/tasks`, { ...Object.fromEntries(data) })
        toast('Task added')
      }}>
        <Select label="Phase" name="phase" options={PHASES} />
        <Input label="Task" name="title" required minLength={3} maxLength={200} />
        <TextArea label="Details" name="detail" rows={3} />
        {orgs.length > 1 && <Select label="Responsible organization" name="org_id" options={Object.fromEntries(orgs.map((o) => [o.id, o.name]))} />}
      </FormDialog>
    </div>
  )
}

export function RelatedIncident({ incident, strength, reasons, action }: { incident: Incident; strength: number; reasons: Reason[]; action?: React.ReactNode }) {
  return (
    <details className="group rounded-lg border border-line open:border-line-strong">
      <summary className="flex list-none items-center gap-3 px-4 py-3">
        <Link2 size={16} className="shrink-0 text-cyan" aria-hidden />
        <span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{incident.reference}: {incident.title}</span><span className="block text-[13px] text-muted">{incident.org.name}, {formatTime(incident.occurred_at)}</span></span>
        <Strength value={strength} /><ChevronRight size={16} className="shrink-0 text-faint transition-transform group-open:rotate-90" aria-hidden />
      </summary>
      <div className="border-t border-line px-4 py-3"><p className="mb-2 text-[13px] font-medium">Why they may be connected</p><Reasons reasons={reasons} /><div className="mt-3 flex items-center gap-3">{incident.id && <Link to={`/app/incidents/${incident.id}`} className="text-[13px] text-cyan hover:underline">Open the incident</Link>}{action}</div></div>
    </details>
  )
}
