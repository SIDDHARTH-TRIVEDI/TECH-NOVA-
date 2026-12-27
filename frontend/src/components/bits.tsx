// Product-specific pieces: brand, badges, hash fingerprints and timelines.
import { Activity, AlertOctagon, AlertTriangle, Banknote, Bug, Check, ChevronsUp, CircleDot, Copy, Database, DoorOpen, Fish, FlaskConical, KeyRound, Lock, LogIn, ShieldAlert, ShieldCheck, ShieldQuestion, UserX, Waves, type LucideIcon } from 'lucide-react'
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { ago, CATEGORIES, formatTime, STATUSES, words } from '../lib/format'
import type { LedgerInfo, Origin, Severity, TimelineItem } from '../lib/types'
import { Badge, cn, Tip, type Tone } from './ui'

/** A sealed hexagon with a linked chain inside: a protected record that is connected to others. */
export function LogoMark({ size = 32, className }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} className={className} aria-hidden>
      <path d="M24 3 42 13.5v21L24 45 6 34.5v-21Z" fill="#0b1a1c" stroke="#2ee6a0" strokeWidth="2.4" strokeLinejoin="round" />
      <path d="M24 12.5v7m0 9v7M16.4 19.6l4.3 2.4m6.6 4 4.3 2.4m0-8.8-4.3 2.4m-6.6 4-4.3 2.4" stroke="#45d4ef" strokeWidth="2" strokeLinecap="round" />
      <circle cx="24" cy="24" r="4.2" fill="#2ee6a0" />
      {[[24, 11], [35, 18], [35, 30], [24, 37], [13, 30], [13, 18]].map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="2.1" fill="#e8eef7" />)}
    </svg>
  )
}
export function Logo({ small }: { small?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark size={small ? 28 : 34} />
      <span className={cn('font-semibold tracking-[0.14em]', small ? 'text-[13px]' : 'text-[15px]')}>SENTINEL <span className="text-signal">CORE</span></span>
    </span>
  )
}

const SEVERITY_ICONS: Record<Severity, LucideIcon> = { critical: AlertOctagon, high: AlertTriangle, medium: ChevronsUp, low: CircleDot }
export function SeverityBadge({ value }: { value: Severity }) {
  const Icon = SEVERITY_ICONS[value]
  return <Badge tone={value}><Icon size={12} aria-hidden />{words(value)}</Badge>
}
const STATUS_TONES: Record<string, Tone> = {
  open: 'medium', investigating: 'cyan', active: 'cyan', review: 'medium', contained: 'low', resolved: 'signal', closed: 'neutral', verified: 'signal', mismatch: 'critical', unverified: 'neutral',
  pending: 'medium', in_progress: 'cyan', done: 'signal', accepted: 'signal', rejected: 'critical', final: 'signal', draft: 'medium', acknowledged: 'neutral', expired: 'neutral',
}
export function StatusBadge({ value, label }: { value: string; label?: string }) {
  return <Badge tone={STATUS_TONES[value]}>{label ?? STATUSES[value] ?? words(value)}</Badge>
}
const ORIGINS: Record<Origin, [string, Tone, string] | null> = {
  demo: ['DEMO DATA', 'medium', 'Fictional record from the demonstration scenario. It never happened.'],
  simulation: ['SIMULATION', 'cyan', 'Created by the attack digital twin. No real system was involved.'],
  test: ['TEST', 'neutral', 'Created by the testing centre.'],
  synthetic: ['SYNTHETIC', 'medium', 'Made by the Data Lab for practice. It never happened.'],
  public: ['PUBLIC DATASET', 'low', 'A record from a published research dataset. It does not describe an attack on anyone here.'],
  feed: ['LIVE FEED', 'cyan', 'Downloaded from a public threat feed at the time shown in its dataset. Not checked by this platform.'],
  live: null,
}
export function OriginBadge({ value }: { value: Origin }) {
  const found = ORIGINS[value]
  return found && <Tip text={found[2]}><Badge tone={found[1]} tabIndex={0} className="font-mono text-[10px] tracking-wide">{found[0]}</Badge></Tip>
}
const TLP: Record<string, [Tone, string]> = {
  clear: ['neutral', 'No limit on sharing.'], green: ['signal', 'For the community, but not in public.'],
  amber: ['medium', 'Only for the chosen organizations and people there who need it.'], red: ['critical', 'Only for the named recipients. Do not pass it on.'],
}
export function TlpBadge({ value }: { value: string }) {
  return <Tip text={`Traffic Light Protocol. ${TLP[value]?.[1]}`}><Badge tone={TLP[value]?.[0]} tabIndex={0} className="font-mono">TLP:{value.toUpperCase()}</Badge></Tip>
}
export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  phishing: Fish, ransomware: Lock, malware: Bug, data_breach: Database, financial_fraud: Banknote, ddos: Waves, account_compromise: KeyRound, suspicious_login: LogIn, unauthorized_access: DoorOpen, insider_threat: UserX, suspicious_network: Activity, other: CircleDot,
}
export function Category({ value }: { value: string }) {
  const Icon = CATEGORY_ICONS[value] ?? CircleDot
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><Icon size={14} className="text-faint" aria-hidden />{CATEGORIES[value] ?? words(value)}</span>
}
export function LedgerBadge({ ledger }: { ledger: LedgerInfo }) {
  const tip = !ledger.mode ? 'The record is saved and will be sent to the ledger shortly.' : ledger.is_blockchain
    ? 'Recorded by a smart contract on a permissioned Hyperledger Besu network.' : 'Recorded in a signed local ledger for development. This is not a blockchain.'
  return <Tip text={tip}><Badge tabIndex={0} tone={!ledger.mode ? 'medium' : ledger.is_blockchain ? 'signal' : 'neutral'}>{!ledger.mode ? 'Waiting for ledger' : ledger.is_blockchain ? `Besu block ${ledger.block}` : `Dev ledger #${ledger.block}`}</Badge></Tip>
}
export function IntegrityBadge({ value }: { value: string }) {
  const [tone, Icon, text]: [Tone, LucideIcon, string] = value === 'verified' ? ['signal', ShieldCheck, 'Verified'] : value === 'mismatch' ? ['critical', ShieldAlert, 'Mismatch'] : ['neutral', ShieldQuestion, 'Not verified yet']
  return <Badge tone={tone}><Icon size={12} aria-hidden />{text}</Badge>
}

/**
 * The hash fingerprint: each bar is one byte of the SHA-256. Changing a single bit of a file changes the whole
 * strip, so a mismatch can be seen at a glance. With `against`, bars that differ turn red.
 */
export function HashStrip({ hash, against, height = 28, className }: { hash: string; against?: string | null; height?: number; className?: string }) {
  const bytes = hash.match(/../g) ?? []
  const other = against?.match(/../g)
  return (
    <svg viewBox={`0 0 ${bytes.length * 6 - 2} 32`} height={height} preserveAspectRatio="none" className={cn('block w-full', className)} role="img" aria-label={`Fingerprint of hash ${hash.slice(0, 12)}`}>
      {bytes.map((byte, index) => {
        const tall = 6 + (parseInt(byte, 16) / 255) * 26
        const different = other && other[index] !== byte
        return <rect key={index} x={index * 6} y={32 - tall} width="4" height={tall} rx="1" fill={different ? 'var(--color-critical)' : other ? 'var(--color-signal)' : index % 2 ? '#2ee6a0' : '#45d4ef'} opacity={other || index % 2 ? 1 : 0.75} />
      })}
    </svg>
  )
}

export function CopyText({ value, label, className, children }: { value: string; label: string; className?: string; children?: ReactNode }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(value)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button type="button" onClick={copy} aria-label={copied ? 'Copied' : `Copy ${label}`} className={cn('group inline-flex max-w-full items-start gap-1.5 text-left font-mono text-[13px] break-all hover:text-signal', className)}>
      <span className="min-w-0">{children ?? value}</span>
      {copied ? <Check size={13} className="mt-1 shrink-0 text-signal" aria-hidden /> : <Copy size={13} className="mt-1 shrink-0 text-faint group-hover:text-signal" aria-hidden />}
    </button>
  )
}

export function When({ at, className }: { at: string; className?: string }) {
  return <time dateTime={at} title={formatTime(at)} className={cn('whitespace-nowrap text-faint', className)}>{ago(at)}</time>
}

export function Timeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="relative grid gap-5 before:absolute before:top-2 before:bottom-2 before:left-[5px] before:w-px before:bg-line">
      {items.map((item) => (
        <li key={item.id} className="relative pl-6">
          <span aria-hidden className={cn('absolute top-1.5 left-0 size-[11px] rounded-full border-2 border-surface', item.kind === 'note' || item.kind === 'update' ? 'bg-cyan' : item.kind === 'observation' ? 'bg-medium' : item.kind === 'analysis' ? 'bg-signal' : 'bg-line-strong')} />
          <p className="flex flex-wrap items-center gap-x-2 text-[13px] text-muted">
            <span className="font-medium text-ink">{item.user.name}</span> <span>{item.user.org}</span> <When at={item.created_at} />
            {['note', 'observation', 'update'].includes(item.kind) && <Badge className="py-0">{words(item.kind)}</Badge>}
          </p>
          <p className="mt-0.5 text-sm leading-relaxed break-words whitespace-pre-line">{item.text}</p>
        </li>
      ))}
    </ol>
  )
}

/** Honest label for the active engine: visible wherever an analysis is shown. */
export function EngineBadge({ label, usesAi }: { label: string; usesAi: boolean }) {
  return <Badge tone={usesAi ? 'signal' : 'neutral'}><FlaskConical size={12} aria-hidden />{label}</Badge>
}

interface Toast { id: number; text: string; tone: 'signal' | 'critical' }
const ToastContext = createContext<(text: string, tone?: Toast['tone']) => void>(() => undefined)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const next = useRef(0)
  const show = useCallback((text: string, tone: Toast['tone'] = 'signal') => {
    const id = ++next.current
    setToasts((old) => [...old.slice(-2), { id, text, tone }])
    setTimeout(() => setToasts((old) => old.filter((t) => t.id !== id)), 5000)
  }, [])
  return (
    <ToastContext value={useMemo(() => show, [show])}>
      {children}
      <div aria-live="polite" className="fixed right-4 bottom-4 z-[1400] grid w-[min(22rem,calc(100vw-2rem))] gap-2">
        {toasts.map((toast) => (
          <div key={toast.id} className={cn('flex items-start gap-2.5 rounded-xl border bg-raised px-4 py-3 text-sm shadow-2xl', toast.tone === 'signal' ? 'border-signal/40' : 'border-critical/50')}>
            {toast.tone === 'signal' ? <Check size={17} className="mt-px shrink-0 text-signal" aria-hidden /> : <AlertTriangle size={17} className="mt-px shrink-0 text-critical" aria-hidden />} {toast.text}
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
export const useToast = () => useContext(ToastContext)
