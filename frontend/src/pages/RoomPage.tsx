import { DoorClosed, Plus, Send, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { OriginBadge, SeverityBadge, StatusBadge, Timeline, useToast } from '../components/bits'
import { ProgressLine, TaskBoard } from '../components/incidents'
import { Button, Card, ErrorNote, FormDialog, Input, Loaded, PageHeader, Select, TextArea } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { ORG_KINDS } from '../lib/format'
import type { Org, RoomDetail } from '../lib/types'

export function RoomPage() {
  const { id } = useParams()
  const me = useMe()
  const toast = useToast()
  const request = useApi<RoomDetail>(`/rooms/${id}`, 8_000)
  const manage = request.data?.can_manage && request.data.status === 'active'
  const { data: orgs } = useApi<Org[]>(manage ? '/organizations' : null)
  const post = useAction()
  const remove = useAction()
  const [dialog, setDialog] = useState<'member' | 'close' | null>(null)
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    void post.run(async () => { await change('POST', `/rooms/${id}/updates`, { text: new FormData(form).get('text') }); form.reset() })
  }
  return (
    <Loaded request={request} rows={6}>{(room) => (
      <>
        <PageHeader title={room.name} crumbs={[['Emergency Coordination', '/app/emergency'], [room.reference]]} description={room.objective}
          badges={<><StatusBadge value={room.status} label={room.status === 'active' ? 'Active' : 'Closed'} /><SeverityBadge value={room.incident.severity} /><OriginBadge value={room.incident.origin} /></>}
          actions={manage && <Button variant="danger" icon={DoorClosed} onClick={() => setDialog('close')}>Close the room</Button>} />
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
          <div className="grid content-start gap-4">
            <Card title="Shared response" description={<Link to={`/app/incidents/${room.incident.id}`} className="hover:text-signal">{room.incident.reference}: {room.incident.title}</Link>}><ProgressLine progress={room.progress} /></Card>
            <TaskBoard tasks={room.tasks} incidentId={room.incident.id} orgs={room.members.map((m) => m.org)} canManage={me.can('task.manage') && (room.can_manage || room.members.some((m) => m.org.id === me.org_id))} open={room.status === 'active'} />
          </div>
          <div className="grid content-start gap-4">
            <Card title="Updates" description="Refreshes every few seconds">
              {room.can_post && <form onSubmit={send} className="mb-6 grid gap-3"><TextArea label="Tell the room" name="text" required minLength={3} rows={2} placeholder="What changed, and what happens next?" /><ErrorNote error={post.error} /><Button type="submit" size="sm" variant="primary" icon={Send} busy={post.busy} className="justify-self-start">Post update</Button></form>}
              <div className="max-h-[480px] overflow-y-auto pr-1"><Timeline items={[...room.updates].reverse()} /></div>
            </Card>
            <Card title="Organizations" action={manage && <Button size="sm" icon={Plus} onClick={() => setDialog('member')}>Add or edit</Button>}>
              <ErrorNote error={remove.error} className="mb-3" />
              <ul className="grid gap-4">{room.members.map((m) => {
                const open = room.tasks.filter((t) => t.org?.id === m.org.id && t.status !== 'done').length
                return <li key={m.org.id} className="flex items-start gap-3"><div className="min-w-0 flex-1"><p className="text-sm font-medium">{m.org.name}</p><p className="text-[13px] text-muted">{m.responsibility || ORG_KINDS[m.org.kind]}</p><p className="text-[13px] text-faint">{open ? `${open} open task${open === 1 ? '' : 's'}` : 'No open tasks'}</p></div>
                  {manage && m.org.id !== room.created_by.org_id && <button type="button" disabled={remove.busy} aria-label={`Remove ${m.org.name}`} onClick={() => void remove.run(async () => { await change('DELETE', `/rooms/${id}/members/${m.org.id}`); toast(`${m.org.name} was removed`) })} className="grid size-8 place-items-center rounded-lg text-faint hover:bg-raised hover:text-critical"><Trash2 size={15} aria-hidden /></button>}</li>
              })}</ul>
            </Card>
          </div>
        </div>
        <FormDialog open={dialog === 'member'} onClose={() => setDialog(null)} title="Add an organization, or change its responsibility" submit="Save" onSubmit={async (data) => { await change('PUT', `/rooms/${id}/members`, Object.fromEntries(data)); toast('Saved. New members were notified.') }}>
          <Select label="Organization" name="org_id" options={Object.fromEntries((orgs ?? []).filter((o) => !o.generated).map((o) => [o.id, o.name]))} /><Input label="Responsibility" name="responsibility" maxLength={300} placeholder="Check payment systems for the same indicators" />
        </FormDialog>
        <FormDialog open={dialog === 'close'} onClose={() => setDialog(null)} danger title="Close this room?" submit="Close the room" description={`Tasks still open: ${room.progress.total - room.progress.done}. The record stays readable, but nobody can post updates. This cannot be undone.`} onSubmit={async () => { await change('POST', `/rooms/${id}/close`); toast('The room is closed') }} />
      </>
    )}</Loaded>
  )
}
