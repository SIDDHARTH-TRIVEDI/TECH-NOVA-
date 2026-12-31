import { ArrowRightLeft, Download, Eye, FileCheck2, ShieldCheck } from 'lucide-react'
import { useEffect, useState, type ChangeEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { CopyText, HashStrip, IntegrityBadge, LedgerBadge, OriginBadge, useToast, When } from '../components/bits'
import { CustodySigning, EvidenceRegistration, OutcomeBadge } from '../components/chain'
import { CustodyCheck, CustodyTimeline, VerificationResult } from '../components/custody'
import { Badge, Button, buttonStyle, Card, cn, Dialog, Empty, ErrorNote, Facts, FormDialog, Loaded, Note, PageHeader, Select, TextArea } from '../components/ui'
import { change, download, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { fileKind, formatSize, formatTime } from '../lib/format'
import type { ChainEvidence, EvidenceDetail, Verification } from '../lib/types'

const MEDIA: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp', pdf: 'application/pdf', mp4: 'video/mp4', webm: 'video/webm', mp3: 'audio/mpeg', wav: 'audio/wav' }
const TEXT = ['txt', 'log', 'csv', 'json', 'eml', 'xml', 'md', 'html', 'yml', 'yaml', 'ini', 'conf']

function Preview({ blob, name, onClose }: { blob: Blob; name: string; onClose: () => void }) {
  const extension = name.split('.').pop()?.toLowerCase() ?? ''
  const type = MEDIA[extension]
  const [shown, setShown] = useState<{ url?: string; text?: string }>({})
  useEffect(() => {
    let url = ''
    if (type) { url = URL.createObjectURL(new Blob([blob], { type })); queueMicrotask(() => setShown({ url })) }
    else if (TEXT.includes(extension)) void blob.slice(0, 200_000).text().then((text) => setShown({ text }))
    return () => URL.revokeObjectURL(url)
  }, [blob, type, extension])
  return (
    <Dialog open wide onClose={onClose} title={name} description="This preview was recorded in the chain of custody.">
      {shown.url && type?.startsWith('image') && <img src={shown.url} alt={`Preview of ${name}`} className="mx-auto max-h-[65vh] rounded-lg" />}
      {shown.url && type?.startsWith('video') && <video src={shown.url} controls className="max-h-[65vh] w-full rounded-lg" />}
      {shown.url && type?.startsWith('audio') && <audio src={shown.url} controls className="w-full" />}
      {shown.url && type === 'application/pdf' && <iframe src={shown.url} title={name} className="h-[65vh] w-full rounded-lg bg-white" />}
      {shown.text !== undefined && <pre className="max-h-[65vh] overflow-auto rounded-lg border border-line bg-bg p-4 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap">{shown.text}</pre>}
      {!type && !TEXT.includes(extension) && <Empty title="No preview for this file type">Download it and open it in an isolated environment.</Empty>}
    </Dialog>
  )
}

export function EvidencePage() {
  const { id } = useParams()
  const me = useMe()
  const toast = useToast()
  const request = useApi<EvidenceDetail>(`/evidence/${id}`, 5_000)
  const chain = useApi<ChainEvidence>(`/chain/evidence/${id}`, 10_000).data
  const [params, setParams] = useSearchParams()
  const [auto] = useState(params.get('register') === '1') // straight from the upload form
  useEffect(() => { if (params.has('register')) setParams({}, { replace: true }) }, [params, setParams]) // a reload does not ask again
  const verify = useAction()
  const file = useAction()
  const decision = useAction()
  const [result, setResult] = useState<Verification>()
  const [preview, setPreview] = useState<Blob>()
  const [moving, setMoving] = useState(false)
  const check = () => void verify.run(async () => setResult(await change<Verification>('POST', `/evidence/${id}/verify`)))
  const compare = (event: ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0]
    event.target.value = ''
    if (!chosen) return
    const form = new FormData()
    form.set('file', chosen)
    void verify.run(async () => setResult(await change<Verification>('POST', `/evidence/${id}/verify-file`, form)))
  }
  return (
    <Loaded request={request} rows={6}>{(e) => {
      const transfer = e.pending_transfer
      return (
        <>
          <PageHeader title={<span className="break-all">{e.filename}</span>} crumbs={[['Evidence Vault', '/app/evidence'], [e.reference]]} badges={<><IntegrityBadge value={e.status} /><LedgerBadge ledger={e.ledger} /><OriginBadge value={e.origin} /></>} description={e.description}
            actions={e.can.open && <><Button icon={Eye} busy={file.busy} onClick={() => void file.run(async () => setPreview(await download(`/evidence/${id}/open?purpose=preview`, '', 'POST')))}>Preview</Button><Button icon={Download} disabled={file.busy} onClick={() => void file.run(async () => { await download(`/evidence/${id}/open?purpose=download`, e.filename, 'POST'); toast('Downloaded. This was recorded in the custody history.') })}>Download</Button></>} />
          <ErrorNote error={file.error} className="mb-4" />
          {transfer && <Note tone="medium" icon={ArrowRightLeft} className="mb-4"><p><strong className="text-ink">{transfer.from.name}</strong> wants to transfer custody to <strong className="text-ink">{transfer.to.name}</strong>: {transfer.reason}</p>
            <div className="mt-3 flex gap-2">{transfer.to.id === me.id && <><Button size="sm" variant="primary" busy={decision.busy} onClick={() => void decision.run(async () => { await change('POST', `/custody/transfers/${transfer.id}?decision=accepted`); toast('You now hold this evidence') })}>Accept custody</Button><Button size="sm" disabled={decision.busy} onClick={() => void decision.run(() => change('POST', `/custody/transfers/${transfer.id}?decision=rejected`))}>Reject</Button></>}{transfer.from.id === me.id && <Button size="sm" busy={decision.busy} onClick={() => void decision.run(() => change('POST', `/custody/transfers/${transfer.id}?decision=cancelled`))}>Cancel the transfer</Button>}</div><ErrorNote error={decision.error} className="mt-2" /></Note>}
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="grid content-start gap-4">
              <Card title="Integrity" description="Compare the stored original, or a file you have, with the hash recorded at intake">
                <HashStrip hash={e.sha256} height={44} /><CopyText value={e.sha256} label="SHA-256" className="mt-2 text-xs text-muted" />
                <div className="mt-5 flex flex-wrap gap-2"><Button variant="primary" icon={ShieldCheck} busy={verify.busy} onClick={check}>Verify the original</Button>
                  <label className={cn(buttonStyle(), 'cursor-pointer focus-within:outline-2 focus-within:outline-cyan', verify.busy && 'pointer-events-none opacity-50')}><FileCheck2 size={16} aria-hidden />Check a file you have<input type="file" className="sr-only" onChange={compare} /></label></div>
                <p className="mt-2 text-[13px] text-faint">A file you check is only hashed. It is not stored.</p>
                <ErrorNote error={verify.error} className="mt-4" />{result && <div className="mt-5"><VerificationResult key={result.id} result={result} /></div>}
              </Card>
              <EvidenceRegistration id={id!} state={chain} auto={auto} />
              <Card title="Record"><Facts items={[['Reference', <span key="r" className="font-mono">{e.reference}</span>], ['Type', `${fileKind(e.kind)}, ${formatSize(e.size)}`], ['Current custodian', `${e.custodian.name}, ${e.custodian.org}`], ['Added by', `${e.uploader.name}, ${e.uploader.org}`], ['Collected from', e.source || 'Not recorded'], ['Collected at', formatTime(e.collected_at)], ['Registered', formatTime(e.created_at)], ['Last verified', e.last_verified_at ? formatTime(e.last_verified_at) : 'Never'], ['Investigation', e.investigation ? <Link key="i" to={`/app/investigations/${e.investigation.id}`} className="text-cyan hover:underline">{e.investigation.reference}: {e.investigation.title}</Link> : 'Integrity lab'], ['Encryption', 'AES-256-GCM']]} /></Card>
              <Card title="Past checks">{e.verifications.length ? <ul className="grid gap-3">{e.verifications.slice(0, 10).map((v) => <li key={v.id} className="flex items-start gap-3 text-sm"><Badge tone={v.result === 'pass' ? 'signal' : v.result === 'fail' ? 'critical' : 'medium'} className="w-24 justify-center">{v.result === 'pass' ? 'Passed' : v.result === 'fail' ? 'Mismatch' : 'Unconfirmed'}</Badge><span className="min-w-0 flex-1 text-muted"><span className="flex flex-wrap items-center gap-2">{v.submitted_name || 'Stored original'}{v.outcome && <OutcomeBadge value={v.outcome} />}</span><span className="block text-[13px] text-faint">{v.user.name}, <When at={v.created_at} /></span></span></li>)}</ul> : <p className="text-sm text-muted">Nobody has checked this item yet.</p>}</Card>
            </div>
            <Card title="Chain of custody" description="Select an event to see its hash and signature" action={e.can.transfer && <Button size="sm" icon={ArrowRightLeft} onClick={() => setMoving(true)}>Transfer</Button>} className="self-start">
              <div className="mb-6"><CustodyCheck check={e.custody_check} /></div><CustodySigning id={e.id} state={chain} /><CustodyTimeline events={e.custody} chain={chain} />
              <p className="border-t border-line pt-4 text-[13px] leading-relaxed text-faint">A ledger record supports a tamper-evident history. It does not guarantee that a court accepts the evidence, or that the original was true.</p>
            </Card>
          </div>
          {preview && <Preview blob={preview} name={e.filename} onClose={() => setPreview(undefined)} />}
          <FormDialog open={moving} onClose={() => setMoving(false)} title="Transfer custody" submit="Request transfer" description="You stay responsible until the other person accepts." onSubmit={async (data) => { await change('POST', `/evidence/${id}/transfer`, Object.fromEntries(data)); toast('The transfer was requested') }}>
            {e.transfer_recipients.length ? <Select label="New custodian" name="to_id" options={Object.fromEntries(e.transfer_recipients.map((p) => [p.id, `${p.name}, ${p.role_label}`]))} /> : <Note tone="medium">Nobody else in this investigation can hold evidence. Assign a forensic expert first.</Note>}
            <TextArea label="Reason" name="reason" required minLength={3} maxLength={500} rows={2} placeholder="Forensic examination of the mail headers" />
          </FormDialog>
        </>
      )
    }}</Loaded>
  )
}
