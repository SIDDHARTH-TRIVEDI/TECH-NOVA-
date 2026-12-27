// The parts of a case that both the dataset page and Judge Mode show. All of them ask the server when they are used.
import { Bot, FlaskConical, Link2, ScanSearch } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { change, useAction, useApi } from '../lib/api'
import type { CustodyView, LabAnalysis, LabIndicator, Tamper } from '../lib/datalab'
import { CATEGORIES, count, defang, defangText, formatSize, INDICATORS, SEVERITY_COLOR, shortHash, words } from '../lib/format'
import { CopyText, EngineBadge, LedgerBadge, SeverityBadge } from './bits'
import { CustodyCheck, CustodyTimeline, VerificationResult } from './custody'
import { Badge, Button, cn, Empty, ErrorNote, Loaded, Meter, Note, Select } from './ui'

export function ModeBadge({ mode }: { mode: 'AI_MODEL' | 'RULE_BASED_DEMO' }) {
  return <Badge tone={mode === 'AI_MODEL' ? 'signal' : 'medium'} className="font-mono text-[10px] tracking-wide">{mode}</Badge>
}

export function AnalysisPanel({ datasetId, input }: { datasetId: string; input: [string, string] }) {
  const { busy, error, run } = useAction()
  const [result, setResult] = useState<LabAnalysis>()
  const r = result?.result
  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <div><p className="mb-2 text-[13px] text-muted">The text that is analysed. Links in it are never opened.</p><pre className="max-h-80 overflow-y-auto rounded-lg border border-line bg-bg p-4 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap text-muted">{defangText(input[1])}</pre>
        <Button className="mt-4" variant="primary" icon={ScanSearch} busy={busy} onClick={() => void run(async () => setResult(await change<LabAnalysis>('POST', `/data-lab/datasets/${datasetId}/analyze`)))}>{busy ? 'Analysing…' : result ? 'Analyse again' : 'Analyse now'}</Button><ErrorNote error={error} className="mt-3" /></div>
      {r && result ? (
        <div role="status"><div className="flex flex-wrap items-center gap-2"><ModeBadge mode={result.mode} /><EngineBadge label={result.engine} usesAi={result.uses_ai} /></div>
          <div className="mt-4 flex items-center gap-5"><p className="text-5xl font-semibold tabular-nums" style={{ color: SEVERITY_COLOR[r.risk_level] }}>{r.risk_score}</p><div className="flex flex-wrap gap-2"><Badge tone="cyan">{CATEGORIES[r.category] ?? words(r.category)}</Badge><SeverityBadge value={r.risk_level} /><Badge>{words(r.confidence)} confidence</Badge></div></div>
          <p className="mt-3 text-sm leading-relaxed">{r.summary}</p>{r.notice && <Note tone="medium" className="mt-3">{r.notice}</Note>}
          <h3 className="mt-5 text-sm font-semibold">What it noticed</h3><ul className="mt-2 grid gap-2.5">{r.findings.slice(0, 6).map((f) => <li key={f.rule + f.evidence} className="text-sm"><span className="font-medium">{f.label}</span><span className="block text-[13px] text-muted">{f.explanation}</span></li>)}</ul>
          <h3 className="mt-5 text-sm font-semibold">What to do</h3><ol className="mt-2 grid list-decimal gap-1.5 pl-5 text-sm text-muted">{r.actions.slice(0, 5).map((a) => <li key={a}>{a}</li>)}</ol></div>
      ) : <div className="rounded-lg border border-dashed border-line-strong"><Empty icon={Bot} title="No analysis yet">The result comes from the engine that is set up here, and says which one it was.</Empty></div>}
    </div>
  )
}

export function IndicatorTable({ items }: { items: LabIndicator[] }) {
  if (!items.length) return <Empty title="No indicators">No record of this dataset names one.</Empty>
  return (
    <div className="relative overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-[13px] text-faint">{['Indicator', 'Severity', 'Confidence', 'Named in', 'Why it is here'].map((h) => <th key={h} scope="col" className="py-2.5 pr-4 font-medium">{h}</th>)}</tr></thead>
      <tbody>{items.map((i) => (
        <tr key={i.id} className="border-b border-line align-top last:border-0"><td className="max-w-80 min-w-56 py-3 pr-4"><span className="text-[13px] text-faint">{INDICATORS[i.type] ?? words(i.type)}</span><CopyText value={defang(i.value)} label="indicator" className="flex">{i.type === 'hash' ? shortHash(i.value, 16) : defang(i.value)}</CopyText></td>
          <td className="py-3 pr-4"><SeverityBadge value={i.severity} /></td><td className="py-3 pr-4"><span className="font-mono text-[13px]">{i.confidence}%</span><Meter percent={i.confidence} label={`Confidence ${i.confidence}%`} className="mt-1 w-16" /></td>
          <td className="py-3 pr-4"><span className="flex max-w-44 flex-wrap gap-x-2 gap-y-1">{i.incidents.map((n) => <Link key={n.id} to={`/app/incidents/${n.id}`} className={cn('font-mono text-[13px] whitespace-nowrap hover:text-signal', i.incidents.length > 1 && 'text-cyan')}>{n.reference}</Link>)}</span></td><td className="min-w-56 py-3 text-[13px] leading-snug text-muted">{i.explanation}</td></tr>))}</tbody></table></div>
  )
}

/** Hashes, custody and ledger entries, checked at the moment the page asks. */
export function CustodyPanel({ datasetId }: { datasetId: string }) {
  const request = useApi<CustodyView>(`/data-lab/datasets/${datasetId}/custody`, 10_000)
  const [chosen, setChosen] = useState<string>()
  return (
    <Loaded request={request}>{({ evidence, ledger }) => {
      if (!evidence.length) return <Empty title="No evidence files">This dataset has none.</Empty>
      const item = evidence.find((e) => e.id === chosen) ?? evidence[0]
      const recorded = evidence.filter((e) => e.ledger.tx).length
      return (
        <div className="grid gap-5">
          {ledger.is_blockchain
            ? <Note tone={ledger.online ? 'signal' : 'medium'} icon={Link2}>{ledger.online ? `${ledger.label} is online at block ${ledger.height}. ${recorded} of ${evidence.length} file hashes are recorded in a transaction.` : 'The blockchain node cannot be reached. Evidence is safe, and its records stay pending until the node is back.'}</Note>
            : <Note tone="medium">This installation uses the signed development ledger. It is not a blockchain, so nothing here counts as a blockchain transaction.</Note>}
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <ul className="grid gap-2">{evidence.map((e) => (
              <li key={e.id}><button type="button" aria-pressed={e.id === item.id} onClick={() => setChosen(e.id)} className={cn('w-full rounded-lg border px-4 py-3 text-left', e.id === item.id ? 'border-signal/60 bg-signal/5' : 'border-line hover:border-line-strong')}>
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="text-sm font-medium break-all">{e.filename}</span><span className="text-[13px] text-faint">{formatSize(e.size)}</span></span><span className="mt-1 block font-mono text-xs break-all text-muted">{e.sha256}</span></button></li>))}</ul>
            <div><div className="mb-3 flex flex-wrap items-center gap-2"><Link to={`/app/evidence/${item.id}`} className="font-medium hover:text-signal">{item.reference}: {item.filename}</Link><LedgerBadge ledger={{ ...item.ledger, label: ledger.label, is_blockchain: item.ledger.mode === 'besu' }} /></div>
              {item.ledger.tx && <p className="mb-3 text-[13px] text-muted">{item.ledger.mode === 'besu' ? 'Transaction' : 'Ledger entry'} <CopyText value={item.ledger.tx} label="transaction" className="text-xs" /></p>}
              <CustodyCheck check={item.check} /><div className="mt-5"><CustodyTimeline events={item.events} /></div></div>
          </div>
        </div>
      )
    }}</Loaded>
  )
}

const CHANGES = { flip_byte: 'Change one byte', edit_text: 'Change a number', append: 'Add a line at the end' }

export function TamperPanel({ datasetId, files }: { datasetId: string; files: { id: string; reference: string; filename: string }[] }) {
  const { busy, error, run } = useAction()
  const [file, setFile] = useState(files[0]?.id)
  const [how, setHow] = useState('flip_byte')
  const [result, setResult] = useState<Tamper>()
  if (!files.length) return <Empty title="No evidence files">This dataset has none.</Empty>
  return (
    <div className="grid gap-5">
      <div className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_auto]"><Select label="Evidence" value={file} onChange={(e) => { setFile(e.target.value); setResult(undefined) }} options={Object.fromEntries(files.map((f) => [f.id, `${f.reference}: ${f.filename}`]))} /><Select label="Change to a copy" value={how} onChange={(e) => setHow(e.target.value)} options={CHANGES} />
        <Button variant="primary" icon={FlaskConical} busy={busy} onClick={() => void run(async () => setResult(await change<Tamper>('POST', `/data-lab/datasets/${datasetId}/tamper`, { evidence_id: file, how })))}>Change a copy and compare</Button></div>
      <ErrorNote error={error} />
      {result ? <>
        <p role="status" className="text-sm">{result.change} in a copy of {result.evidence.filename}. {count(result.changed_bytes, 'byte')} differ{result.changed_bytes === 1 ? 's' : ''}. <strong className={result.detected ? 'text-signal' : 'text-critical'}>{result.detected ? 'The change was detected.' : 'The change was not detected.'}</strong> <strong className={result.original_unchanged ? 'text-signal' : 'text-critical'}>{result.original_unchanged ? 'The stored original is unchanged.' : 'The stored original differs from its record.'}</strong></p>
        <div className="grid items-start gap-4 lg:grid-cols-2"><div><h3 className="mb-2 text-sm font-semibold">The original</h3><VerificationResult key={result.original.id} result={result.original} /></div><div><h3 className="mb-2 text-sm font-semibold">The changed copy</h3><VerificationResult key={result.copy.id} result={result.copy} /></div></div>
      </> : <Note>The original stays encrypted in the vault and is only read. The change is made to a copy in memory. Both checks are added to the chain of custody.</Note>}
    </div>
  )
}
