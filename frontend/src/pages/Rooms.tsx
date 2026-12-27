import { Plus, Siren } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { OriginBadge, SeverityBadge, StatusBadge, useToast, When } from '../components/bits'
import { ProgressLine } from '../components/incidents'
import { Button, Check, Empty, FormDialog, Input, Loaded, PageHeader, Select, TextArea } from '../components/ui'
import { ApiError, change, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { count, ORG_KINDS } from '../lib/format'
import type { Incident, Org, Room } from '../lib/types'

function RoomForm({ incidentId, onClose }: { incidentId: string; onClose: () => void }) {
  const me = useMe()
  const navigate = useNavigate()
  const toast = useToast()
  const { data: incidents } = useApi<Incident[]>('/incidents')
  const { data: orgs } = useApi<Org[]>('/organizations')
  const [members, setMembers] = useState<Record<string, string>>({})
  const [incident, setIncident] = useState(incidentId)
  if (!incidents || !orgs) return null
  const open = incidents.filter((i) => !['resolved', 'closed'].includes(i.status))
  const affected = open.find((i) => i.id === (incident || open[0]?.id))?.org.id
  return (
    <FormDialog open onClose={onClose} wide title="Open an emergency room" submit="Open the room" description="Members can see the incident, share updates and work on its tasks together."
      onSubmit={async (data) => {
        const chosen = Object.entries(members).map(([org_id, responsibility]) => ({ org_id, responsibility }))
        if (!chosen.length) throw new ApiError(422, 'Choose at least one organization')
        const room = await change<Room>('POST', '/rooms', { name: data.get('name'), objective: data.get('objective'), incident_id: data.get('incident_id'), members: chosen })
        toast(`${room.reference} is open. Its members were notified.`)
        navigate(`/app/emergency/${room.id}`)
      }}>
      <Select label="Incident" name="incident_id" value={incident || (open[0]?.id ?? '')} onChange={(e) => setIncident(e.target.value)} options={Object.fromEntries(open.map((i) => [i.id, `${i.reference}: ${i.title}`]))} />
      <Input label="Room name" name="name" required minLength={3} maxLength={200} placeholder="Hospital ransomware response" />
      <TextArea label="Objective" name="objective" rows={2} placeholder="Restore patient systems safely and stop the attack from spreading" />
      <fieldset className="grid gap-2"><legend className="mb-1.5 text-[13px] font-medium">Organizations and their responsibility</legend>
        <p className="text-[13px] text-faint">Your organization and the affected one are always included.</p>
        {orgs.filter((o) => o.id !== me.org_id && o.id !== affected && !o.generated).map((o) => (
          <div key={o.id} className="grid gap-2 sm:grid-cols-2"><Check label={o.name} hint={ORG_KINDS[o.kind]} checked={o.id in members} onChange={(e) => setMembers((old) => { const next = { ...old }; if (e.target.checked) next[o.id] = ''; else delete next[o.id]; return next })} />
            {o.id in members && <input aria-label={`Responsibility of ${o.name}`} maxLength={300} placeholder="What should they do?" className="field" value={members[o.id]} onChange={(e) => setMembers({ ...members, [o.id]: e.target.value })} />}</div>))}
      </fieldset>
    </FormDialog>
  )
}

export function Rooms() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const [form, setForm] = useState(params.has('incident'))
  const request = useApi<Room[]>('/rooms', 30_000)
  return (
    <>
      <PageHeader title="Emergency Cyber Coordination" crumbs={[['Emergency Coordination']]} description="One shared room per serious incident. Every member sees the same facts, tasks and updates." actions={me.can('room.manage') && <Button variant="primary" icon={Plus} onClick={() => setForm(true)}>Open a room</Button>} />
      <Loaded request={request}>{(rooms) => rooms.length ? (
        <div className="grid gap-4 lg:grid-cols-2">{rooms.map((room) => (
          <Link key={room.id} to={`/app/emergency/${room.id}`} className="card p-5 transition-colors hover:border-line-strong">
            <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-[13px] text-faint">{room.reference}</span><StatusBadge value={room.status} label={room.status === 'active' ? 'Active' : 'Closed'} /><SeverityBadge value={room.incident.severity} /><OriginBadge value={room.incident.origin} /></div>
            <h2 className="mt-3 text-lg font-semibold">{room.name}</h2><p className="mt-1 line-clamp-2 text-sm text-muted">{room.objective}</p>
            <p className="mt-4 mb-3 text-[13px] text-faint">{count(room.members.length, 'organization')}, opened <When at={room.created_at} /></p><ProgressLine progress={room.progress} />
          </Link>))}</div>
      ) : <div className="card"><Empty icon={Siren} title="No emergency rooms">{me.can('room.manage') ? 'Open a room when an incident needs several organizations to work together.' : 'You will see a room here when your organization is added to one.'}</Empty></div>}</Loaded>
      {form && me.can('room.manage') && <RoomForm incidentId={params.get('incident') ?? ''} onClose={() => { setForm(false); setParams({}, { replace: true }) }} />}
    </>
  )
}
