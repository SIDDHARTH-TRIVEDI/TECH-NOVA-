import { motion } from 'framer-motion'
import { ArrowRightLeft, Ban, BadgeCheck, CircleCheck, CircleX, Eye, FileSignature, Fingerprint, FolderClosed, FolderOpen, Microscope, ShieldAlert, ShieldCheck, Stamp, Upload, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { formatTime, words } from '../lib/format'
import type { ChainEvidence, CustodyEvent, EvidenceDetail, Verification } from '../lib/types'
import { CopyText, HashStrip, LedgerBadge } from './bits'
import { OutcomeBadge, SignedBadge, SignedDetails } from './chain'
import { cn, Facts, Note } from './ui'

const ICONS: Record<string, LucideIcon> = {
  submitted: Upload, hash_generated: Fingerprint, integrity_registered: Stamp, wallet_registered: FileSignature, transfer_requested: ArrowRightLeft, transfer_accepted: CircleCheck, transfer_rejected: CircleX, transfer_cancelled: Ban,
  verified: BadgeCheck, verification_failed: ShieldAlert, accessed: Eye, examined: Microscope, investigation_closed: FolderClosed, investigation_reopened: FolderOpen,
}

export function CustodyCheck({ check }: { check: EvidenceDetail['custody_check'] }) {
  if (check.status === 'tampered') return <Note tone="critical" icon={ShieldAlert}><strong className="text-critical">The history does not match its records.</strong> {check.problem}</Note>
  if (check.status === 'intact') return <Note tone="signal" icon={ShieldCheck}><strong className="text-signal">History intact.</strong> All {check.recorded} events are signed, linked in order and match the ledger.</Note>
  return <Note tone="medium">{check.status === 'waiting' ? `${check.recorded} events are confirmed by the ledger. Newer ones are still being recorded.` : `The ledger could not be checked. ${check.problem ?? 'Try again shortly.'}`}</Note>
}

/** Every event links to the one before it. Selecting one shows the technical proof. */
export function CustodyTimeline({ events, chain }: { events: CustodyEvent[]; chain?: ChainEvidence }) {
  const [open, setOpen] = useState<string>()
  return (
    <ol>
      {events.map((event, index) => {
        const Icon = ICONS[event.action] ?? BadgeCheck
        const shown = open === event.id
        const bad = event.action === 'verification_failed'
        return (
          <motion.li key={event.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: Math.min(index * 0.05, 0.5) }} className="relative flex gap-4 pb-2">
            {index < events.length - 1 && <span aria-hidden className="absolute top-10 bottom-0 left-[19px] w-0.5 bg-signal/30" />}
            <span className={cn('z-10 grid size-10 shrink-0 place-items-center rounded-xl border bg-surface', bad ? 'border-critical/50 text-critical' : 'border-signal/40 text-signal')}><Icon size={17} aria-hidden /></span>
            <div className="min-w-0 flex-1 pb-4">
              <button type="button" aria-expanded={shown} onClick={() => setOpen(shown ? undefined : event.id)} className="w-full rounded-lg text-left">
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="font-medium">{words(event.action)}</span><LedgerBadge ledger={event.ledger} /><SignedBadge event={event.id} state={chain} /><span className="ml-auto text-[13px] text-cyan">{shown ? 'Hide proof' : 'Show proof'}</span></span>
                <span className="mt-0.5 block text-sm text-muted">{event.user_name}, {event.org_name} ({event.user_role})</span><span className="block text-[13px] text-faint">{formatTime(event.created_at)}</span>
                {event.detail && <span className="mt-1 block text-sm break-words">{event.detail}</span>}
              </button>
              {shown && <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-3 rounded-lg border border-line bg-bg p-4"><Facts className="sm:grid-cols-1" items={[
                ['Hash of this event', <CopyText key="h" value={event.event_hash} label="event hash" className="text-xs" />], ['Hash of the event before', event.number === 1 ? 'None, this is the first event' : <CopyText key="p" value={event.previous_hash} label="previous hash" className="text-xs" />],
                [`Signature of ${event.user_name} (Ed25519)`, <CopyText key="s" value={event.signature} label="signature" className="text-xs" />], ['Recorded on', event.ledger.label], ...(event.ledger.tx ? [[event.ledger.is_blockchain ? 'Transaction' : 'Ledger entry', <CopyText key="t" value={event.ledger.tx} label="ledger entry" className="text-xs" />] as [string, React.ReactNode]] : [])]} /><SignedDetails hash={event.event_hash} state={chain} /></motion.div>}
            </div>
          </motion.li>
        )
      })}
    </ol>
  )
}

/** The verdict, large and unmistakable, with both hashes. */
export function VerificationResult({ result }: { result: Verification }) {
  const pass = result.result === 'pass'
  const fail = result.result === 'fail'
  const Icon = pass ? ShieldCheck : ShieldAlert
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} role="status" className={cn('rounded-xl border p-5', pass ? 'border-signal/50 bg-signal/5' : fail ? 'border-critical/60 bg-critical/5' : 'border-medium/50 bg-medium/5')}>
      <div className="flex items-start gap-4"><motion.span initial={{ scale: 0.6 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 300, damping: 16 }} className={cn('grid size-12 shrink-0 place-items-center rounded-xl', pass ? 'bg-signal text-[#04150f]' : fail ? 'bg-critical text-[#2a0509]' : 'bg-medium text-[#241c02]')}><Icon size={26} aria-hidden /></motion.span>
        <div><p className={cn('text-xl font-semibold', pass ? 'text-signal' : fail ? 'text-critical' : 'text-medium')}>{pass ? 'Integrity verified' : fail ? 'Hash mismatch' : 'Not confirmed'}</p>{result.outcome && <OutcomeBadge value={result.outcome} className="my-1.5" />}<p className="mt-0.5 text-sm leading-relaxed text-muted">{result.explanation}</p></div></div>
      <div className="mt-5 grid gap-4">
        <div><p className="mb-1 text-[13px] text-muted">Recorded at intake</p><HashStrip hash={result.recorded_sha256} height={30} /><CopyText value={result.recorded_sha256} label="recorded hash" className="mt-1 text-[11px] text-faint" /></div>
        {result.computed_sha256 && <div><p className="mb-1 text-[13px] text-muted">Calculated now from {result.submitted_name || 'the stored original'}</p><HashStrip hash={result.computed_sha256} against={result.recorded_sha256} height={30} /><CopyText value={result.computed_sha256} label="calculated hash" className={cn('mt-1 text-[11px]', fail ? 'text-critical' : 'text-faint')} /></div>}
        {result.ledger_sha256 && <p className="text-[13px] text-muted">The ledger holds {result.ledger_sha256 === result.recorded_sha256 ? 'the same hash as the record.' : <strong className="text-critical">a different hash than the record.</strong>}</p>}
        {result.registry_sha256 && <p className="text-[13px] text-muted">The investigator's wallet registered {result.registry_sha256 === result.computed_sha256 ? 'exactly this hash.' : <strong className="text-critical">a different hash.</strong>}</p>}
      </div>
    </motion.div>
  )
}
