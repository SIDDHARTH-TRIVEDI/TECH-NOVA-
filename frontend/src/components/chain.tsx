// Records signed in MetaMask. Every status shown here comes from the server, which reads it from the blockchain.
import { motion } from 'framer-motion'
import { Blocks, Check, CircleX, ExternalLink, FileSignature, LoaderCircle, RefreshCw, ShieldAlert, ShieldCheck, ShieldQuestion, Unplug, Wallet as WalletIcon } from 'lucide-react'
import { Popover } from 'radix-ui'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useAction, useApi } from '../lib/api'
import { count, formatTime, shortHash } from '../lib/format'
import type { ChainEvidence, ChainIncident, ChainIntel, ChainLookup, TxBrief, TxStatus, Verification } from '../lib/types'
import { formatEther, shortAddress, useSigning, useWallet, type Signing, type Stage } from '../lib/wallet'
import { CopyText, useToast } from './bits'
import { Badge, Button, buttonStyle, Card, cn, Dialog, ErrorNote, Facts, Loaded, Note, Tip, type Tone } from './ui'

export const seconds = (value: number) => new Date(value * 1000).toISOString()

export function Fox({ size = 18, className }: { size?: number; className?: string }) {
  const { icon } = useWallet()
  return <img src={icon} width={size} height={size} alt="" aria-hidden className={cn('shrink-0', className)} />
}

const STATUS: Record<TxStatus, [Tone, string, string]> = {
  prepared: ['medium', 'Waiting for signature', 'MetaMask was asked, but nothing was sent yet.'], submitted: ['cyan', 'Pending', 'Sent. The server waits for the block and then checks the result.'],
  confirmed: ['signal', 'Confirmed', 'The server read the receipt, the event and the contract, and everything fits.'],
  rejected: ['neutral', 'Not sent', 'Declined in the wallet, or not signed in time. Nothing is on the blockchain.'], failed: ['critical', 'Failed', 'Nothing was recorded.'],
}
export function TxBadge({ status }: { status: TxStatus }) {
  const [tone, label, tip] = STATUS[status]
  return <Tip text={tip}><Badge tone={tone} tabIndex={0}>{status === 'submitted' && <LoaderCircle size={12} className="animate-spin" aria-hidden />}{status === 'confirmed' && <Check size={12} aria-hidden />}{label}</Badge></Tip>
}

export type Outcome = NonNullable<Verification['outcome']>
const OUTCOMES: Record<Outcome, [Tone, typeof ShieldCheck, string, string]> = {
  verified: ['signal', ShieldCheck, 'VERIFIED', 'The file was hashed again and equals the hash on the blockchain.'], tampered: ['critical', ShieldAlert, 'TAMPERED', 'The hashes differ.'],
  not_registered: ['medium', ShieldQuestion, 'NOT REGISTERED', 'The blockchain has no record of this item yet.'], error: ['medium', ShieldQuestion, 'VERIFICATION ERROR', 'The blockchain could not be asked, so there is no result.'],
}
export function OutcomeBadge({ value, className }: { value: Outcome; className?: string }) {
  const [tone, Icon, label, tip] = OUTCOMES[value]
  return <Tip text={tip}><Badge tone={tone} tabIndex={0} className={cn('font-mono tracking-wide', className)}><Icon size={13} aria-hidden />{label}</Badge></Tip>
}

export function Address({ value, name }: { value: string; name?: string | null }) {
  return <span className="inline-flex max-w-full flex-wrap items-center gap-x-2">{name && <span>{name}</span>}<CopyText value={value} label="address" className="text-[13px]">{shortAddress(value)}</CopyText></span>
}

/** Everything the blockchain says about one transaction, read at this moment. */
export function TxDialog({ hash, onClose }: { hash: string; onClose: () => void }) {
  const request = useApi<ChainLookup>(`/chain/lookup/${hash}`)
  return (
    <Dialog open wide onClose={onClose} title="Blockchain transaction" description="Read from the Besu node just now, not from the database.">
      <Loaded request={request} rows={5}>{(t) => (
        <div className="grid gap-5">
          <div className="flex flex-wrap items-center gap-2"><Badge tone={t.status === 'success' ? 'signal' : t.status === 'failed' ? 'critical' : 'cyan'}>{t.status === 'success' ? 'Success' : t.status === 'failed' ? 'Failed' : 'Pending'}</Badge>{t.contract_name && <Badge>{t.contract_name}</Badge>}{t.method && <Badge tone="cyan" className="font-mono">{t.method}</Badge>}{t.confirmations > 0 && <Badge>{count(t.confirmations, 'confirmation')}</Badge>}</div>
          <Facts items={[
            ['Transaction hash', <CopyText key="h" value={t.tx_hash} label="transaction hash" className="text-xs" />], ['Block', t.block === null ? 'Not in a block yet' : t.block.toLocaleString('en-IN')],
            ['From', <span key="f"><CopyText value={t.from} label="sender" className="text-xs" />{t.from_platform && <span className="block text-[13px] text-faint">The platform's own account</span>}</span>], ['To', t.to ? <CopyText key="t" value={t.to} label="receiver" className="text-xs" /> : '—'],
            ['Time of the block', t.time ? formatTime(t.time) : '—'], ['Gas used', t.gas_used?.toLocaleString('en-IN') ?? '—'], ['Value', `${formatEther(BigInt(t.value_wei), 6)} ETH`], ['Events', t.logs],
            ['Block hash', t.block_hash ? <CopyText key="b" value={t.block_hash} label="block hash" className="text-xs" /> : '—'], ['Chain ID', t.chain_id],
          ]} />
          <div><h3 className="mb-1.5 text-[13px] text-faint">Input data. Only identifiers and hashes, nothing readable about a case</h3><p className="max-h-28 overflow-y-auto rounded-lg border border-line bg-bg p-3 font-mono text-[11.5px] leading-relaxed break-all text-muted">{t.input}</p></div>
          {t.explorer_url && <a href={`${t.explorer_url}/tx/${t.tx_hash}`} target="_blank" rel="noreferrer" className={cn(buttonStyle(), 'justify-self-start')}><ExternalLink size={16} aria-hidden />Open in the block explorer</a>}
        </div>
      )}</Loaded>
    </Dialog>
  )
}
export function TxLink({ hash, children, className }: { hash: string; children?: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false)
  return <><button type="button" onClick={() => setOpen(true)} className={cn('font-mono text-[13px] text-cyan hover:underline', className)}>{children ?? shortHash(hash)}</button>{open && <TxDialog hash={hash} onClose={() => setOpen(false)} />}</>
}

const STEPS: [Stage, string][] = [['preparing', 'Checked by the server'], ['wallet', 'Approve in MetaMask'], ['waiting', 'Waiting for the block'], ['confirmed', 'Confirmed by the server']]
export function SigningSteps({ signing, onClose }: { signing: Signing; onClose?: () => void }) {
  const failed = signing.stage === 'failed'
  // A failed request stopped at the last step it reached.
  const at = failed ? (signing.tx?.tx_hash ? 2 : signing.tx ? 1 : 0) : STEPS.findIndex(([key]) => key === signing.stage)
  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} role="status" data-stage={signing.stage} className={cn('rounded-xl border p-4', failed ? 'border-critical/50 bg-critical/5' : signing.stage === 'confirmed' ? 'border-signal/50 bg-signal/5' : 'border-cyan/30 bg-cyan/5')}>
      <ol className="grid gap-2.5">{STEPS.map(([key, label], index) => {
        const done = index < at || signing.stage === 'confirmed'
        const current = index === at && !done
        return <li key={key} className={cn('flex items-center gap-3 text-sm', done ? 'text-ink' : current ? 'font-medium text-ink' : 'text-faint')}><span className={cn('grid size-6 shrink-0 place-items-center rounded-full border', done ? 'border-signal/50 text-signal' : current && failed ? 'border-critical/60 text-critical' : current ? 'border-cyan/60 text-cyan' : 'border-line-strong')}>{done ? <Check size={13} aria-hidden /> : current && failed ? <CircleX size={14} aria-hidden /> : current ? <LoaderCircle size={13} className="animate-spin" aria-hidden /> : <span className="font-mono text-[11px]">{index + 1}</span>}</span>{label}</li>
      })}</ol>
      {signing.error && <p className={cn('mt-3 text-sm leading-relaxed', failed ? 'text-[#ffc2c8]' : 'text-muted')}>{signing.error}</p>}
      {signing.tx?.tx_hash && <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-3 text-[13px] text-muted">Transaction <TxLink hash={signing.tx.tx_hash} />{signing.tx.block !== null && <>in block {signing.tx.block.toLocaleString('en-IN')}</>}</p>}
      {onClose && (failed || signing.stage === 'confirmed') && <Button size="sm" variant="ghost" className="mt-2 -ml-2" onClick={onClose}>Close</Button>}
    </motion.div>
  )
}

/** The one thing that is still missing before somebody can sign, with the button that fixes it. */
export function WalletHelp({ className }: { className?: string }) {
  const wallet = useWallet()
  const { busy, error, run } = useAction()
  const { overview, linked, installed, address, network, problem } = wallet
  if (!overview || !problem) return null
  const action = !overview.available ? null
    : !linked || linked.status === 'pending' || !linked.ready ? <Link to="/app/blockchain" className={buttonStyle({ size: 'sm' })}>Open Blockchain &amp; Wallet</Link>
      : !installed ? <InstallLink /> : !address ? <ConnectButton size="sm" />
        : network === 'wrong' || network === 'other' || network === 'down' ? <Button size="sm" busy={busy} icon={RefreshCw} onClick={() => void run(wallet.switchNetwork)}>Switch to {overview.network?.name}</Button> : null
  return <Note tone="medium" icon={WalletIcon} className={className}><p>{problem}.</p>{action && <div className="mt-2.5">{action}</div>}<ErrorNote error={error} className="mt-2.5" /></Note>
}
export function InstallLink() {
  return <a href="https://metamask.io/download" target="_blank" rel="noreferrer" className={buttonStyle({ size: 'sm' })}><Fox />Install MetaMask</a>
}
export function ConnectButton({ size = 'md', variant = 'secondary' }: { size?: 'sm' | 'md'; variant?: 'primary' | 'secondary' }) {
  const wallet = useWallet()
  const { busy, error, run } = useAction()
  if (!wallet.installed) return <InstallLink />
  return <span className="inline-grid gap-2"><Button size={size} variant={variant} busy={busy} onClick={() => void run(wallet.connect)} className="justify-self-start">{!busy && <Fox />}Connect MetaMask</Button><ErrorNote error={error} /></span>
}

function SignButton({ path, body, children, variant = 'primary', auto }: { path: string; body?: object; children: ReactNode; variant?: 'primary' | 'secondary'; auto?: boolean }) {
  const { ready, problem, overview } = useWallet()
  const { signing, sign, busy, clear } = useSigning()
  const started = useRef(false)
  const toast = useToast()
  // The result also appears as a message, because this part of the page may be replaced by the finished record.
  const start = () => void sign(path, body).then((tx) => { if (tx?.status === 'confirmed') toast(`Confirmed in block ${tx.block?.toLocaleString('en-IN')}`); else if (tx?.status === 'failed') toast(tx.error ?? 'The transaction failed', 'critical') })
  // After an upload the person already asked for the registration, so it continues by itself, once.
  useEffect(() => { if (auto && ready && !started.current) { started.current = true; queueMicrotask(start) } })
  return (
    <div className="grid gap-3">
      {!busy && signing?.stage !== 'confirmed' && <Button variant={variant} disabled={!ready} onClick={start} className="justify-self-start"><Fox />{children}</Button>}
      {signing ? <SigningSteps signing={signing} onClose={clear} /> : problem && overview && <WalletHelp />}
    </div>
  )
}

const REGISTERED: Record<ChainEvidence['status'], [Tone, string]> = {
  registered: ['signal', 'Registered'], pending: ['cyan', 'Pending'], not_registered: ['neutral', 'Not registered'], mismatch: ['critical', 'Hash differs'], error: ['medium', 'Not available'],
}
export function RegistrationBadge({ value }: { value: ChainEvidence['status'] }) { return <Badge tone={REGISTERED[value][0]}>{REGISTERED[value][1]}</Badge> }

/** The registration of an evidence hash with an investigator's own wallet. */
export function EvidenceRegistration({ id, state, auto }: { id: string; state?: ChainEvidence; auto?: boolean }) {
  const { signs } = useWallet().overview ?? {}
  if (!state) return null
  const { registration: r, transaction: t } = state
  return (
    <Card title={<span className="flex items-center gap-2"><Fox size={20} />Wallet registration</span>} description="The hash, signed by an investigator and stored in a smart contract" action={<RegistrationBadge value={state.status} />} data-testid="wallet-registration">
      {!state.available ? <Note tone="medium">{state.problem}.</Note> : (
        <div className="grid gap-4">
          {state.status === 'mismatch' && <Note tone="critical" icon={ShieldAlert}><strong className="text-critical">The hash in the database is not the registered one.</strong> The blockchain cannot be changed, so the database record was.</Note>}
          {r ? <Facts items={[['Registered by', <Address key="a" value={r.by.address} name={r.by.name} />], ['Time of the block', formatTime(seconds(r.at))], ['Transaction', t?.tx_hash ? <TxLink key="t" hash={t.tx_hash} /> : 'Not known to this database'], ['Block', t?.block?.toLocaleString('en-IN') ?? '—'], ['Hash in the contract', <CopyText key="h" value={r.sha256} label="registered hash" className="text-xs" />]]} />
            : state.status === 'pending' ? <p className="flex items-center gap-2 text-sm text-muted"><LoaderCircle size={15} className="animate-spin text-cyan" aria-hidden />The transaction was sent. The next block confirms it.</p>
              : <p className="text-sm leading-relaxed text-muted">The platform records every hash by itself. A registration adds the signature of a person's own wallet, which not even the platform can make. It costs nothing.</p>}
          {state.can_register && signs?.includes('evidence') && <SignButton path={`/chain/evidence/${id}/prepare`} auto={auto}>Register with MetaMask</SignButton>}
          {!state.can_register && state.status === 'not_registered' && <p className="text-[13px] text-faint">The investigator who added this evidence, or who holds it now, can register it.</p>}
        </div>
      )}
    </Card>
  )
}

/** One signature for everything this person did with the item and did not sign yet. */
export function CustodySigning({ id, state }: { id: string; state?: ChainEvidence }) {
  const open = Object.values(state?.events ?? {}).filter((e) => e.can_sign).length
  const [shown, setShown] = useState(false)
  if (!state || (!open && !shown)) return null
  return <div className="mb-5 rounded-xl border border-line bg-bg p-4" onClickCapture={() => setShown(true)}><p className="mb-3 text-sm text-muted">{open ? `${count(open, 'event')} of yours ${open === 1 ? 'is' : 'are'} not signed with your wallet yet.` : 'Everything you did here is signed.'}</p><SignButton path={`/chain/evidence/${id}/custody/prepare`} body={{}} variant="secondary">Sign {open === 1 ? 'my event' : `my ${open} events`} with MetaMask</SignButton></div>
}
export function SignedBadge({ event, state }: { event: string; state?: ChainEvidence }) {
  const found = state?.events[event]
  if (!found) return null
  if (found.recorded) return <Tip text={`Signed with the wallet of the person who did it. Type on the blockchain: ${found.type}.`}><Badge tone="signal" tabIndex={0}><FileSignature size={12} aria-hidden />Wallet signed</Badge></Tip>
  return found.transaction?.status === 'submitted' ? <Badge tone="cyan"><LoaderCircle size={12} className="animate-spin" aria-hidden />Signing</Badge> : null
}
export function SignedDetails({ hash, state }: { hash: string; state?: ChainEvidence }) {
  const found = state?.custody.find((c) => c.event_hash === hash)
  if (!found) return null
  return <p className="mt-3 border-t border-line pt-3 text-[13px] text-muted">Signed on the blockchain as “{found.type}” by <Address value={found.by.address} name={found.by.name} />, {formatTime(seconds(found.at))}</p>
}

function BriefTx({ tx }: { tx: TxBrief | null }) { return tx?.tx_hash ? <TxLink hash={tx.tx_hash} /> : <span className="text-faint">Not known to this database</span> }

export function IncidentRegistration({ id }: { id: string }) {
  const { data: state } = useApi<ChainIncident>(`/chain/incidents/${id}`, 20_000)
  const { signs } = useWallet().overview ?? {}
  if (!state) return null
  const badge = state.status === 'verified' ? <OutcomeBadge value="verified" /> : state.status === 'tampered' ? <OutcomeBadge value="tampered" /> : state.status === 'error' ? <OutcomeBadge value="error" /> : <Badge>Not registered</Badge>
  return (
    <Card title={<span className="flex items-center gap-2"><Fox size={20} />Blockchain record</span>} action={badge} data-testid="incident-registration">
      {!state.available ? <Note tone="medium">{state.problem}.</Note> : (
        <div className="grid gap-4">
          {state.status === 'tampered' && <Note tone="critical" icon={ShieldAlert}>Version {state.broken.join(', ')} no longer matches the hash on the blockchain. The stored copy was changed.</Note>}
          {!state.versions.length && <p className="text-sm leading-relaxed text-muted">Registering stores one hash of the incident, its indicators and its linked evidence. No text leaves the platform.</p>}
          {state.versions.length > 0 && <ol className="grid gap-3">{[...state.versions].reverse().map((v) => <li key={v.version} className="rounded-lg border border-line px-3 py-2.5 text-sm"><span className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium">Version {v.version}</span>{v.intact ? <Badge tone="signal"><Check size={12} aria-hidden />Matches</Badge> : <Badge tone="critical">Changed</Badge>}</span><span className="mt-1 block text-[13px] text-muted">{v.status && `Status ${v.status}, severity ${v.severity}, ${count(v.evidence ?? 0, 'evidence item')}`}</span><span className="mt-1 flex flex-wrap items-center gap-x-3 text-[13px] text-faint">{v.by.name ?? shortAddress(v.by.address)}, {formatTime(seconds(v.at))} <BriefTx tx={v.transaction} /></span></li>)}</ol>}
          {state.changed.length > 0 && <Note>Changed since the last version: {state.changed.join(', ')}. {state.can_register ? 'Record a new version to keep the history complete.' : ''}</Note>}
          {state.pending && <p className="flex items-center gap-2 text-sm text-muted"><LoaderCircle size={15} className="animate-spin text-cyan" aria-hidden />A new version waits for its block.</p>}
          {state.evidence.length > 0 && <p className="text-[13px] text-muted">Linked evidence: {state.evidence.map((e, i) => <span key={e.id}>{i > 0 && ', '}<Link to={`/app/evidence/${e.id}`} className="font-mono text-cyan hover:underline">{e.reference}</Link></span>)}</p>}
          {state.can_register && !state.pending && signs?.includes('incident') && <SignButton key={state.versions.length} path={`/chain/incidents/${id}/prepare`}>{state.versions.length ? `Record version ${state.versions.length + 1}` : 'Register with MetaMask'}</SignButton>}
        </div>
      )}
    </Card>
  )
}

export function IntelRegistration({ id, hidden }: { id: string; hidden: boolean }) {
  const { data: state } = useApi<ChainIntel>(`/chain/intel/${id}`, 20_000)
  const { signs } = useWallet().overview ?? {}
  if (!state) return null
  const badge = state.status === 'verified' ? <OutcomeBadge value="verified" /> : state.status === 'tampered' ? <OutcomeBadge value="tampered" /> : state.status === 'error' ? <OutcomeBadge value="error" /> : <Badge>Not registered</Badge>
  return (
    <section className="rounded-xl border border-line bg-bg p-4" data-testid="intel-registration">
      <header className="mb-3 flex flex-wrap items-center justify-between gap-2"><h3 className="flex items-center gap-2 text-sm font-semibold"><Fox />Origin and integrity on the blockchain</h3>{badge}</header>
      {!state.available ? <Note tone="medium">{state.problem}.</Note> : (
        <div className="grid gap-4">
          {state.status === 'verified' && <p className="text-sm text-muted">This report is exactly the one that was registered.</p>}
          {state.status === 'tampered' && <Note tone="critical" icon={ShieldAlert}>This text is not the one that was registered. Do not rely on it.</Note>}
          {state.status === 'not_registered' && <p className="text-sm leading-relaxed text-muted">Registering stores one hash of the report. Recipients can then see that nobody changed it. The text and the recipients stay here.</p>}
          {state.registration && <Facts items={[['Registered by', state.registration.by ? <Address key="b" value={state.registration.by.address} name={state.registration.by.name} /> : 'Source withheld'], ['Time of the block', formatTime(seconds(state.registration.at))], ...(state.transaction?.tx_hash ? [['Transaction', <TxLink key="t" hash={state.transaction.tx_hash} />] as [string, ReactNode]] : []), ['Hash', <CopyText key="h" value={state.registration.hash} label="report hash" className="text-xs" />]]} />}
          {hidden && state.can_register && <Note tone="medium">You hid your organization. Your wallet address is public on the blockchain, so somebody who knows it could tell who registered this.</Note>}
          {state.can_register && signs?.includes('intel') && <SignButton path={`/chain/intel/${id}/prepare`}>Register with MetaMask</SignButton>}
          {state.status !== 'not_registered' && state.events.length > 0 && <div><h4 className="mb-2 text-[13px] text-faint">Sharing, recorded one by one</h4><ul className="grid gap-3">{state.events.map((e) => <li key={e.subject_id + e.version} className="grid gap-2 text-sm"><span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="min-w-0 flex-1">{e.text} <span className="text-[13px] text-faint">{formatTime(e.at)}</span></span>{e.transaction?.status === 'confirmed' ? <BriefTx tx={e.transaction} /> : !e.can_record && <Badge>Not recorded</Badge>}</span>{e.can_record && <SignButton path={`/chain/intel/${id}/sharing/prepare`} body={{ subject_id: e.subject_id, version: e.version }} variant="secondary">Record “{e.type}”</SignButton>}</li>)}</ul></div>}
        </div>
      )}
    </section>
  )
}

const NETWORK_TEXT = { unknown: 'Reading the network', right: '', wrong: 'Wrong network', other: 'Another network with the same chain ID', down: 'MetaMask cannot reach the node' }

/** In the header: is my wallet connected, and to the right network? */
export function WalletButton() {
  const wallet = useWallet()
  const { overview, address, balance, network, linked } = wallet
  const [open, setOpen] = useState(false)
  const { busy, error, run, clear } = useAction()
  if (!overview?.may_link) return null
  const bad = address && network !== 'right' && network !== 'unknown'
  return (
    <Popover.Root open={open} onOpenChange={(next) => { setOpen(next); clear() }}>
      <Popover.Trigger aria-label={address ? `Wallet ${shortAddress(address)}${bad ? `, ${NETWORK_TEXT[network]}` : ''}` : 'Connect a wallet'} className={cn('flex h-9 items-center gap-2 rounded-lg border px-2.5 text-[13px] hover:bg-raised', bad ? 'border-medium/50 text-medium' : address ? 'border-signal/35 text-ink' : 'border-line-strong text-muted hover:text-ink')}>
        <Fox /><span className="hidden sm:block">{address ? <span className="font-mono">{shortAddress(address)}</span> : 'Connect wallet'}</span>{address && <span className={cn('size-2 rounded-full', bad ? 'bg-medium' : network === 'right' ? 'bg-signal' : 'bg-line-strong')} aria-hidden />}
      </Popover.Trigger>
      <Popover.Portal><Popover.Content align="end" sideOffset={8} className="z-[1100] grid w-[min(21rem,calc(100vw-2rem))] gap-4 rounded-xl border border-line-strong bg-surface p-4 shadow-2xl">
        <div className="flex items-center gap-3"><Fox size={30} /><div className="min-w-0"><h2 className="text-sm font-semibold">MetaMask</h2><p className="text-[13px] text-muted">{address ? bad ? NETWORK_TEXT[network] : `Connected${network === 'right' ? ` to ${overview.network?.name}` : ''}` : wallet.installed ? 'Not connected' : 'Not installed in this browser'}</p></div></div>
        {address && <Facts className="sm:grid-cols-1" items={[['Address', <CopyText key="a" value={address} label="address" className="text-xs" />], ['Balance', balance === null ? 'Only shown on the right network' : `${formatEther(balance)} ${overview.network?.currency ?? 'ETH'}`], ['Linked to your account', wallet.matches ? linked?.ready ? 'Yes, approved' : 'Yes, waiting' : linked ? `No, your linked wallet is ${shortAddress(linked.address)}` : 'Not yet']]} />}
        {!overview.available && <Note tone="medium">{overview.problem}.</Note>}
        <ErrorNote error={error} />
        <div className="flex flex-wrap gap-2">{!address && <ConnectButton size="sm" variant="primary" />}{bad && <Button size="sm" variant="primary" icon={RefreshCw} busy={busy} onClick={() => void run(wallet.switchNetwork)}>Switch network</Button>}<Link to="/app/blockchain" onClick={() => setOpen(false)} className={buttonStyle({ size: 'sm' })}><Blocks size={15} aria-hidden />Blockchain &amp; Wallet</Link>{address && <Button size="sm" variant="ghost" icon={Unplug} onClick={() => void wallet.disconnect()}>Disconnect</Button>}</div>
      </Popover.Content></Popover.Portal>
    </Popover.Root>
  )
}

