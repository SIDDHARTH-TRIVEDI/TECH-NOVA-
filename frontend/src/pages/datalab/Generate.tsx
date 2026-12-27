import { Dices, FilePlus2, WandSparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { CATEGORY_ICONS, useToast } from '../../components/bits'
import { Button, Card, Check, cn, ErrorNote, Input, Loaded, Note, PageHeader, Tabs } from '../../components/ui'
import { change, useAction, useApi } from '../../lib/api'
import type { Dataset, LabOverview, Preset } from '../../lib/datalab'
import { CATEGORIES, count, SEVERITIES, SEVERITY_COLOR, words } from '../../lib/format'

const TYPES = ['phishing', 'ransomware', 'data_breach', 'suspicious_login', 'malware', 'unauthorized_access', 'account_compromise', 'ddos', 'insider_threat', 'suspicious_network']
const SIZES: Record<string, string> = { small: 'Small', medium: 'Medium', large: 'Large' }
const FIELDS: [keyof Preset, string, string][] = [['organizations', 'Organizations', 'Invented names, marked “Synthetic”'], ['incidents', 'Incidents', 'Reports by these organizations'], ['evidence_files', 'Evidence files', 'Encrypted, hashed and recorded'], ['days', 'Days', 'Length of the period']]

function useGenerate(path: string) {
  const navigate = useNavigate()
  const toast = useToast()
  const { busy, error, run } = useAction()
  return { busy, error, send: (body: unknown) => void run(async () => {
    const dataset = await change<Dataset>('POST', path, body)
    toast(`${dataset.reference}: ${count(dataset.counts.incidents, 'incident')} and ${count(dataset.counts.evidence, 'evidence file')} were created`)
    await navigate(`/app/data-lab/datasets/${dataset.id}`)
  }) }
}

function Seed({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  return (
    <div className="flex items-start gap-2"><Input label="Seed" type="number" required min={0} max={2_000_000_000} value={value} onChange={(e) => onChange(Number(e.target.value))} hint="The same seed and choices give the same data" className="flex-1" />
      <Button aria-label="Choose another seed" icon={Dices} className="mt-[26px] h-[38px] px-3" onClick={() => onChange(Math.floor(Math.random() * 1_000_000))} /></div>
  )
}

function Share({ label, value, total, onChange }: { label: React.ReactNode; value: number; total: number; onChange: (n: number) => void }) {
  return (
    <label className="grid grid-cols-[minmax(0,1fr)_minmax(80px,1fr)_44px] items-center gap-3 text-sm"><span className="flex items-center gap-2 truncate">{label}</span>
      <input type="range" min={0} max={10} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-signal" /><span className={cn('text-right font-mono text-[13px]', value ? 'text-ink' : 'text-faint')}>{total ? Math.round((value / total) * 100) : 0}%</span></label>
  )
}
const sum = (values: Record<string, number>) => Object.values(values).reduce((a, b) => a + b, 0)

function DatasetForm({ data }: { data: LabOverview }) {
  const { busy, error, send } = useGenerate('/data-lab/datasets')
  const [size, setSize] = useState<Preset>(data.presets.small)
  const [seed, setSeed] = useState(2027)
  const [types, setTypes] = useState<Record<string, number>>(Object.fromEntries(TYPES.map((t) => [t, 5])))
  const [own, setOwn] = useState(false)
  const [levels, setLevels] = useState<Record<string, number>>({ critical: 1, high: 3, medium: 4, low: 2 })
  const ready = sum(types) > 0 && (!own || sum(levels) > 0)
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    send({ name: form.get('name'), until: form.get('until') || null, seed, ...size, categories: types, severities: own ? levels : null })
  }
  return (
    <form onSubmit={submit} className="grid items-start gap-4 xl:grid-cols-2">
      <div className="grid gap-4">
        <Card title="Size" description="Start small. A large dataset takes a few seconds longer.">
          <div className="mb-5 grid grid-cols-3 gap-2">{Object.entries(data.presets).map(([key, preset]) => {
            const active = FIELDS.every(([f]) => size[f] === preset[f])
            return <button key={key} type="button" aria-pressed={active} onClick={() => setSize(preset)} className={cn('rounded-lg border px-3 py-2.5 text-left', active ? 'border-signal/60 bg-signal/5' : 'border-line hover:border-line-strong')}><span className="block text-sm font-medium">{SIZES[key] ?? words(key)}</span><span className="block text-[13px] text-muted">{preset.incidents} incidents</span></button>
          })}</div>
          <div className="grid gap-4 sm:grid-cols-2">{FIELDS.map(([key, label, hint]) => <Input key={key} label={label} type="number" required min={key === 'evidence_files' ? 0 : 1} max={data.limits[key]} value={size[key]} onChange={(e) => setSize({ ...size, [key]: Number(e.target.value) })} hint={`${hint}. At most ${data.limits[key]}`} />)}</div>
        </Card>
        <Card title="Name and repeatability"><div className="grid gap-4"><Input label="Name" name="name" required minLength={3} maxLength={200} defaultValue="Practice dataset" /><div className="grid gap-4 sm:grid-cols-2"><Seed value={seed} onChange={setSeed} /><Input label="Last day" name="until" type="date" max={new Date().toISOString().slice(0, 10)} hint="Empty means today" /></div></div></Card>
      </div>
      <div className="grid gap-4">
        <Card title="Types of incident" description="Move a slider to zero to leave a type out"><div className="grid gap-3.5">{TYPES.map((t) => { const Icon = CATEGORY_ICONS[t]; return <Share key={t} label={<><Icon size={15} className="shrink-0 text-faint" aria-hidden />{CATEGORIES[t]}</>} value={types[t]} total={sum(types)} onChange={(n) => setTypes({ ...types, [t]: n })} /> })}</div></Card>
        <Card title="Severity"><Check label="Choose the shares myself" hint="Otherwise each type gets the severities that are usual for it" checked={own} onChange={(e) => setOwn(e.target.checked)} />
          {own && <div className="mt-4 grid gap-3.5">{SEVERITIES.map((s) => <Share key={s} label={<><span className="size-2.5 rounded-sm" style={{ background: SEVERITY_COLOR[s] }} aria-hidden />{words(s)}</>} value={levels[s]} total={sum(levels)} onChange={(n) => setLevels({ ...levels, [s]: n })} />)}</div>}</Card>
        <Note>Addresses come from ranges that are reserved for documentation, and domains end in .example or .test. They lead nowhere.</Note>
        {!ready && <ErrorNote error="Give at least one type and one severity a share above zero." />}
        <ErrorNote error={error} />
        <Button type="submit" variant="primary" size="lg" icon={WandSparkles} busy={busy} disabled={!ready}>{busy ? 'Creating records…' : 'Generate dataset'}</Button>
      </div>
    </form>
  )
}

function EvidenceForm({ kinds }: { kinds: Record<string, string> }) {
  const { busy, error, send } = useGenerate('/data-lab/evidence-samples')
  const [chosen, setChosen] = useState(Object.keys(kinds))
  const [seed, setSeed] = useState(2027)
  return (
    <form className="grid max-w-3xl gap-4" onSubmit={(e) => { e.preventDefault(); send({ name: new FormData(e.currentTarget).get('name'), seed, kinds: chosen }) }}>
      <Card title="Files to create" description="One case with one incident is made to hold them"><div className="grid gap-2 sm:grid-cols-2">{Object.entries(kinds).map(([key, label]) => <Check key={key} label={label} checked={chosen.includes(key)} onChange={(e) => setChosen(e.target.checked ? [...chosen, key] : chosen.filter((k) => k !== key))} />)}</div>
        <div className="mt-5 grid gap-4 sm:grid-cols-2"><Input label="Name" name="name" required minLength={3} maxLength={200} defaultValue="Evidence samples" /><Seed value={seed} onChange={setSeed} /></div></Card>
      <Note>Every file says inside that it is synthetic. The server calculates its SHA-256 from the real bytes, encrypts it and starts its chain of custody.</Note>
      <ErrorNote error={error} /><Button type="submit" variant="primary" size="lg" icon={FilePlus2} busy={busy} disabled={!chosen.length} className="justify-self-start">Create {count(chosen.length, 'file')}</Button>
    </form>
  )
}

export function Generate() {
  const [params, setParams] = useSearchParams()
  const request = useApi<LabOverview>('/data-lab')
  return (
    <>
      <PageHeader title="Dataset Generator" crumbs={[['Data Lab', '/app/data-lab'], ['Generator']]} description="Creates synthetic organizations, incidents, indicators and evidence through the same services that people use." />
      <Loaded request={request}>{(data) => <Tabs value={params.get('tab') ?? 'dataset'} onChange={(tab) => setParams({ tab }, { replace: true })} tabs={[{ key: 'dataset', label: 'Dataset', content: <DatasetForm data={data} /> }, { key: 'evidence', label: 'Evidence samples', content: <EvidenceForm kinds={data.file_kinds} /> }]} />}</Loaded>
    </>
  )
}
