import { Microscope, Plus } from 'lucide-react'
import { count } from '../lib/format'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { OriginBadge, StatusBadge, useToast, When } from '../components/bits'
import { Button, Check, Empty, FormDialog, Input, Loaded, PageHeader, TextArea } from '../components/ui'
import { change, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import type { Incident, Investigation, Person } from '../lib/types'

function CaseForm({ onClose }: { onClose: () => void }) {
  const me = useMe()
  const navigate = useNavigate()
  const toast = useToast()
  const { data: people } = useApi<Person[]>('/investigations/people')
  const { data: incidents } = useApi<Incident[]>('/incidents')
  if (!people || !incidents) return null
  return (
    <FormDialog open onClose={onClose} wide title="Open an investigation" submit="Open investigation" description="You become the lead investigator. Only assigned people can see it."
      onSubmit={async (data) => {
        const created = await change<Investigation>('POST', '/investigations', { title: data.get('title'), summary: data.get('summary'), incident_ids: data.getAll('incident'), member_ids: data.getAll('member') })
        toast(`${created.reference} was opened`)
        navigate(`/app/investigations/${created.id}`)
      }}>
      <Input label="Title" name="title" required minLength={3} maxLength={200} /><TextArea label="Summary" name="summary" rows={3} placeholder="What is being investigated, and why?" />
      <fieldset><legend className="mb-2 text-[13px] font-medium">Incidents</legend><div className="grid max-h-56 gap-2 overflow-y-auto pr-1">{incidents.filter((i) => !['closed'].includes(i.status)).map((i) => <Check key={i.id} name="incident" value={i.id!} label={`${i.reference}: ${i.title}`} hint={`${i.org.name}, ${i.state}`} />)}</div></fieldset>
      <fieldset><legend className="mb-2 text-[13px] font-medium">Team</legend><div className="grid gap-2 sm:grid-cols-2">{people.filter((p) => p.id !== me.id).map((p) => <Check key={p.id} name="member" value={p.id} label={p.name} hint={`${p.role_label}, ${p.org}`} />)}</div></fieldset>
    </FormDialog>
  )
}

export function Investigations() {
  const me = useMe()
  const [form, setForm] = useState(false)
  const request = useApi<Investigation[]>('/investigations', 30_000)
  return (
    <>
      <PageHeader title="Forensic Investigation Room" crumbs={[['Forensic Investigation Room']]} description={me.role === 'admin' ? 'All investigations. Evidence files stay closed to administrators.' : 'Investigations you are assigned to, with their incidents, evidence, notes and signed reports.'} actions={me.can('investigation.manage') && <Button variant="primary" icon={Plus} onClick={() => setForm(true)}>Open investigation</Button>} />
      <Loaded request={request}>{(items) => items.length ? (
        <div className="grid gap-4 lg:grid-cols-2">{items.map((c) => (
          <Link key={c.id} to={`/app/investigations/${c.id}`} className="card flex flex-col p-5 transition-colors hover:border-line-strong">
            <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-[13px] text-faint">{c.reference}</span><StatusBadge value={c.status} /><OriginBadge value={c.origin} /></div><h2 className="mt-3 text-lg font-semibold">{c.title}</h2><p className="mt-1 line-clamp-2 flex-1 text-sm leading-relaxed text-muted">{c.summary}</p>
            <p className="mt-4 border-t border-line pt-3 text-[13px] text-faint">{count(c.evidence_count, 'evidence file')}, {count(c.incident_count, 'incident')}, {c.members.length} people. Led by {c.lead.name}, opened <When at={c.created_at} /></p>
          </Link>))}</div>
      ) : <div className="card"><Empty icon={Microscope} title="No investigations">{me.can('investigation.manage') ? 'Open one to collect evidence and assign experts.' : 'You will see a case here once an investigator assigns you.'}</Empty></div>}</Loaded>
      {form && <CaseForm onClose={() => setForm(false)} />}
    </>
  )
}
