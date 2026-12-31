import { FileLock2, Search, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { HashStrip, IntegrityBadge, LedgerBadge, OriginBadge, useToast } from '../components/bits'
import { Button, Check, Empty, FormDialog, Input, Loaded, Note, PageHeader, Select, TextArea } from '../components/ui'
import { change, query, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { useWallet } from '../lib/wallet'
import { fileKind, formatSize, localInput, shortHash } from '../lib/format'
import type { Evidence as Item, Investigation, SystemInfo } from '../lib/types'

export function UploadDialog({ investigation, onClose }: { investigation?: string; onClose: () => void }) {
  const navigate = useNavigate()
  const toast = useToast()
  const { ready } = useWallet()
  const me = useMe()
  const { data: cases } = useApi<Investigation[]>('/investigations')
  const { data: system } = useApi<SystemInfo>('/settings')
  const open = cases?.filter((c) => c.status !== 'closed')
  if (!open || !system) return null
  if (!open.length) return <FormDialog open onClose={onClose} title="No open investigation" submit="Go to investigations" description="Evidence always belongs to an investigation. Open one first, or ask to be assigned." onSubmit={async () => { navigate('/app/investigations') }} />
  return (
    <FormDialog open onClose={onClose} title="Add evidence" submit="Encrypt and register" description="The file is hashed, encrypted and signed for by you. You become its first custodian."
      onSubmit={async (data) => {
        const register = !!data.get('register')
        data.delete('register')
        data.set('collected_at', new Date(String(data.get('collected_at'))).toISOString())
        const item = await change<Item>('POST', '/evidence', data)
        toast(`${item.reference} was registered`)
        navigate(`/app/evidence/${item.id}${ready && register ? '?register=1' : ''}`)
      }}>
      <Input label="File" name="file" type="file" required hint={`Up to ${system.general.max_upload_mb} MB. Documents, images, logs, email, archives, audio, video and disk or network captures.`} className="[&_input]:file:mr-3 [&_input]:file:rounded-md [&_input]:file:border-0 [&_input]:file:bg-raised [&_input]:file:px-3 [&_input]:file:py-1 [&_input]:file:text-ink" />
      <Select label="Investigation" name="investigation_id" defaultValue={investigation} options={Object.fromEntries(open.map((c) => [c.id, `${c.reference}: ${c.title}`]))} />
      <TextArea label="Description" name="description" rows={2} required placeholder="Mail server log for the night of the attack" />
      <div className="grid gap-4 sm:grid-cols-2"><Input label="Collected from" name="source" maxLength={200} placeholder="Mail gateway, server room 2" /><Input label="Collected at" name="collected_at" type="datetime-local" required defaultValue={localInput()} /></div>
      {me.can('chain.evidence') && <Check name="register" defaultChecked={ready} disabled={!ready} label="Also register it with my MetaMask wallet" hint={ready ? 'MetaMask opens after the upload. It costs nothing.' : 'First set up your wallet on the page Blockchain & Wallet. You can also register later.'} />}
      <Note tone="medium">A hash proves the file has not changed since this moment. It cannot prove that the file was genuine before.</Note>
    </FormDialog>
  )
}

export function EvidenceCard({ item }: { item: Item }) {
  return (
    <Link to={`/app/evidence/${item.id}`} className="card flex flex-col p-5 transition-colors hover:border-line-strong">
      <span className="flex items-center justify-between gap-2"><span className="font-mono text-[13px] text-faint">{item.reference}</span><IntegrityBadge value={item.status} /></span>
      <span className="mt-2.5 font-medium break-all">{item.filename}</span><span className="mt-0.5 text-[13px] text-muted">{fileKind(item.kind)}, {formatSize(item.size)}</span>
      <HashStrip hash={item.sha256} height={24} className="mt-4" /><span className="mt-1.5 font-mono text-[11px] text-faint">{shortHash(item.sha256, 16)}</span>
      <span className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3 text-[13px] text-muted">Held by {item.custodian.name}<span className="ml-auto flex gap-2"><OriginBadge value={item.origin} /><LedgerBadge ledger={item.ledger} /></span></span>
    </Link>
  )
}

const STATUS = { '': 'All', verified: 'Verified', unverified: 'Not verified yet', mismatch: 'Mismatch' }
export function Evidence() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState('')
  const [uploading, setUploading] = useState(false)
  const status = params.get('status') ?? ''
  const request = useApi<Item[]>(`/evidence${query({ status })}`, 30_000)
  const needle = text.trim().toLowerCase()
  return (
    <>
      <PageHeader title="Digital Evidence Vault" crumbs={[['Evidence Vault']]} description="Encrypted evidence from your investigations. Every upload, opening and handover is recorded."
        help="Each strip of bars is drawn from the file's SHA-256 hash. If a file changes by one bit, its strip looks completely different."
        actions={me.can('evidence.upload') && <Button variant="primary" icon={Upload} onClick={() => setUploading(true)}>Add evidence</Button>} />
      {!me.can('evidence.open') && <Note className="mb-4">Your role can see evidence records and check their integrity, but not open the files.</Note>}
      <div className="card mb-4 grid gap-3 p-4 sm:grid-cols-[2fr_1fr]"><Input label={<span className="flex items-center gap-1.5"><Search size={13} aria-hidden />Search</span>} type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="File name, reference or hash" /><Select label="Integrity" value={status} onChange={(e) => setParams(e.target.value ? { status: e.target.value } : {}, { replace: true })} options={STATUS} /></div>
      <Loaded request={request}>{(all) => {
        const items = all.filter((e) => !needle || [e.filename, e.reference, e.sha256, e.description].some((v) => v.toLowerCase().includes(needle)))
        return items.length ? <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">{items.map((item) => <EvidenceCard key={item.id} item={item} />)}</div>
          : <div className="card"><Empty icon={FileLock2} title={needle || status ? 'No evidence matches' : 'No evidence yet'}>{needle || status ? 'Try another search or status.' : 'You will see evidence from investigations you are assigned to.'}</Empty></div>
      }}</Loaded>
      {uploading && <UploadDialog onClose={() => setUploading(false)} />}
    </>
  )
}
