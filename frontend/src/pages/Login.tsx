import { ArrowLeft, ArrowRight, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { HashStrip, Logo } from '../components/bits'
import { LatestVulnerabilities } from '../components/vulnerabilities'
import { Badge, Button, ErrorNote, Input, Note, Select } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useSite, type Site } from '../lib/site'
import type { Me } from '../lib/types'

interface Accounts { enabled: boolean; password?: string; accounts: { email: string; name: string; org: string; role: string; role_label: string; description: string }[] }

/** The first visit to an empty platform: the person who installed it creates their own account. */
function FirstSetup({ site }: { site: Site }) {
  const { setUser } = useAuth()
  const { busy, error, run } = useAction()
  const [mismatch, setMismatch] = useState('')
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const { repeat, ...values } = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>
    setMismatch(repeat === values.password ? '' : 'The passwords do not match')
    if (repeat === values.password) void run(async () => setUser(await change<Me>('POST', '/auth/setup', values)))
  }
  const field = (name: string) => error?.fields[name]
  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Set up your platform</h1>
      <p className="mt-1.5 text-sm text-muted">It is empty. Create the first administrator, who can then add organizations and people.</p>
      <form onSubmit={submit} className="mt-7 grid gap-4">
        <Input label="Your name" name="full_name" autoComplete="name" required minLength={2} maxLength={100} error={field('full_name')} />
        <Input label="Email" type="email" name="email" autoComplete="username" required maxLength={160} error={field('email')} />
        <Input label="Password" type="password" name="password" autoComplete="new-password" required minLength={12} maxLength={128} hint="At least 12 characters" error={field('password')} />
        <Input label="Password again" type="password" name="repeat" autoComplete="new-password" required maxLength={128} error={mismatch} />
        <Input label="Your organization" name="org_name" autoComplete="organization" required minLength={2} maxLength={100} error={field('org_name')} />
        <div className="grid grid-cols-2 gap-4"><Select label="State" name="state" defaultValue="Delhi" options={Object.fromEntries(site.states.map((s) => [s, s]))} /><Input label="City (optional)" name="city" maxLength={60} /></div>
        <ErrorNote error={error} />
        <Button type="submit" variant="primary" busy={busy} icon={ShieldCheck} className="mt-1 w-full">Create administrator</Button>
      </form>
      <p className="mt-6 text-[13px] text-faint">This page works only once. There is no email recovery, so keep the password safe.</p>
    </>
  )
}

export function Login() {
  const site = useSite()
  const { user, error: startError, signIn } = useAuth()
  const { data: demo } = useApi<Accounts>('/auth/demo-accounts')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [chosen, setChosen] = useState('')
  const { busy, error, run } = useAction()
  const from = (useLocation().state as { from?: string } | null)?.from
  if (user) return <Navigate to={from?.startsWith('/app') ? from : '/app'} replace />

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChosen('')
    void run(() => signIn(email, password))
  }
  const enter = (address: string) => {
    setChosen(address)
    void run(() => signIn(address, demo!.password!))
  }
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <div className="flex items-center justify-between"><Link to="/" aria-label="SENTINEL CORE home"><Logo small /></Link><Link to="/" className="flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft size={15} aria-hidden />Home</Link></div>
        <div className="mx-auto my-auto w-full max-w-sm py-12">
          {site?.setup_needed ? <FirstSetup site={site} /> : <>
          <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
          <p className="mt-1.5 text-sm text-muted">Your role decides what you can see and do.</p>
          <form onSubmit={submit} className="mt-7 grid gap-4">
            <Input label="Email" type="email" name="email" autoComplete="username" required maxLength={160} value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input label="Password" type="password" name="password" autoComplete="current-password" required maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} />
            <ErrorNote error={error ?? startError} />
            <Button type="submit" variant="primary" busy={busy && !chosen} icon={LockKeyhole} className="mt-1 w-full">Sign in</Button>
          </form>
          <p className="mt-6 text-[13px] text-faint">Accounts are created by an administrator. Sign-ins are recorded in the audit log.</p>
          </>}
        </div>
        {demo?.enabled && <HashStrip hash="2f8ac1d94e07b36358e1fa02c97d14b6a5903ce87f1246d0be3589a7c4f0612d" height={22} className="opacity-50" />}
      </main>
      <aside className="grid-lines border-line bg-surface/50 px-6 py-10 max-lg:border-t sm:px-12 lg:flex lg:flex-col lg:justify-center lg:border-l">
        {demo?.enabled && (
          <div className="mx-auto w-full max-w-2xl">
            <div className="flex items-center gap-3"><h2 className="text-xl font-semibold tracking-tight">Explore with a demo account</h2><Badge tone="medium" className="font-mono text-[10px]">DEMO</Badge></div>
            <p className="mt-1.5 text-sm text-muted">Choose a role to sign in directly. The people and organizations are fictional.</p>
            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              {demo.accounts.map((account) => (
                <button key={account.email} type="button" disabled={busy} onClick={() => enter(account.email)} className="group card flex flex-col p-4 text-left transition-colors hover:border-signal/60 disabled:opacity-60">
                  <span className="flex items-start justify-between gap-2 font-medium">{account.role_label}<ArrowRight size={16} className={busy && chosen === account.email ? 'animate-pulse text-signal' : 'mt-0.5 shrink-0 text-faint transition-transform group-hover:translate-x-0.5 group-hover:text-signal'} aria-hidden /></span>
                  <span className="mt-1.5 flex-1 text-[13px] leading-relaxed text-muted">{account.description}</span>
                  <span className="mt-3 border-t border-line pt-2.5 text-xs text-faint">{account.name}, {account.org}<span className="block font-mono text-[11px]">{account.email}</span></span>
                </button>
              ))}
            </div>
            <Note className="mt-5" tone="medium">All demo accounts use the password <code className="font-mono text-ink">{demo.password}</code>. Turn demo mode off before using real data.</Note>
          </div>
        )}
        {demo && !demo.enabled && <div className="mx-auto w-full max-w-lg"><LatestVulnerabilities /></div>}
      </aside>
    </div>
  )
}
