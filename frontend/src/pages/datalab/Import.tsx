import { CloudDownload, ExternalLink, FileInput, FileText, ListChecks, Upload } from 'lucide-react'
import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useToast } from '../../components/bits'
import { Table } from '../../components/charts'
import { DataLabelBadge } from '../../components/datalab'
import { ImportSummary } from '../../components/datalab-import'
import { Badge, Button, buttonStyle, Card, cn, ErrorNote, Input, Loaded, Note, PageHeader, Select, Tabs } from '../../components/ui'
import { change, download, useAction, useApi } from '../../lib/api'
import type { DataLabel, Dataset, ImportReport } from '../../lib/datalab'
import { count, formatTime } from '../../lib/format'

interface Adapter { key: string; name: string; about: string; result: string; source: { name?: string; url?: string; licence?: string }; captured: string; fields: { key: string; required: boolean; label: string }[] }
interface Options { adapters: Adapter[]; samples: { name: string; about: string }[]; limits: { megabytes: number; rows: number; stored_rows: number; incidents: number } }
interface Preview { name: string; columns: string[]; rows: number; notes: string[]; adapter: string; label: DataLabel; preview: Record<string, string>[]; phishing_value: string; suggestions: Record<string, Record<string, string>> }
interface Source { key: string; name: string; about: string; url: string; licence: string; key_name: string | null; configured: boolean; minutes: number; last_fetch: string | null; page?: string }

function Files({ options }: { options: Options }) {
  const navigate = useNavigate()
  const toast = useToast()
  const { busy, error, run, clear } = useAction()
  const [file, setFile] = useState<File>()
  const [seen, setSeen] = useState<Preview>()
  const [adapter, setAdapter] = useState<Adapter>()
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const [phishing, setPhishing] = useState('')
  const [report, setReport] = useState<ImportReport>()

  const form = (extra: Record<string, FormDataEntryValue> = {}) => {
    const data = new FormData()
    data.set('file', file!)
    for (const [key, value] of Object.entries({ adapter: adapter!.key, mapping: JSON.stringify(mapping), phishing_value: phishing, ...extra })) data.set(key, value)
    return data
  }
  const choose = (key: string, from: Preview) => { setAdapter(options.adapters.find((a) => a.key === key)); setMapping(from.suggestions[key]); setReport(undefined); clear() }
  const open = (next: File) => void run(async () => {
    const data = new FormData()
    data.set('file', next)
    setSeen(undefined); setReport(undefined)
    const found = await change<Preview>('POST', '/data-lab/imports/preview', data)
    setFile(next); setSeen(found); setPhishing(found.phishing_value); choose(found.adapter, found)
  })
  const pick = (event: ChangeEvent<HTMLInputElement>) => { const next = event.target.files?.[0]; event.target.value = ''; if (next) open(next) }
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const entries = Object.fromEntries([...new FormData(event.currentTarget)].filter(([, value]) => value !== ''))
    void run(async () => {
      const dataset = await change<Dataset>('POST', '/data-lab/imports', form(entries))
      toast(`${dataset.reference}: ${count(dataset.counts.records, 'row')} imported`)
      await navigate(`/app/data-lab/datasets/${dataset.id}`)
    })
  }
  return (
    <div className="grid gap-4">
      <Card title="1. Choose a file" description={`CSV or JSON, up to ${options.limits.megabytes} MB and ${options.limits.rows.toLocaleString('en-IN')} rows. It is only read as data.`}>
        <label className={cn(buttonStyle({ variant: seen ? 'secondary' : 'primary' }), 'cursor-pointer focus-within:outline-2 focus-within:outline-cyan', busy && 'pointer-events-none opacity-50')}><Upload size={16} aria-hidden />Choose a file<input type="file" accept=".csv,.json" className="sr-only" onChange={pick} /></label>
        <h3 className="mt-6 text-[13px] font-medium text-muted">Or try a synthetic sample</h3>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">{options.samples.map((s) => <button key={s.name} type="button" disabled={busy} onClick={() => void run(async () => new File([await download(`/data-lab/imports/samples/${s.name}`, '')], s.name)).then((f) => f && open(f))} className={cn('flex items-start gap-3 rounded-lg border px-4 py-3 text-left hover:border-line-strong disabled:opacity-50', file?.name === s.name && seen ? 'border-signal/60 bg-signal/5' : 'border-line')}><FileText size={17} className="mt-0.5 shrink-0 text-signal" aria-hidden /><span className="min-w-0"><span className="block font-mono text-[13px]">{s.name}</span><span className="block text-[13px] text-muted">{s.about}</span></span></button>)}</div>
        {!seen && <ErrorNote error={error} className="mt-4" />}
      </Card>
      {seen && adapter && <>
        <Card title="2. Preview" description={`${seen.name}: ${count(seen.rows, 'row')}, ${count(seen.columns.length, 'column')}. Nothing is stored yet.`} action={<DataLabelBadge value={seen.label} />}>
          <Table numeric={false} head={seen.columns.slice(0, 10)} rows={seen.preview.map((r) => seen.columns.slice(0, 10).map((c) => <span key={c} className="block max-w-56 truncate font-mono text-xs">{r[c]}</span>))} />{seen.columns.length > 10 && <p className="mt-3 text-[13px] text-faint">Ten of {seen.columns.length} columns are shown.</p>}{seen.notes.map((n) => <Note key={n} className="mt-3">{n}</Note>)}</Card>
        <Card title="3. Match the columns" description="Only the columns you choose here are used">
          <Select label="Kind of dataset" value={adapter.key} onChange={(e) => choose(e.target.value, seen)} options={Object.fromEntries(options.adapters.map((a) => [a.key, a.name]))} hint={`${adapter.about} ${adapter.result}`} />
          <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{adapter.fields.map((f) => <Select key={f.key} label={<>{f.label}{f.required && <span className="text-medium"> (needed)</span>}</>} value={mapping[f.key] ?? ''} onChange={(e) => { setMapping({ ...mapping, [f.key]: e.target.value }); setReport(undefined) }}><option value="">Not in this file</option>{seen.columns.map((c) => <option key={c}>{c}</option>)}</Select>)}
            {adapter.key === 'phishing-urls' && mapping.label && <Input label="Value that means phishing" value={phishing} maxLength={40} onChange={(e) => { setPhishing(e.target.value); setReport(undefined) }} hint="Empty: the usual words, such as phishing, yes or 1. In PhiUSIIL it is 0" />}</div>
          <Button className="mt-5" variant={report ? 'secondary' : 'primary'} icon={ListChecks} busy={busy} onClick={() => void run(async () => setReport(await change<ImportReport>('POST', '/data-lab/imports/check', form())))}>Check every row</Button>{!report && <ErrorNote error={error} className="mt-4" />}
        </Card>
      </>}
      {seen && adapter && report && <>
        <div><h2 className="mb-3 text-[15px] font-semibold">4. Result of the check</h2><ImportSummary report={report} /></div>
        <Card title="5. Say where it comes from, then import" description="The source stays with every record"><form key={adapter.key + seen.name} onSubmit={send} className="grid gap-4 sm:grid-cols-2">
          <Input label="Name of the dataset here" name="name" required minLength={3} maxLength={200} defaultValue={seen.name.replace(/\.(csv|json)$/i, '')} /><Input label="Source" name="source_name" required minLength={3} maxLength={200} defaultValue={seen.label === 'SYNTHETIC' ? 'SENTINEL DATA LAB' : adapter.source.name} placeholder="Publisher and title" />
          <Input label="Link to the source" name="source_url" type="url" pattern="https?://.+" maxLength={300} defaultValue={seen.label === 'SYNTHETIC' ? '' : adapter.source.url} /><Input label="Licence or terms" name="licence" required={seen.label !== 'SYNTHETIC'} maxLength={300} defaultValue={seen.label === 'SYNTHETIC' ? 'Made by the Data Lab' : adapter.source.licence} hint="Check it before you use the data. Write “unknown” if you do not know it" />
          <Input label="Date of the data" name="captured" type="date" max={new Date().toISOString().slice(0, 10)} defaultValue={adapter.captured} hint="Used for rows without a time of their own" />
          <div className="sm:col-span-2"><ErrorNote error={error} className="mb-3" />{!report.valid && <Note tone="medium" className="mb-3">There is no valid row, so there is nothing to import. Check the chosen columns.</Note>}<Button type="submit" variant="primary" icon={FileInput} busy={busy} disabled={!report.valid}>Import {count(report.valid, 'valid row')}</Button>
            <p className="mt-3 text-[13px] text-faint">Up to {options.limits.stored_rows.toLocaleString('en-IN')} rows are stored, and at most {options.limits.incidents} incidents are made from them.</p></div></form></Card>
      </>}
    </div>
  )
}

function Live() {
  const navigate = useNavigate()
  const toast = useToast()
  const request = useApi<Source[]>('/data-lab/connectors')
  const { busy, error, run } = useAction()
  const [asking, setAsking] = useState<string>()
  const fetch = (source: Source) => void run(async () => {
    setAsking(source.key)
    try {
      const dataset = await change<Dataset>('POST', `/data-lab/connectors/${source.key}/fetch`)
      toast(`${dataset.reference}: ${count(dataset.counts.records, 'link')} downloaded`)
      await navigate(`/app/data-lab/datasets/${dataset.id}`)
    } finally { setAsking(undefined) }
  })
  return (
    <div className="grid gap-4"><Note>These sources are optional. Everything else in the Data Lab works without internet. Links from a feed are stored as text and never opened, and only downloaded records get the label LIVE FEED.</Note><ErrorNote error={error} />
      <Loaded request={request}>{(sources) => <div className="grid gap-4 lg:grid-cols-3">{sources.map((s) => (
        <Card key={s.key}><div className="flex h-full flex-col"><div className="flex items-start justify-between gap-3"><h2 className="font-semibold">{s.name}</h2><Badge tone={s.configured ? 'signal' : 'neutral'}>{s.configured ? 'Ready' : s.key_name ? 'Needs a key' : 'Switched off'}</Badge></div>
          <p className="mt-2 text-sm leading-relaxed text-muted">{s.about}</p><p className="mt-3 text-[13px] text-faint">{s.licence}</p><p className="mt-1 text-[13px] text-faint">{s.last_fetch ? `Last download: ${formatTime(s.last_fetch)}` : 'Not downloaded yet'}</p>
          {!s.configured && s.key_name && <p className="mt-3 text-[13px] text-muted">Get a free key from the source, put it in the file .env as <code className="font-mono text-ink">{s.key_name}</code> and restart. It never reaches the browser.</p>}
          <div className="mt-auto flex flex-wrap gap-2 pt-5">{s.page ? <Link to={s.page} className={buttonStyle({ size: 'sm' })}>Open the list</Link> : <Button size="sm" icon={CloudDownload} busy={asking === s.key} disabled={!s.configured || busy} onClick={() => fetch(s)}>Download newest entries</Button>}<a href={s.url} target="_blank" rel="noreferrer" className={buttonStyle({ size: 'sm', variant: 'ghost' })}>Terms and source<ExternalLink size={13} aria-hidden /></a></div></div></Card>))}</div>}</Loaded></div>
  )
}

export function Import() {
  const [params, setParams] = useSearchParams()
  const request = useApi<Options>('/data-lab/imports')
  return (
    <>
      <PageHeader title="Dataset Importer" crumbs={[['Data Lab', '/app/data-lab'], ['Importer']]} description="Reads research datasets such as CIC-IDS2017, UNSW-NB15 and lists of phishing links. Download them from their publisher first: this platform does not include them." />
      <Tabs value={params.get('tab') ?? 'file'} onChange={(tab) => setParams({ tab }, { replace: true })} tabs={[{ key: 'file', label: 'From a file', content: <Loaded request={request}>{(options) => <Files options={options} />}</Loaded> }, { key: 'live', label: 'Live sources', content: <Live /> }]} />
    </>
  )
}
