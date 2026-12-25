import { motion, useReducedMotion } from 'framer-motion'
import { ArrowRight, Bot, FileLock2, Map as MapIcon, Network, Pause, Play, ShieldAlert, ShieldCheck, Siren, SquareStack, type LucideIcon } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { HashStrip, Logo } from '../components/bits'
import { Badge, cn, LinkButton } from '../components/ui'
import { LatestVulnerabilities } from '../components/vulnerabilities'
import { useAuth } from '../lib/auth'
import { shortHash } from '../lib/format'
import { outline, project, useStates } from '../lib/geo'
import { useSite, type Site } from '../lib/site'

const BEATS = [
  { word: 'Detect', text: 'Reports from banks, hospitals and universities arrive on one map.' },
  { word: 'Connect', text: 'A shared domain links three of them, and the reason is shown.' },
  { word: 'Investigate', text: 'The evidence is encrypted, hashed and tracked at every handover.' },
  { word: 'Defend', text: 'Teams contain the attack together and warn everyone else.' },
]
/** Without demo data there is no invented attack to narrate, so these describe what the platform does. */
const LIVE_TEXT = [
  'Organizations report incidents, and every report appears on one map.',
  'Reports that share a domain, address or file are linked, and the reason is shown.',
  'Evidence is encrypted, hashed and tracked at every handover.',
  'Teams contain the attack together and warn everyone else.',
]
const PLACES: [number, number][] = [[72.57, 23.02], [73.2, 22.3], [77.2, 28.6], [72.88, 19.07], [78.48, 17.38], [80.27, 13.08], [88.36, 22.57], [77.59, 12.97], [80.95, 26.85]]
const POINTS = PLACES.map(([lng, lat]) => project(lng, lat))
const LINKED = [0, 2, 4]
const HUB: [number, number] = project(82.5, 22)

/** The tagline, played on a map. The places and events are made up for this illustration. */
function Scene({ beat }: { beat: number }) {
  const { states } = useStates()
  const paths = useMemo(() => states?.features.map((f) => outline(f.geometry)) ?? [], [states])
  const safe = beat === 3
  return (
    <svg viewBox="0 0 560 640" className="h-full w-full" role="img" aria-label="Illustration: simulated incidents on a map of India being detected, connected, investigated and contained">
      <g fill="#0c1626" stroke="#243650" strokeWidth="0.8">{paths.map((d, i) => <path key={i} d={d} />)}</g>
      {beat >= 1 && LINKED.map((index, i) => (
        <motion.path key={index} d={`M${POINTS[index].join(' ')} L${HUB.join(' ')}`} fill="none" stroke={safe ? '#2ee6a0' : '#45d4ef'} strokeWidth="1.8" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.7, delay: i * 0.12 }} />
      ))}
      {POINTS.map(([x, y], i) => {
        const linked = LINKED.includes(i)
        const color = safe && linked ? '#2ee6a0' : linked ? '#ff6474' : i % 3 ? '#f0cb55' : '#ff9f59'
        return (
          <motion.g key={i} initial={{ opacity: 0 }} animate={{ opacity: beat >= 1 && !linked ? 0.35 : 1 }} transition={{ delay: beat === 0 ? i * 0.14 : 0 }}>
            {linked && !safe && <motion.circle cx={x} cy={y} fill="none" stroke={color} initial={{ r: 6, opacity: 0.8 }} animate={{ r: 24, opacity: 0 }} transition={{ duration: 2, repeat: Infinity, delay: i * 0.2 }} />}
            <circle cx={x} cy={y} r={linked ? 7 : 5} fill={color} stroke="#060b14" strokeWidth="2" />
          </motion.g>
        )
      })}
      {beat >= 1 && (
        <motion.g initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.5 }}>
          <rect x={HUB[0] - 14} y={HUB[1] - 21} width="228" height="42" rx="9" fill="#111b2d" stroke={safe ? '#2ee6a0' : '#45d4ef'} />
          <circle cx={HUB[0] + 4} cy={HUB[1]} r="5" fill={safe ? '#2ee6a0' : '#45d4ef'} />
          <text x={HUB[0] + 18} y={HUB[1] - 3} fill="#e8eef7" fontSize="12.5" fontFamily="Geist Mono Variable, monospace">secure-kyc.example</text>
          <text x={HUB[0] + 18} y={HUB[1] + 13} fill="#9cadc3" fontSize="11.5" fontFamily="Geist Variable, sans-serif">{safe ? 'Blocked, everyone warned' : 'Same domain in 3 reports'}</text>
        </motion.g>
      )}
    </svg>
  )
}

function Hero({ site }: { site?: Site }) {
  const still = useReducedMotion()
  const [beat, setBeat] = useState(0)
  const [playing, setPlaying] = useState(!still)
  const { user } = useAuth()
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => setBeat((b) => (b + 1) % BEATS.length), 3600)
    return () => clearInterval(timer)
  }, [playing])
  return (
    <section className="grid-lines relative border-b border-line">
      <div className="mx-auto grid max-w-7xl items-center gap-x-10 px-6 pt-12 pb-10 lg:min-h-[calc(100dvh-4rem)] lg:grid-cols-[1.05fr_1fr] lg:py-10">
        <div>
          <h1 aria-label="Detect. Connect. Investigate. Defend." className="text-[clamp(2.75rem,7.5vw,5.5rem)] leading-[0.98] font-semibold tracking-[-0.045em]">
            {BEATS.map(({ word }, index) => (
              <button key={word} type="button" aria-label={`Show: ${word}`} aria-pressed={beat === index} onClick={() => { setBeat(index); setPlaying(false) }} className={cn('block text-left transition-colors duration-500 hover:text-ink', beat === index ? 'text-signal' : 'text-[#3b4d69]')}>{word}.</button>
            ))}
          </h1>
          <p aria-live="off" className="mt-6 min-h-14 max-w-lg text-lg leading-relaxed text-ink">{site?.demo_mode ? BEATS[beat].text : LIVE_TEXT[beat]}</p>
          <p className="mt-3 max-w-lg leading-relaxed text-muted">SENTINEL CORE brings threat intelligence, incident response and digital evidence into one place, so organizations and investigators can work from the same facts.</p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <LinkButton to={user ? '/app' : '/login'} variant="primary" size="lg">{user ? 'Open the platform' : site?.demo_mode ? 'Explore the demo' : site?.setup_needed ? 'Set up your platform' : 'Sign in'}<ArrowRight size={17} aria-hidden /></LinkButton>
            <a href="#tamper" className="px-3 py-3 text-[15px] font-medium text-muted hover:text-ink">Try tamper detection here</a>
          </div>
        </div>
        {site && !site.demo_mode && <div className="mt-10 lg:mt-0"><LatestVulnerabilities /></div>}
        {site?.demo_mode && <div className="relative mx-auto mt-8 h-[min(72vh,640px)] w-full max-w-[560px] lg:mt-0">
          <Scene beat={beat} />
          {beat >= 2 && (
            <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="absolute right-0 bottom-12 w-60 rounded-xl border border-line-strong bg-surface p-4 shadow-2xl">
              <p className="flex items-center gap-2 text-[13px] font-medium"><ShieldCheck size={15} className="text-signal" aria-hidden />Evidence sealed</p>
              <HashStrip hash="7be20f94c1d3a8560e4fb972d816c03a5de94170b2f86c3d59a1e7084bc62f1d" height={26} className="my-2.5" /><p className="font-mono text-[11px] text-faint">SHA-256 7be20f94c1…c62f1d</p>
            </motion.div>
          )}
          <div className="absolute bottom-0 left-0 flex items-center gap-2 text-xs text-faint">
            <button type="button" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Pause the animation' : 'Play the animation'} className="grid size-8 place-items-center rounded-lg border border-line-strong hover:text-ink">{playing ? <Pause size={13} aria-hidden /> : <Play size={13} aria-hidden />}</button>
            Illustration with simulated events
          </div>
        </div>}
      </div>
    </section>
  )
}

const ORIGINAL = 'Change any character of this sentence'
async function sha256(text: string) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

/** A real check, calculated in the visitor's browser. */
function TamperDemo() {
  const [text, setText] = useState(ORIGINAL)
  const [hashes, setHashes] = useState<{ original: string; copy: string }>()
  useEffect(() => {
    let current = true
    if (crypto.subtle) void Promise.all([sha256(ORIGINAL), sha256(text)]).then(([original, copy]) => current && setHashes({ original, copy }))
    return () => { current = false }
  }, [text])
  const same = hashes?.original === hashes?.copy
  return (
    <section id="tamper" className="scroll-mt-16 border-b border-line">
      <div className="mx-auto grid max-w-7xl items-center gap-10 px-6 py-20 lg:grid-cols-[4fr_5fr] lg:py-28">
        <div>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Change one character. The whole fingerprint changes.</h2>
          <p className="mt-4 leading-relaxed text-muted">Every evidence file gets a SHA-256 hash when it arrives. Any later copy can be checked against it. Edit the text to see it for yourself: the hash is calculated in your browser.</p>
          <p className="mt-4 text-[13px] leading-relaxed text-faint">A match shows the file is the one that was recorded. It does not show that the file was genuine when it was collected.</p>
        </div>
        <div className={cn('card p-5 transition-colors sm:p-7', hashes && !same && 'border-critical/50')}>
          <label htmlFor="evidence-text" className="text-[13px] font-medium">Text to check</label>
          <input id="evidence-text" value={text} maxLength={200} onChange={(e) => setText(e.target.value)} className="field mt-1.5 font-mono text-[13px]" />
          {hashes ? (
            <div className="mt-6 grid gap-5">
              <div><p className="mb-1.5 flex justify-between gap-3 text-[13px] text-muted">Recorded text<span className="font-mono text-faint">{shortHash(hashes.original)}</span></p><HashStrip hash={hashes.original} height={36} /></div>
              <div><p className="mb-1.5 flex justify-between gap-3 text-[13px] text-muted">Your version<span className="font-mono text-faint">{shortHash(hashes.copy)}</span></p><HashStrip hash={hashes.copy} against={hashes.original} height={36} /></div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4" aria-live="polite">
                <p className={cn('flex items-center gap-2 font-medium', same ? 'text-signal' : 'text-critical')}>{same ? <ShieldCheck size={19} aria-hidden /> : <ShieldAlert size={19} aria-hidden />}{same ? 'Match: nothing was changed' : 'Mismatch: the text was changed'}</p>
                {!same && <button type="button" onClick={() => setText(ORIGINAL)} className="text-sm text-cyan hover:underline">Restore the original</button>}
              </div>
            </div>
          ) : <p className="mt-6 text-sm text-muted">This demonstration needs a secure connection (HTTPS or localhost). The platform itself calculates hashes on the server.</p>}
        </div>
      </div>
    </section>
  )
}

const FEATURES: { icon: LucideIcon; title: string; text: string; wide?: boolean }[] = [
  { icon: MapIcon, title: 'National Threat Radar', text: 'Every reported incident on a map of India, filtered by state, attack type, severity and date. Each organization controls what others see.', wide: true },
  { icon: Bot, title: 'Intelligence Copilot', text: 'Paste a link, email or address. Get a risk score, the evidence behind it and clear next steps.' },
  { icon: Network, title: 'Relationship Graph', text: 'See which reports share a domain, sender or file, and why that matters.' },
  { icon: FileLock2, title: 'Evidence Vault and Custody', text: 'Encrypted files, signed handovers and a history that shows if anyone changed it. Records can be anchored on a permissioned blockchain.', wide: true },
  { icon: Siren, title: 'Emergency Coordination', text: 'One room for banks, hospitals and police, with shared tasks and a live record.', wide: true },
  { icon: SquareStack, title: 'Attack Digital Twin', text: 'Play a simulated phishing attack, then switch on defences and compare.' },
]
const LIFECYCLE = [
  ['Report', 'An organization describes what happened. Indicators are found in the text.'],
  ['Analyse', 'Signals are scored and explained, with an optional AI opinion.'],
  ['Connect', 'Matching reports are linked, and each link lists its reasons.'],
  ['Preserve', 'Investigators register evidence. It is hashed, encrypted and signed for.'],
  ['Respond', 'Tasks go to the right people, across organizations if needed.'],
  ['Share', 'Findings are redacted, shared with chosen recipients and tracked.'],
]
const SECURITY = [
  ['Encryption at rest', 'AES-256-GCM with a separate key for each evidence file'],
  ['Integrity', 'SHA-256 hashes and Ed25519 signatures on every custody event'],
  ['Access', 'Six roles, checked by the server on every request'],
  ['Passwords', 'Argon2id, with limits on repeated attempts'],
  ['Audit', 'A hash-linked log that shows if an entry was changed or removed'],
  ['Ledger', 'Hyperledger Besu, or a signed local ledger that is clearly labelled'],
  ['Analysis', 'A transparent rule engine, with optional Gemini or a local Ollama model'],
  ['Built with', 'React, FastAPI, PostgreSQL and Docker. No paid service is required'],
]

export function Landing() {
  const site = useSite()
  const { user } = useAuth()
  return (
    <div>
      <header className="sticky top-0 z-50 border-b border-line bg-bg/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-6"><Link to="/" aria-label="SENTINEL CORE home"><Logo small /></Link>
          <nav aria-label="Main" className="hidden gap-7 text-sm text-muted md:flex"><a href="#features" className="hover:text-ink">Features</a><a href="#lifecycle" className="hover:text-ink">How it works</a><a href="#security" className="hover:text-ink">Security</a></nav>
          <LinkButton to={user ? '/app' : '/login'} size="sm">{user ? 'Open platform' : 'Sign in'}</LinkButton></div>
      </header>
      <main>
        <Hero site={site} />
        <TamperDemo />
        <section id="features" className="scroll-mt-16 border-b border-line bg-surface/40">
          <div className="mx-auto max-w-7xl px-6 py-20 lg:py-28">
            <h2 className="max-w-2xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Separate reports, one connected case</h2>
            <p className="mt-4 max-w-2xl leading-relaxed text-muted">The same attack often hits several organizations, and each one sees only its own part. The modules share the same records, so a finding in one place is useful in all the others.</p>
            <div className="mt-12 grid gap-4 md:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, text, wide }) => (
                <article key={title} className={cn('card p-6', wide && 'md:col-span-2')}><Icon size={22} strokeWidth={1.7} className="text-signal" aria-hidden /><h3 className="mt-5 text-lg font-semibold">{title}</h3><p className="mt-1.5 max-w-lg text-[15px] leading-relaxed text-muted">{text}</p></article>))}
            </div>
          </div>
        </section>
        <section id="lifecycle" className="scroll-mt-16 border-b border-line">
          <div className="mx-auto max-w-7xl px-6 py-20 lg:py-28">
            <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">From first report to shared lesson</h2>
            <ol className="mt-12 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-6 lg:gap-x-5">
              {LIFECYCLE.map(([title, text], index) => (
                <li key={title} className="relative"><div className="mb-4 flex items-center gap-3"><span className="grid size-8 shrink-0 place-items-center rounded-lg border border-signal/40 bg-signal/10 font-mono text-sm text-signal">{index + 1}</span><span className="h-px flex-1 bg-line-strong max-sm:hidden" aria-hidden /></div><h3 className="font-semibold">{title}</h3><p className="mt-1.5 text-sm leading-relaxed text-muted">{text}</p></li>))}
            </ol>
          </div>
        </section>
        <section id="security" className="scroll-mt-16 border-b border-line bg-surface/40">
          <div className="mx-auto grid max-w-7xl gap-12 px-6 py-20 lg:grid-cols-[1fr_2fr] lg:py-28">
            <div><h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Protected, and honest about its limits</h2><p className="mt-4 leading-relaxed text-muted">The platform always says which engine analysed a message and where a custody record is stored. A ledger record supports a tamper-evident history. It does not decide what a court accepts.</p></div>
            <dl className="grid gap-x-10 sm:grid-cols-2">{SECURITY.map(([name, text]) => <div key={name} className="border-t border-line py-4"><dt className="font-medium">{name}</dt><dd className="mt-1 text-sm leading-relaxed text-muted">{text}</dd></div>)}</dl>
          </div>
        </section>
        {site?.demo_mode && <section className="grid-lines">
          <div className="mx-auto max-w-7xl px-6 py-20 lg:py-28">
            <div className="flex flex-wrap items-end justify-between gap-8">
              <div className="max-w-2xl"><h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">See it from every seat in the room</h2><p className="mt-4 leading-relaxed text-muted">Sign in as a command centre administrator, police investigator, forensic expert, security officer, legal reviewer or analyst. Each role has its own overview and menu.</p></div>
              <LinkButton to="/login" variant="primary" size="lg">Choose a role<ArrowRight size={17} aria-hidden /></LinkButton>
            </div>
          </div>
        </section>}
      </main>
      <footer className="border-t border-line bg-surface/60">
        <div className="mx-auto grid max-w-7xl gap-8 px-6 py-12 text-sm text-muted md:grid-cols-[2fr_1fr_1fr]">
          <div><Logo small /><p className="mt-4 max-w-md leading-relaxed">Unified cyber threat intelligence and digital evidence management.</p><p className="mt-3 max-w-md text-[13px] leading-relaxed text-faint"><Badge tone="medium" className="mr-2 font-mono text-[10px]">PROTOTYPE</Badge>{site?.demo_mode && 'All organizations, people and incidents are fictional. '}Not connected to or endorsed by CERT-In, police, courts or any government network.</p></div>
          <div className="grid content-start gap-2"><a href="#features" className="hover:text-ink">Features</a><a href="#lifecycle" className="hover:text-ink">How it works</a><a href="#security" className="hover:text-ink">Security and technology</a></div>
          <div className="grid content-start gap-2"><Link to="/login" className="hover:text-ink">Sign in</Link><a href="/api/docs" className="hover:text-ink">API documentation</a><a href="https://github.com/datameet/maps" target="_blank" rel="noreferrer" className="hover:text-ink">Map data: DataMeet, CC BY 4.0</a><a href="https://www.cisa.gov/known-exploited-vulnerabilities-catalog" target="_blank" rel="noreferrer" className="hover:text-ink">Vulnerability data: CISA, CC0 1.0</a></div>
        </div>
      </footer>
    </div>
  )
}
