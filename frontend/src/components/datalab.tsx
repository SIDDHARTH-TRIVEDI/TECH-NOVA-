// Pieces that several Data Lab pages share.
import { CircleCheck, CircleDashed, CircleMinus, CircleX, Clock3, FileJson, FileSpreadsheet, ListChecks, LoaderCircle, RotateCcw, ShieldCheck, ShieldX } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { change, download, refresh, useAction } from '../lib/api'
import { LABELS, totalsText, type DataLabel, type Dataset, type LabIncident, type Quality, type Result, type TestRun } from '../lib/datalab'
import { count } from '../lib/format'
import { useToast } from './bits'
import { Badge, Button, Check, cn, Empty, FormDialog, Input, Meter, Note, Tip } from './ui'

export function DataLabelBadge({ value }: { value: DataLabel }) {
  const { text, tone, about } = LABELS[value]
  return <Tip text={about}><Badge tone={tone} tabIndex={0} className="font-mono text-[10px] tracking-wide">{text}</Badge></Tip>
}

const RESULTS: Record<Result, [typeof CircleCheck, string]> = { PASS: [CircleCheck, 'text-signal'], FAIL: [CircleX, 'text-critical'], SKIPPED: [CircleMinus, 'text-muted'], PENDING: [Clock3, 'text-medium'] }
export function ResultMark({ value, running }: { value?: Result; running?: boolean }) {
  const [Icon, color] = running ? [LoaderCircle, 'text-cyan'] : value ? RESULTS[value] : [CircleDashed, 'text-faint']
  return <span className={cn('inline-flex items-center gap-1.5 font-mono text-xs font-medium whitespace-nowrap', color)}><Icon size={15} aria-hidden className={cn(running && 'animate-spin')} />{running ? 'RUNNING' : (value ?? 'NOT RUN')}</span>
}

export function QualityBadge({ quality }: { quality: { passed: number; total: number } | null }) {
  if (!quality) return <Badge>Not checked</Badge>
  const good = quality.passed === quality.total
  const Icon = good ? ShieldCheck : ShieldX
  return <Badge tone={good ? 'signal' : 'critical'}><Icon size={12} aria-hidden />{quality.passed} of {quality.total} rules</Badge>
}

export function QualityRules({ quality }: { quality: Quality }) {
  return (
    <ul className="grid gap-x-8 sm:grid-cols-2">{quality.rules.map((rule) => (
      <li key={rule.key} className="flex items-start gap-3 border-b border-line py-3"><ResultMark value={rule.passed ? 'PASS' : 'FAIL'} /><span className="min-w-0 text-sm"><span className="block">{rule.name}</span><span className={cn('text-[13px]', rule.passed ? 'text-faint' : 'text-critical')}>{rule.detail}</span></span></li>))}
    </ul>
  )
}

/** The score with its calculation. It orders work, it is not a probability. */
export function Risk({ value }: { value: LabIncident['risk'] }) {
  return (
    <Tip text={<><span className="mb-1 block font-medium">How {value.score} is calculated</span>{value.parts.map((p) => <span key={p.label} className="flex justify-between gap-6"><span className="text-muted">{p.label}</span><span className="font-mono">{p.points > 0 ? '+' : ''}{p.points}</span></span>)}</>}>
      <button type="button" className="inline-flex items-center gap-2 font-mono text-sm" aria-label={`Risk ${value.score} of 100, show the calculation`}>{value.score}<Meter percent={value.score} label={`Risk ${value.score}`} className="w-12" /></button>
    </Tip>
  )
}

export function Tile({ label, value, to, color }: { label: string; value: number; to?: string; color?: string }) {
  const inner = <><span className={cn('block text-[28px] leading-none font-semibold tracking-tight tabular-nums', color)}>{value.toLocaleString('en-IN')}</span><span className="mt-2 block text-[13px] leading-tight text-muted">{label}</span></>
  const style = '-mb-px -ml-px block border-b border-l border-line px-5 py-4'
  return to ? <Link to={to} className={cn(style, 'transition-colors hover:bg-raised')}>{inner}</Link> : <div className={style}>{inner}</div>
}

/** Every test is a request of its own, so progress is real and a slow test does not block the others from showing. */
export function useTestRun(onChange?: (run: TestRun) => void) {
  const [run, setRun] = useState<TestRun>()
  const action = useAction()
  const start = useCallback((categories: string[]) => action.run(async () => {
    let current = await change<TestRun>('POST', '/data-lab/runs', { categories })
    setRun(current); onChange?.(current)
    while (current.next) {
      current = await change<TestRun>('POST', `/data-lab/runs/${current.id}/next`)
      setRun(current); onChange?.(current)
    }
    return current
  }), [action, onChange])
  return { run, start, busy: action.busy, error: action.error }
}

export function RunSummary({ run, busy }: { run: TestRun; busy?: boolean }) {
  const done = run.results.length
  return (
    <div role="status">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1"><p className={cn('text-xl font-semibold', run.totals.FAIL ? 'text-critical' : !busy && run.finished_at && 'text-signal')}>{totalsText(run.totals)}</p><p className="text-sm text-muted">{done} of {run.planned} tests{!busy && !run.finished_at && ', not finished'}</p></div>
      <Meter percent={Math.round((done / run.planned) * 100)} label="Progress of the test run" className="mt-3" />
    </div>
  )
}

export function RunDownloads({ run }: { run: TestRun }) {
  const { busy, run: act } = useAction()
  const save = (kind: 'pdf' | 'csv') => void act(() => download(`/data-lab/runs/${run.id}/report.${kind}`, `${run.reference}.${kind}`))
  return <><Button size="sm" icon={ListChecks} disabled={busy} onClick={() => save('pdf')}>Report as PDF</Button><Button size="sm" icon={FileSpreadsheet} disabled={busy} onClick={() => save('csv')}>Report as CSV</Button></>
}

export const saveDataset = (dataset: { id: string; reference: string }, form: 'json' | 'csv') =>
  download(`/data-lab/datasets/${dataset.id}/export?form=${form}`, form === 'json' ? `${dataset.reference}.json` : `${dataset.reference}-csv.zip`)

export function ExportDialog({ open, onClose, datasets }: { open: boolean; onClose: () => void; datasets: Dataset[] }) {
  const toast = useToast()
  const [form, setForm] = useState<'json' | 'csv'>('json')
  return (
    <FormDialog open={open} onClose={onClose} title="Export a dataset" submit="Download" description="Evidence files are listed with their hash. The files themselves are not included."
      onSubmit={async (data) => { const chosen = datasets.find((d) => d.id === data.get('dataset')); if (chosen) { await saveDataset(chosen, form); toast(`${chosen.reference} was downloaded`) } }}>
      {datasets.length ? <><label className="grid gap-1.5 text-[13px] font-medium">Dataset<select name="dataset" className="field h-[38px]">{datasets.map((d) => <option key={d.id} value={d.id}>{d.reference}: {d.name}</option>)}</select></label>
        <div className="grid gap-2 sm:grid-cols-2">{([['json', 'JSON', 'One file. The importer can read it again.', FileJson], ['csv', 'CSV', 'A zip with one table for each kind of record.', FileSpreadsheet]] as const).map(([key, label, hint, Icon]) => (
          <button key={key} type="button" aria-pressed={form === key} onClick={() => setForm(key)} className={cn('flex items-start gap-3 rounded-lg border px-4 py-3 text-left', form === key ? 'border-signal/60 bg-signal/5' : 'border-line hover:border-line-strong')}><Icon size={18} className="mt-0.5 shrink-0 text-signal" aria-hidden /><span><span className="block text-sm font-medium">{label}</span><span className="block text-[13px] text-muted">{hint}</span></span></button>))}</div></>
        : <Empty title="No dataset yet">Generate or import one first.</Empty>}
    </FormDialog>
  )
}

/** Deletes only what is ticked here. */
export function ResetDialog({ open, onClose, datasets, chosen: start = [], onDone }: { open: boolean; onClose: () => void; datasets: Pick<Dataset, 'id' | 'reference' | 'name' | 'counts'>[]; chosen?: string[]; onDone?: () => void }) {
  const toast = useToast()
  const [chosen, setChosen] = useState<string[]>(start)
  return (
    <FormDialog open={open} onClose={onClose} danger title="Reset the demo environment" submit={chosen.length ? `Delete ${count(chosen.length, 'dataset')}` : 'Delete'} description="Only the datasets you tick are deleted. Everything else, also your own incidents and evidence, stays."
      onSubmit={async (data) => {
        const { removed } = await change<{ removed: unknown[] }>('POST', '/data-lab/reset', { dataset_ids: chosen, confirm: data.get('confirm') }, true)
        setChosen([]); toast(`${count(removed.length, 'dataset')} deleted. All other records are unchanged`); onDone?.()
        setTimeout(refresh, 100) // the page of a deleted dataset is left first, so nobody asks for it again
      }}>
      {datasets.length ? <>
        <fieldset><legend className="mb-2 flex w-full items-center justify-between text-[13px] font-medium">Datasets to delete{datasets.length > 1 && <button type="button" className="text-cyan" onClick={() => setChosen(chosen.length === datasets.length ? [] : datasets.map((d) => d.id))}>{chosen.length === datasets.length ? 'Tick none' : 'Tick all'}</button>}</legend>
          <div className="grid max-h-64 gap-2 overflow-y-auto">{datasets.map((d) => <Check key={d.id} label={`${d.reference}: ${d.name}`} hint={`${count(d.counts.incidents, 'incident')}, ${count(d.counts.evidence, 'evidence file')}, ${count(d.counts.organizations, 'organization')}`} checked={chosen.includes(d.id)} onChange={(e) => setChosen(e.target.checked ? [...chosen, d.id] : chosen.filter((id) => id !== d.id))} />)}</div></fieldset>
        <Note tone="medium" icon={RotateCcw}>Hashes that were written to the blockchain stay there. They contain no readable data.</Note>
        <Input label="Type RESET to confirm" name="confirm" required pattern="RESET" autoComplete="off" />
      </> : <Empty title="There is nothing to delete">The Data Lab has no datasets.</Empty>}
    </FormDialog>
  )
}
