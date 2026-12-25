import { Copy, Download, FilePlus2, Fingerprint, FlaskConical, ShieldCheck } from 'lucide-react'
import { useState, type ChangeEvent } from 'react'
import { CopyText, HashStrip, LedgerBadge, useToast } from '../components/bits'
import { VerificationResult } from '../components/custody'
import { Badge, Button, buttonStyle, Card, cn, Empty, ErrorNote, Loaded, Note, PageHeader } from '../components/ui'
import { change, download, useAction, useApi } from '../lib/api'
import { useSite } from '../lib/site'
import { formatSize } from '../lib/format'
import type { Evidence, Verification } from '../lib/types'

interface LabCopy { id: string; modification: string; filename: string; size: number; sha256: string; created_at: string }
type LabFile = Evidence & { copies: LabCopy[] }
const CHANGES: [string, string, string][] = [['flip_byte', 'Change one byte', 'The smallest possible edit'], ['edit_text', 'Change a number', 'Like altering an amount'], ['append', 'Add a line', 'Extra text at the end'], ['none', 'Exact copy', 'Nothing changes']]

function Step({ number, title, done, children }: { number: number; title: string; done?: boolean; children: React.ReactNode }) {
  return <section className="card p-5 sm:p-6"><h2 className="flex items-center gap-3 text-[15px] font-semibold"><span className={cn('grid size-7 place-items-center rounded-lg font-mono text-[13px]', done ? 'bg-signal text-[#04150f]' : 'border border-line-strong text-muted')}>{number}</span>{title}</h2><div className="mt-5">{children}</div></section>
}

export function IntegrityLab() {
  const toast = useToast()
  const site = useSite()
  const request = useApi<LabFile[]>('/lab', 5_000)
  const [chosen, setChosen] = useState<string>()
  const [result, setResult] = useState<{ target: string; value: Verification }>()
  const { busy, error, run } = useAction()
  const add = (file?: File) => {
    const form = new FormData()
    if (file) form.set('file', file)
    void run(async () => { const item = await change<LabFile>('POST', '/lab', file ? form : undefined); setChosen(item.id); setResult(undefined); toast('The original was hashed, encrypted and registered') })
  }
  const pick = (event: ChangeEvent<HTMLInputElement>) => { const file = event.target.files?.[0]; event.target.value = ''; if (file) add(file) }
  const verify = (target: string, path: string) => void run(async () => setResult({ target, value: await change<Verification>('POST', path) }))
  return (
    <>
      <PageHeader title="Evidence Tamper Detection Lab" crumbs={[['Tamper Detection Lab']]} description="Register a file, change a copy, and see the check fail. The original is encrypted and never modified." help="These files are your own experiments. They are not part of any investigation, and only you can see them." />
      <Loaded request={request}>{(files) => {
        const file = files.find((f) => f.id === chosen) ?? files[0]
        return (
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="grid content-start gap-4">
              <Step number={1} title="Register an original" done={!!file}>
                <div className="flex flex-wrap gap-2">{site?.demo_mode && <Button variant={file ? 'secondary' : 'primary'} icon={FlaskConical} busy={busy} onClick={() => add()}>Use the sample file</Button>}<label className={cn(buttonStyle({ variant: file || site?.demo_mode ? 'secondary' : 'primary' }), 'cursor-pointer focus-within:outline-2 focus-within:outline-cyan', busy && 'pointer-events-none opacity-50')}><FilePlus2 size={16} aria-hidden />Upload a file<input type="file" className="sr-only" onChange={pick} /></label></div>
                {files.length > 1 && <select aria-label="Choose a registered file" className="field mt-3" value={file.id} onChange={(e) => { setChosen(e.target.value); setResult(undefined) }}>{files.map((f) => <option key={f.id} value={f.id}>{f.reference}: {f.filename}</option>)}</select>}
                {file && <div className="mt-5 rounded-lg border border-line bg-bg p-4"><div className="flex flex-wrap items-center justify-between gap-2"><p className="font-medium break-all">{file.filename} <span className="font-normal text-faint">{formatSize(file.size)}</span></p><LedgerBadge ledger={file.ledger} /></div><HashStrip hash={file.sha256} height={36} className="mt-4" /><CopyText value={file.sha256} label="SHA-256" className="mt-2 text-xs text-muted" />
                  <Button size="sm" className="mt-4" icon={ShieldCheck} disabled={busy} onClick={() => verify(file.id, `/evidence/${file.id}/verify`)}>Verify the original</Button></div>}
              </Step>
              <Step number={2} title="Make a changed copy" done={!!file?.copies.length}>
                {file ? <div className="grid gap-2 sm:grid-cols-2">{CHANGES.map(([how, label, text]) => <button key={how} type="button" disabled={busy} onClick={() => void run(async () => { const copy = await change<LabCopy>('POST', `/lab/${file.id}/copies?how=${how}`); setResult(undefined); toast(`Copy created: ${copy.modification.toLowerCase()}`) })} className="flex items-center gap-3 rounded-lg border border-line-strong px-4 py-3 text-left transition-colors hover:border-signal/60 hover:bg-signal/5 disabled:opacity-50"><Copy size={16} className="shrink-0 text-signal" aria-hidden /><span><span className="block text-sm font-medium">{label}</span><span className="block text-[13px] text-muted">{text}</span></span></button>)}</div> : <p className="text-sm text-muted">Register a file first.</p>}
              </Step>
            </div>
            <div className="grid content-start gap-4">
              <Step number={3} title="Check a copy against the record" done={!!result}>
                {file?.copies.length ? <ul className="grid gap-2">{[...file.copies].reverse().map((copy) => (
                  <li key={copy.id} className={cn('flex flex-wrap items-center gap-3 rounded-lg border border-line px-4 py-3', result?.target === copy.id && 'border-line-strong bg-raised')}><div className="min-w-0 flex-1 basis-48"><p className="truncate text-sm font-medium">{copy.modification}</p><p className="truncate font-mono text-xs text-faint">{copy.filename}</p></div>
                    <button type="button" aria-label={`Download ${copy.filename}`} disabled={busy} onClick={() => void run(async () => { await download(`/lab/${file.id}/copies/${copy.id}/download`, copy.filename, 'POST') })} className="grid size-8 place-items-center rounded-lg text-faint hover:text-ink"><Download size={16} aria-hidden /></button><Button size="sm" variant="primary" disabled={busy} onClick={() => verify(copy.id, `/lab/${file.id}/copies/${copy.id}/verify`)}>Verify</Button></li>))}</ul>
                  : <p className="text-sm text-muted">Your copies will be listed here.</p>}
              </Step>
              <ErrorNote error={error} />
              {result ? <VerificationResult key={result.value.id} result={result.value} /> : <div className="card"><Empty icon={Fingerprint} title="The result will appear here">Verify the original first, then a changed copy, and compare the two strips.</Empty></div>}
              {result?.value.result === 'fail' && <Card title="What just happened"><p className="text-sm leading-relaxed text-muted">The copy was hashed again from its bytes. SHA-256 gives a completely different value when even one bit changes, so the two strips do not line up. The stored original is untouched: you can verify it again.</p></Card>}
              <Note><Badge className="mr-2">Remember</Badge>A match shows the file equals the one that was recorded. It does not prove the file was genuine when it was first collected.</Note>
            </div>
          </div>
        )
      }}</Loaded>
    </>
  )
}
