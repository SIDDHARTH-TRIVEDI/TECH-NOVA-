import { Download, FileLock2, FilePen, Pencil, PenLine, Plus, Trash2, Upload, UserPlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { CopyText, OriginBadge, StatusBadge, Timeline, useToast } from '../components/bits'
import { IncidentRow, RelatedIncident } from '../components/incidents'
import { Badge, Button, Card, Empty, ErrorNote, FormDialog, Input, Loaded, Note, PageHeader, Select, Tabs, TextArea } from '../components/ui'
import { change, download, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { formatTime } from '../lib/format'
import type { ForensicReport, Incident, InvestigationDetail, Person } from '../lib/types'
import { EvidenceCard, UploadDialog } from './Evidence'

function Report({ report }: { report: ForensicReport }) {
  const me = useMe()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [ask, setAsk] = useState<'sign' | 'delete' | null>(null)
  const mine = report.author.id === me.id && report.status === 'draft'
  return (
    <Card title={report.title} description={`${report.author.name}, ${report.author.org}, ${formatTime(report.finalized_at ?? report.created_at)}`} action={<div className="flex gap-2">{report.evidence && <Badge className="font-mono">{report.evidence.reference}</Badge>}<StatusBadge value={report.status} label={report.status === 'final' ? 'Signed' : 'Draft, visible only to you'} /></div>}>
      <dl className="grid gap-4 text-sm">{([['Method', report.methodology], ['Findings', report.findings], ['Conclusion', report.conclusion]] as const).map(([label, text]) => <div key={label}><dt className="text-[13px] text-faint">{label}</dt><dd className="mt-0.5 leading-relaxed whitespace-pre-line">{text}</dd></div>)}
        {report.signature && <div><dt className="text-[13px] text-faint">Signature (Ed25519)</dt><dd><CopyText value={report.signature} label="signature" className="text-xs text-muted" /></dd></div>}</dl>
      {mine && <div className="mt-5 border-t border-line pt-4">{ask ? <Note tone={ask === 'sign' ? 'medium' : 'critical'}>{ask === 'sign' ? 'After signing, nobody can change this report, not even you. The team will see it.' : 'This draft will be deleted for good.'}<div className="mt-3 flex gap-2"><Button size="sm" variant={ask === 'sign' ? 'primary' : 'danger'} busy={busy} onClick={() => void run(async () => { if (ask === 'sign') await change('POST', `/investigations/reports/${report.id}/finalize`); else await change('DELETE', `/investigations/reports/${report.id}`); toast(ask === 'sign' ? 'The report is signed' : 'The draft was deleted') })}>{ask === 'sign' ? 'Sign the report' : 'Delete the draft'}</Button><Button size="sm" variant="ghost" onClick={() => setAsk(null)}>Cancel</Button></div></Note>
        : <div className="flex gap-2"><Button size="sm" variant="primary" icon={PenLine} onClick={() => setAsk('sign')}>Sign</Button><Button size="sm" variant="ghost" icon={Trash2} onClick={() => setAsk('delete')}>Delete draft</Button></div>}<ErrorNote error={error} className="mt-3" /></div>}
    </Card>
  )
}

const NEXT: Record<string, string> = { open: 'Open', active: 'Active', review: 'In review' }
type Open = 'upload' | 'report' | 'edit' | 'member' | 'incident' | 'close' | null

export function InvestigationPage() {
  const { id } = useParams()
  const me = useMe()
  const toast = useToast()
  const request = useApi<InvestigationDetail>(`/investigations/${id}`, 20_000)
  const manage = request.data?.can.manage
  const [dialog, setDialog] = useState<Open>(null)
  const { data: people } = useApi<Person[]>(manage ? '/investigations/people' : null)
  const { data: incidents } = useApi<Incident[]>(dialog === 'incident' ? '/incidents' : null)
  const note = useAction()
  const act = useAction()
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    void note.run(async () => { await change('POST', `/investigations/${id}/notes`, Object.fromEntries(new FormData(form))); form.reset() })
  }
  const link = (incident: string) => act.run(async () => { await change('POST', `/investigations/${id}/incidents/${incident}`); toast('Incident linked') })
  return (
    <Loaded request={request} rows={6}>{(c) => {
      const open = c.status !== 'closed'
      const free = people?.filter((p) => !c.members.some((m) => m.id === p.id)) ?? []
      const others = incidents?.filter((i) => !c.incidents.some((l) => l.id === i.id)) ?? []
      return (
        <>
          <PageHeader title={c.title} crumbs={[['Forensic Investigation Room', '/app/investigations'], [c.reference]]} badges={<><StatusBadge value={c.status} /><OriginBadge value={c.origin} /></>} description={c.summary}
            actions={<><Button icon={Download} busy={act.busy} onClick={() => void act.run(async () => { await download(`/investigations/${id}/report.pdf`, `${c.reference}-report.pdf`, 'POST'); toast('The report was downloaded, and this was recorded') })}>Download report</Button>
              {c.can.manage && open && <><Button icon={Pencil} onClick={() => setDialog('edit')}>Edit</Button><Button variant="danger" onClick={() => setDialog('close')}>Close case</Button></>}{c.can.manage && !open && <Button onClick={() => void act.run(async () => { await change('PATCH', `/investigations/${id}`, { status: 'active' }); toast('The investigation was reopened') })}>Reopen</Button>}</>} />
          <ErrorNote error={act.error} className="mb-4" />
          {c.conclusion && <Note tone="signal" className="mb-5"><strong className="text-ink">Conclusion.</strong> <span className="whitespace-pre-line">{c.conclusion}</span></Note>}
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
            <Tabs tabs={[
              { key: 'timeline', label: 'Timeline', content: <Card>{c.can.note && <form onSubmit={send} className="mb-7 grid gap-3"><TextArea label="Add to the timeline" name="text" required minLength={3} rows={2} /><ErrorNote error={note.error} /><div className="flex items-end gap-3"><Select label={<span className="sr-only">Kind</span>} name="kind" options={{ note: 'Note', observation: 'Observation' }} className="w-40" /><Button type="submit" variant="primary" busy={note.busy} className="h-[38px]">Add</Button></div></form>}<Timeline items={[...c.timeline].reverse()} /></Card> },
              { key: 'evidence', label: 'Evidence', count: c.evidence.length, content: <div className="grid gap-4">{c.can.upload && <Button variant="primary" icon={Upload} className="justify-self-start" onClick={() => setDialog('upload')}>Add evidence</Button>}{c.evidence.length ? <div className="grid gap-4 md:grid-cols-2">{c.evidence.map((e) => <EvidenceCard key={e.id} item={e} />)}</div> : <div className="card"><Empty icon={FileLock2} title="No evidence yet">Files added here are hashed, encrypted and tracked.</Empty></div>}</div> },
              { key: 'incidents', label: 'Incidents', count: c.incidents.length, content: <div className="grid gap-4">{c.can.manage && open && <Button icon={Plus} className="justify-self-start" onClick={() => setDialog('incident')}>Link an incident</Button>}<Card bodyClass="p-2">{c.incidents.length ? c.incidents.map((i) => <IncidentRow key={i.id} incident={i} />) : <Empty title="No linked incidents" />}</Card>
                {c.suggested_incidents.length > 0 && <section><h2 className="mb-1 font-semibold">Possibly related</h2><p className="mb-3 text-[13px] text-muted">Found through shared indicators or wording. A connection does not prove the same attacker.</p><div className="grid gap-3">{c.suggested_incidents.map((s) => <RelatedIncident key={s.incident.id} {...s} action={c.can.manage && open && <Button size="sm" disabled={act.busy} onClick={() => void link(s.incident.id!)}>Link to this case</Button>} />)}</div></section>}</div> },
              { key: 'reports', label: 'Forensic reports', count: c.reports.length, content: <div className="grid gap-4">{c.can.report && <Button variant="primary" icon={FilePen} className="justify-self-start" onClick={() => setDialog('report')}>Write a report</Button>}{c.reports.length ? c.reports.map((r) => <Report key={r.id} report={r} />) : <div className="card"><Empty icon={FilePen} title="No reports yet">Forensic experts write and sign their findings here.</Empty></div>}</div> },
            ]} />
            <aside className="grid content-start gap-4">
              {c.can.manage && open && <Card title="Status"><Select label={<span className="sr-only">Status</span>} value={c.status} disabled={act.busy} options={NEXT} onChange={(e) => void act.run(async () => { await change('PATCH', `/investigations/${id}`, { status: e.target.value }); toast('Status saved') })} /></Card>}
              <Card title="Team" action={c.can.manage && open && free.length > 0 && <Button size="sm" icon={UserPlus} onClick={() => setDialog('member')}>Assign</Button>}><ul className="grid gap-3.5">{[...c.members].sort((a, b) => Number(b.id === c.lead.id) - Number(a.id === c.lead.id)).map((m) => <li key={m.id} className="flex items-start gap-2"><div className="min-w-0 flex-1 text-sm"><p className="font-medium">{m.name}{m.id === c.lead.id && <Badge className="ml-2 py-0">Lead</Badge>}{m.id === me.id && <span className="ml-1.5 text-[13px] text-faint">you</span>}</p><p className="text-[13px] text-muted">{m.role_label}</p></div>{c.can.manage && open && m.id !== c.lead.id && <button type="button" aria-label={`Remove ${m.name}`} disabled={act.busy} onClick={() => void act.run(async () => { await change('DELETE', `/investigations/${id}/members/${m.id}`); toast(`${m.name} was removed`) })} className="grid size-7 place-items-center rounded text-faint hover:text-critical"><Trash2 size={14} aria-hidden /></button>}</li>)}</ul></Card>
              <Note>Only the people listed here, and administrators, can see this case. Administrators cannot open evidence files.</Note>
            </aside>
          </div>
          {dialog === 'upload' && <UploadDialog investigation={c.id} onClose={() => setDialog(null)} />}
          <FormDialog open={dialog === 'edit'} onClose={() => setDialog(null)} title="Edit the investigation" submit="Save changes" onSubmit={async (data) => { await change('PATCH', `/investigations/${id}`, Object.fromEntries(data)); toast('Saved') }}><Input label="Title" name="title" required minLength={3} maxLength={200} defaultValue={c.title} /><TextArea label="Summary" name="summary" rows={5} defaultValue={c.summary} /></FormDialog>
          <FormDialog open={dialog === 'member'} onClose={() => setDialog(null)} title="Assign a person" submit="Assign" onSubmit={async (data) => { await change('POST', `/investigations/${id}/members/${String(data.get('user'))}`); toast('Assigned and notified') }}><Select label="Person" name="user" options={Object.fromEntries(free.map((p) => [p.id, `${p.name}, ${p.role_label}`]))} /></FormDialog>
          <FormDialog open={dialog === 'incident'} onClose={() => setDialog(null)} title="Link an incident" submit="Link" onSubmit={async (data) => { await change('POST', `/investigations/${id}/incidents/${String(data.get('incident'))}`); toast('Incident linked') }}><Select label="Incident" name="incident" options={Object.fromEntries(others.map((i) => [i.id!, `${i.reference}: ${i.title}`]))} /></FormDialog>
          <FormDialog open={dialog === 'close'} onClose={() => setDialog(null)} title="Close the investigation" submit="Close case" danger description="Evidence and notes become read-only. You can reopen the case later. Both steps are recorded." onSubmit={async (data) => { await change('PATCH', `/investigations/${id}`, { status: 'closed', conclusion: data.get('conclusion') }); toast('The investigation is closed') }}><TextArea label="Conclusion" name="conclusion" required minLength={3} rows={5} defaultValue={c.conclusion} /></FormDialog>
          <FormDialog open={dialog === 'report'} onClose={() => setDialog(null)} wide title="Write a forensic report" submit="Save draft" description="Only you see the draft. The team sees the report once you sign it." onSubmit={async (data) => { await change('POST', `/investigations/${id}/reports`, { ...Object.fromEntries(data), evidence_id: data.get('evidence_id') || null }); toast('Draft saved') }}>
            <Input label="Title" name="title" required minLength={3} maxLength={200} /><Select label="Examined evidence" name="evidence_id"><option value="">Not about one item</option>{c.evidence.map((e) => <option key={e.id} value={e.id}>{e.reference}: {e.filename}</option>)}</Select>
            <TextArea label="Method" name="methodology" required minLength={3} rows={3} hint="Tools, versions and steps, so another expert can repeat it" /><TextArea label="Findings" name="findings" required minLength={3} rows={4} /><TextArea label="Conclusion" name="conclusion" required minLength={3} rows={3} />
          </FormDialog>
        </>
      )
    }}</Loaded>
  )
}
