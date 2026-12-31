import { Ban, Eye, Plus, Share2 } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Category, CopyText, OriginBadge, SeverityBadge, TlpBadge, useToast, When } from '../components/bits'
import { IntelRegistration } from '../components/chain'
import { Badge, Button, Check, Dialog, Empty, ErrorNote, Facts, FormDialog, Input, Loaded, Note, PageHeader, Select, Tabs, TextArea } from '../components/ui'
import { ApiError, change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { CATEGORIES, defang, formatTime, INDICATORS, ORG_KINDS, SEVERITIES, words } from '../lib/format'
import type { IncidentDetail, Intel, Org } from '../lib/types'

const TLPS = { green: 'GREEN: the whole community', amber: 'AMBER: chosen organizations, need to know', red: 'RED: chosen organizations only, no passing on', clear: 'CLEAR: no limit' }
const lines = (value: unknown) => String(value ?? '').split(/[\n,]/).map((l) => l.trim()).filter(Boolean)

function ShareForm({ incident, onClose }: { incident?: IncidentDetail; onClose: () => void }) {
  const me = useMe()
  const toast = useToast()
  const { data: orgs } = useApi<Org[]>('/organizations')
  const preview = useAction()
  const [tlp, setTlp] = useState('amber')
  const [scope, setScope] = useState('selected')
  const [chosen, setChosen] = useState<string[]>([])
  const [text, setText] = useState(incident?.description ?? '')
  const [terms, setTerms] = useState('')
  const [shown, setShown] = useState<{ text: string; removed: number }>()
  const limited = tlp === 'amber' || tlp === 'red'
  return (
    <FormDialog open onClose={onClose} wide title="Share intelligence" submit="Share" description={incident ? `Based on ${incident.reference}. Recipients do not get access to the incident itself.` : 'Recipients see only what you enter here.'}
      onSubmit={async (data) => {
        const reach = limited ? 'selected' : scope
        if (reach === 'selected' && !chosen.length) throw new ApiError(422, 'Choose at least one organization')
        const sent = await change<Intel>('POST', '/intel', { title: data.get('title'), text, terms: lines(terms), category: data.get('category'), severity: data.get('severity'), tlp, scope: reach, org_ids: chosen, hide_source: data.get('hide_source') === 'on', indicators: lines(data.get('indicators')), incident_id: incident?.id })
        toast(`Shared. ${sent.redactions} sensitive detail${sent.redactions === 1 ? ' was' : 's were'} removed.`)
      }}>
      <Input label="Title" name="title" required minLength={3} maxLength={200} defaultValue={incident?.title} />
      <div className="grid gap-4 sm:grid-cols-2"><Select label="Attack type" name="category" options={CATEGORIES} defaultValue={incident?.category} /><Select label="Severity" name="severity" options={Object.fromEntries(SEVERITIES.map((s) => [s, words(s)]))} defaultValue={incident?.severity ?? 'medium'} /></div>
      <TextArea label="What should they know?" required minLength={3} rows={5} value={text} onChange={(e) => { setText(e.target.value); setShown(undefined) }} />
      <Input label="Also remove these words" value={terms} onChange={(e) => { setTerms(e.target.value); setShown(undefined) }} hint="Separate with commas. Email addresses, phone, account, PAN and ID numbers are removed automatically." />
      <div><Button size="sm" icon={Eye} busy={preview.busy} disabled={!text.trim()} onClick={() => void preview.run(async () => setShown(await change('POST', '/intel/redact', { text, terms: lines(terms) })))}>Preview what they will see</Button><ErrorNote error={preview.error} className="mt-2" />
        {shown && <div className="mt-3 rounded-lg border border-line bg-bg p-4"><p className="mb-2 text-[13px] text-faint">{shown.removed ? `${shown.removed} detail${shown.removed === 1 ? '' : 's'} removed` : 'Nothing had to be removed'}</p><p className="max-h-48 overflow-y-auto text-sm leading-relaxed whitespace-pre-line">{shown.text}</p></div>}</div>
      <TextArea label="Indicators to include" name="indicators" rows={3} defaultValue={incident?.indicators.map((i) => i.value).join('\n')} hint="One per line. These are shared exactly as written." inputClass="font-mono text-[13px]" />
      <Select label="How far may it travel? (Traffic Light Protocol)" value={tlp} onChange={(e) => setTlp(e.target.value)} options={TLPS} />
      {!limited && <Select label="Recipients" value={scope} onChange={(e) => setScope(e.target.value)} options={{ all: 'All member organizations', selected: 'Chosen organizations' }} />}
      {(limited || scope === 'selected') && <fieldset><legend className="mb-2 text-[13px] font-medium">Chosen organizations</legend><div className="grid gap-2 sm:grid-cols-2">{orgs?.filter((o) => o.id !== me.org_id && !o.generated).map((o) => <Check key={o.id} label={o.name} hint={ORG_KINDS[o.kind]} checked={chosen.includes(o.id)} onChange={(e) => setChosen(e.target.checked ? [...chosen, o.id] : chosen.filter((c) => c !== o.id))} />)}</div></fieldset>}
      <Check name="hide_source" label="Hide the name of my organization" hint="Recipients see “Source withheld”. The national administrator can still see it." />
    </FormDialog>
  )
}

function Item({ id, onClose }: { id: string; onClose: () => void }) {
  const me = useMe()
  const toast = useToast()
  const [item, setItem] = useState<Intel>()
  const { busy, error, run } = useAction()
  const [asked, setAsked] = useState(false)
  const load = () => void run(async () => setItem(await change<Intel>('POST', `/intel/${id}/open`)))
  const revoke = (org?: Org) => run(async () => { setItem(await change<Intel>('POST', `/intel/${id}/revoke${org ? `?org_id=${org.id}` : ''}`)); setAsked(false); toast(org ? `Access ended for ${org.name}` : 'Access ended for everyone') })
  const mine = item?.own && me.can('intel.share')
  return (
    <Dialog open onClose={onClose} wide title={item?.title ?? 'Shared intelligence'}>
      {!item ? <div className="grid gap-4"><Note>Opening this item is recorded, so the sender can see who read it.</Note><ErrorNote error={error} /><Button variant="primary" icon={Eye} busy={busy} onClick={load} className="justify-self-start">Open</Button></div> : (
        <div className="grid gap-5">
          <div className="flex flex-wrap gap-2"><TlpBadge value={item.tlp} /><SeverityBadge value={item.severity} /><Badge><Category value={item.category} /></Badge><OriginBadge value={item.origin} />{item.revoked_at && <Badge tone="critical">Access ended</Badge>}</div>
          <p className="text-sm leading-relaxed whitespace-pre-line">{item.summary}</p>
          {item.indicators.length > 0 && <div><h3 className="mb-2 text-[13px] font-medium">Indicators</h3><ul className="grid gap-2">{item.indicators.map((i) => <li key={i.value} className="flex items-start gap-3 text-sm"><Badge className="w-28 shrink-0 justify-center">{INDICATORS[i.type]}</Badge><CopyText value={i.value} label="indicator">{defang(i.value)}</CopyText></li>)}</ul></div>}
          <Facts items={[['From', item.org.name], ['Shared', formatTime(item.created_at)], ['Recipients', item.scope === 'all' ? 'All member organizations' : 'Chosen organizations'], ['Details removed before sharing', item.redactions]]} />
          <IntelRegistration id={item.id} hidden={!!item.hide_source} />
          {item.recipients && item.recipients.length > 0 && <div><h3 className="mb-2 text-[13px] font-medium">Recipients</h3><ul className="grid gap-2">{item.recipients.map((r) => <li key={r.org.id} className="flex items-center justify-between gap-3 text-sm"><span>{r.org.name}</span>{r.revoked_at ? <Badge>Ended <When at={r.revoked_at} /></Badge> : mine && !item.revoked_at && <Button size="sm" variant="ghost" disabled={busy} onClick={() => void revoke(r.org)}>End access</Button>}</li>)}</ul></div>}
          {item.accesses && <div><h3 className="mb-2 text-[13px] font-medium">Who opened it</h3>{item.accesses.length ? <ul className="grid gap-1.5 text-sm text-muted">{item.accesses.map((a, i) => <li key={i} className="flex justify-between gap-3"><span>{a.user.name}, {a.user.org}</span><When at={a.created_at} /></li>)}</ul> : <p className="text-sm text-muted">Nobody outside your organization has opened it yet.</p>}</div>}
          <ErrorNote error={error} />
          {mine && !item.revoked_at && (asked ? <Note tone="critical" icon={Ban}>Recipients can no longer open the item. Copies they already made cannot be recalled.<div className="mt-3 flex gap-2"><Button size="sm" variant="danger" busy={busy} onClick={() => void revoke()}>End access for everyone</Button><Button size="sm" variant="ghost" onClick={() => setAsked(false)}>Keep sharing</Button></div></Note>
            : <Button variant="danger" size="sm" icon={Ban} className="justify-self-start" onClick={() => setAsked(true)}>End access for everyone</Button>)}
        </div>
      )}
    </Dialog>
  )
}

export function Sharing() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const incidentId = params.get('incident')
  const { data: incident } = useApi<IncidentDetail>(incidentId ? `/incidents/${incidentId}` : null)
  const request = useApi<Intel[]>('/intel', 60_000)
  const opened = params.get('open')
  const creating = params.get('new') === '1' || (incidentId && incident)
  const list = (items: Intel[], empty: string) => items.length ? (
    <ul className="grid gap-3 lg:grid-cols-2">{items.map((s) => (
      <li key={s.id}><button type="button" onClick={() => setParams({ open: s.id })} className="card flex h-full w-full flex-col p-5 text-left transition-colors hover:border-line-strong">
        <span className="flex flex-wrap gap-2"><TlpBadge value={s.tlp} /><SeverityBadge value={s.severity} /><OriginBadge value={s.origin} />{s.revoked_at && <Badge tone="critical">Access ended</Badge>}</span><span className="mt-3 flex-1 font-medium">{s.title}</span>
        <span className="mt-2 text-[13px] text-faint">{s.own ? `${s.scope === 'all' ? 'All organizations' : `${s.recipients?.length ?? 0} organization${s.recipients?.length === 1 ? '' : 's'}`}, opened ${s.accesses?.length ?? 0} time${s.accesses?.length === 1 ? '' : 's'}` : s.org.name} <When at={s.created_at} className="ml-1" /></span></button></li>))}</ul>
  ) : <div className="card"><Empty icon={Share2} title="Nothing here yet">{empty}</Empty></div>
  return (
    <>
      <PageHeader title="Secure Intelligence Sharing" crumbs={[['Intelligence Sharing']]} description="Share what others need to protect themselves. Choose who gets it, remove sensitive details and see who opened it." actions={me.can('intel.share') && <Button variant="primary" icon={Plus} onClick={() => setParams({ new: '1' })}>Share intelligence</Button>} />
      <Loaded request={request}>{(items) => {
        const received = items.filter((i) => !i.own)
        const sent = items.filter((i) => i.own)
        return <Tabs tabs={[{ key: 'received', label: 'From others', count: received.length, content: list(received, 'Intelligence shared with your organization appears here.') }, { key: 'sent', label: 'From your organization', count: sent.length, content: list(sent, 'Share an indicator to help others block it.') }]} />
      }}</Loaded>
      {opened && <Item key={opened} id={opened} onClose={() => setParams({}, { replace: true })} />}
      {creating && me.can('intel.share') && <ShareForm incident={incidentId ? incident : undefined} onClose={() => setParams({}, { replace: true })} />}
    </>
  )
}
