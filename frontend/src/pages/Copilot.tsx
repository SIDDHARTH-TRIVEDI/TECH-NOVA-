import { Bot, Download, FileText, Globe, Hash, Link2, Mail, MessageSquareText, Paperclip, Plus, ScanSearch, ShieldCheck, Siren, type LucideIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CopyText, EngineBadge, SeverityBadge, useToast, When } from '../components/bits'
import { IncidentForm } from '../components/incidents'
import { Badge, Button, Card, cn, Empty, ErrorNote, FormDialog, Help, Meter, Note, PageHeader, Select, TextArea } from '../components/ui'
import { change, download, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { CATEGORIES, INDICATORS, SEVERITY_COLOR, words } from '../lib/format'
import { useSite } from '../lib/site'
import type { Analysis, Engine, Incident, IncidentDetail } from '../lib/types'

const TYPES: Record<string, { label: string; icon: LucideIcon; hint: string; sample: string }> = {
  email: { label: 'Email', icon: Mail, hint: 'Paste the whole message, with the From and Subject lines if you have them.', sample: 'From: Bank Support <alert@secure-kyc-update.example>\nReply-To: collect@another-mailbox.example\nSubject: URGENT: your account will be blocked\n\nDear Customer,\nYour account will be suspended within 24 hours. Verify your KYC details and password now:\nhxxps://secure-kyc-update[.]example/login/verify\n\n(Fictional sample message)' },
  sms: { label: 'SMS', icon: MessageSquareText, hint: 'Paste an SMS or chat message. Leave out names and account numbers.', sample: 'Dear customer, your bank account will be blocked today. Update your KYC now: hxxp://bank-kyc-update[.]example/login or call 9876543210\n\n(Fictional sample message)' },
  url: { label: 'Link', icon: Link2, hint: 'The link is only read as text. It is never opened.', sample: 'hxxps://secure-kyc-update[.]example/login/verify' },
  ip: { label: 'IP address', icon: Globe, hint: 'The address is never contacted.', sample: '203.0.113.45' },
  hash: { label: 'File hash', icon: Hash, hint: 'MD5, SHA-1 or SHA-256', sample: '9f2c4a7e61d80b35fa4c1e9027bd6838e5517fc0a2d94be6733c08d1f6ab25e4' },
  incident: { label: 'Incident', icon: Siren, hint: 'Describe what happened in your own words.', sample: 'Staff at our clinic found encrypted files on two computers this morning. A note demands payment in cryptocurrency and threatens to publish patient records. Backups from last night look intact. (Fictional sample)' },
  report: { label: 'Threat report', icon: FileText, hint: 'Paste text from an advisory or report.', sample: 'Advisory (fictional): a campaign sends tender documents with macros to energy companies. The macro downloads a loader from paper-lantern-mail[.]example and contacts 203.0.113.45. Affected companies saw new scheduled tasks and unusual outbound traffic.' },
}

function Result({ analysis, onIncident }: { analysis: Analysis; onIncident: () => void }) {
  const me = useMe()
  const toast = useToast()
  const report = useAction()
  const [attaching, setAttaching] = useState(false)
  const { data: incidents } = useApi<Incident[]>(attaching ? '/incidents' : null)
  const r = analysis.result
  const color = SEVERITY_COLOR[r.risk_level]
  return (
    <div className="grid gap-4">
      <Card title="Threat report" action={<EngineBadge label={analysis.engine} usesAi={analysis.uses_ai} />}>
        <div className="grid items-center gap-6 sm:grid-cols-[auto_1fr]">
          <div className="text-center"><p className="text-5xl font-semibold tracking-tight tabular-nums" style={{ color }}>{r.risk_score}</p><p className="mt-1 text-[13px] text-faint">risk out of 100</p></div>
          <div><div className="flex flex-wrap items-center gap-2"><Badge tone="cyan">{CATEGORIES[r.category] ?? words(r.category)}</Badge><SeverityBadge value={r.risk_level} /><Badge>{words(r.confidence)} confidence</Badge><Help>{r.confidence_basis}</Help></div><p className="mt-3 leading-relaxed">{r.summary}</p></div>
        </div>
        {r.notice && <Note tone="medium" className="mt-4">{r.notice}</Note>}
        <div className="mt-5 flex flex-wrap gap-2 border-t border-line pt-4">
          {me.can('incident.create') && <Button size="sm" icon={Plus} onClick={onIncident}>Create an incident</Button>}
          {me.can('incident.manage') && r.indicators.length > 0 && <Button size="sm" icon={Paperclip} onClick={() => setAttaching(true)}>Add to an incident</Button>}
          <Button size="sm" icon={Download} busy={report.busy} onClick={() => void report.run(async () => { await download(`/copilot/analyses/${analysis.id}/report.pdf`, 'sentinel-threat-report.pdf'); toast('The report was downloaded') })}>Download PDF</Button>
        </div>
        <ErrorNote error={report.error} className="mt-3" />
      </Card>
      <Card title="Why this score" description="Every signal shows the text that caused it">
        {r.findings.length ? <ul className="grid gap-4">{r.findings.map((f) => (
          <li key={f.rule + f.evidence}><div className="flex items-center gap-3"><span className="flex-1 text-sm font-medium">{f.label}</span><Meter percent={Math.min(100, f.weight * (f.weight <= 1 ? 100 : 2))} label={`Weight of ${f.label}`} className="w-20" /></div>
            <p className="mt-1 rounded border-l-2 border-line-strong pl-3 font-mono text-[12.5px] break-all text-muted">{f.evidence}</p><p className="mt-1 text-[13px] leading-relaxed text-muted">{f.explanation}</p></li>))}</ul>
          : <Empty icon={ShieldCheck} title="The rules found no warning signs">This does not prove the text is safe. Check with the sender through a contact you already know.</Empty>}
      </Card>
      {r.ai_reasoning && r.ai_reasoning.length > 0 && <Card title="AI model's view" description="An opinion from the AI model. It cannot lower the score or add indicators, and it cannot raise it above medium when the rules find little support."><ul className="grid list-disc gap-1.5 pl-4 text-sm text-muted">{r.ai_reasoning.map((t) => <li key={t}>{t}</li>)}</ul></Card>}
      <Card title="Indicators">
        {r.indicators.length ? <ul className="grid gap-2.5">{r.indicators.map((i) => <li key={i.type + i.value} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm"><Badge className="w-28 justify-center">{INDICATORS[i.type] ?? words(i.type)}</Badge><CopyText value={i.defanged} label="indicator" className="flex-1" />{i.sightings ? <Badge tone="high">Seen in {i.sightings.incidents} incident{i.sightings.incidents === 1 ? '' : 's'}</Badge> : <span className="text-[13px] text-faint">Not seen before</span>}</li>)}</ul> : <p className="text-sm text-muted">No technical indicators in this text.</p>}
      </Card>
      <Card title="What to do now"><ol className="grid list-decimal gap-2 pl-5 text-sm leading-relaxed marker:font-mono marker:text-signal">{r.actions.map((a) => <li key={a} className="pl-1">{a}</li>)}</ol></Card>
      <FormDialog open={attaching} onClose={() => setAttaching(false)} title="Add to an incident" description="The indicators and summary are added, and related incidents are compared again." submit="Add" onSubmit={async (data) => {
        const result = await change<{ added: number; incident: Incident }>('POST', `/copilot/analyses/${analysis.id}/attach?incident_id=${String(data.get('incident'))}`)
        toast(`Added to ${result.incident.reference}: ${result.added} new indicator${result.added === 1 ? '' : 's'}`)
      }}><Select label="Incident" name="incident" options={Object.fromEntries((incidents ?? []).map((i) => [i.id!, `${i.reference}: ${i.title}`]))} /></FormDialog>
    </div>
  )
}

export function Copilot() {
  const site = useSite()
  const [params] = useSearchParams()
  const incidentId = params.get('incident')
  const { data: engine } = useApi<Engine>('/copilot/engine')
  const { data: history } = useApi<Analysis[]>('/copilot/analyses')
  const { data: incident } = useApi<IncidentDetail>(incidentId ? `/incidents/${incidentId}` : null)
  const [type, setType] = useState(incidentId ? 'incident' : 'email')
  const [typed, setText] = useState<string>()
  const [current, setCurrent] = useState<Analysis>()
  const [creating, setCreating] = useState(false)
  const { busy, error, run } = useAction()
  const text = typed ?? incident?.description ?? ''
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => setCurrent(await change<Analysis>('POST', '/copilot/analyses', { input_type: type, text, incident_id: incidentId })))
  }
  return (
    <>
      <PageHeader title="AI Threat Intelligence Copilot" crumbs={[['AI Intelligence Copilot']]} description="Paste something suspicious to get a risk score, the reasons behind it and the next steps." badges={engine && <EngineBadge label={engine.label} usesAi={engine.uses_ai} />} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className="grid content-start gap-4">
          <Card title={incident ? `Analyse ${incident.reference}` : 'What do you want to check?'}>
            <form onSubmit={submit} className="grid gap-4">
              <div role="radiogroup" aria-label="Type of input" className="grid grid-cols-2 gap-2 sm:grid-cols-4">{Object.entries(TYPES).map(([key, { label, icon: Icon }]) => (
                <button key={key} type="button" role="radio" aria-checked={type === key} onClick={() => setType(key)} className={cn('flex flex-col items-center gap-1.5 rounded-lg border px-2 py-3 text-[13px] transition-colors sm:flex-row sm:justify-center', type === key ? 'border-signal/60 bg-signal/10 text-ink' : 'border-line-strong text-muted hover:border-faint')}><Icon size={16} aria-hidden />{label}</button>))}</div>
              <TextArea label="Text to analyse" required minLength={3} maxLength={20000} rows={['url', 'ip', 'hash'].includes(type) ? 3 : 10} value={text} onChange={(e) => setText(e.target.value)} hint={TYPES[type].hint} inputClass="font-mono text-[13px]" spellCheck={false} />
              <ErrorNote error={error} />
              <div className="flex flex-wrap gap-2"><Button type="submit" variant="primary" icon={ScanSearch} busy={busy}>{busy ? 'Analysing' : 'Analyse'}</Button>{site?.demo_mode && <Button variant="ghost" onClick={() => setText(TYPES[type].sample)}>Use a sample</Button>}</div>
            </form>
            {engine && <Note className="mt-5" tone={engine.uses_ai ? 'signal' : 'cyan'}>{engine.notice}</Note>}
          </Card>
          <Card title="Your recent analyses">
            {history?.length ? <ul className="-mx-2">{history.slice(0, 8).map((a) => <li key={a.id}><button type="button" onClick={() => setCurrent(a)} aria-pressed={current?.id === a.id} className={cn('flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left hover:bg-raised', current?.id === a.id && 'bg-raised')}><span className="w-9 text-right font-mono text-sm" style={{ color: SEVERITY_COLOR[a.result.risk_level] }}>{a.result.risk_score}</span><span className="min-w-0 flex-1"><span className="block truncate text-sm">{a.input_text}</span><span className="text-[13px] text-faint">{CATEGORIES[a.result.category] ?? words(a.result.category)}</span></span><When at={a.created_at} className="text-[13px]" /></button></li>)}</ul> : <p className="text-sm text-muted">Only you can see your analyses. They are listed here after the first one.</p>}
          </Card>
        </div>
        <div aria-live="polite">{current ? <Result key={current.id} analysis={current} onIncident={() => setCreating(true)} /> : <div className="card grid min-h-96 place-items-center"><Empty icon={Bot} title="The report will appear here">Choose what you have, paste it and select Analyse.{site?.demo_mode && ' Try a sample if you want to see how it works.'}</Empty></div>}</div>
      </div>
      {current && creating && <IncidentForm open onClose={() => setCreating(false)} start={{ title: `Suspicious ${current.input_type === 'sms' ? 'SMS' : TYPES[current.input_type]?.label.toLowerCase() ?? 'text'}: ${CATEGORIES[current.result.category]?.toLowerCase() ?? 'unknown type'}`, category: current.result.category in CATEGORIES ? current.result.category : 'other', severity: current.result.risk_level, description: current.input_text }} />}
    </>
  )
}
