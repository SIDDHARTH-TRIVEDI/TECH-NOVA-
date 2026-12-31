import { motion } from 'framer-motion'
import { Bell, ChevronDown, ChevronsLeft, ChevronsRight, CircleHelp, LogOut, Menu, Search, ShieldAlert, UserRound, X } from 'lucide-react'
import { Dialog as RadixDialog, DropdownMenu, Popover } from 'radix-ui'
import { Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { LogoMark, When } from '../components/bits'
import { WalletButton } from '../components/chain'
import { Button, cn, Empty, Loading, Tip } from '../components/ui'
import { change, useApi } from '../lib/api'
import { useAuth, useMe } from '../lib/auth'
import type { SystemInfo } from '../lib/types'
import { WalletProvider } from '../lib/wallet'
import { ErrorBoundary } from './ErrorBoundary'
import { navFor, neededFor } from './nav'
import { Onboarding } from './Onboarding'

function Sidebar({ small, onNavigate }: { small?: boolean; onNavigate?: () => void }) {
  const me = useMe()
  const [closed, setClosed] = useState<string[]>(() => JSON.parse(localStorage.getItem('sentinel.closed') ?? '[]') as string[])
  const toggle = (label: string) => {
    const next = closed.includes(label) ? closed.filter((l) => l !== label) : [...closed, label]
    setClosed(next)
    localStorage.setItem('sentinel.closed', JSON.stringify(next))
  }
  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-3">
      {navFor(me.permissions).map((group) => {
        const open = small || !closed.includes(group.label)
        return (
          <div key={group.label} className={cn('mb-3', small && 'border-b border-line pb-3 last:border-0')}>
            {!small && (
              <button type="button" onClick={() => toggle(group.label)} aria-expanded={open} className="flex w-full items-center justify-between rounded px-3 py-1.5 text-xs font-medium text-faint hover:text-muted">
                {group.label} <ChevronDown size={13} className={cn('transition-transform', !open && '-rotate-90')} aria-hidden />
              </button>
            )}
            {open && group.items.map(({ to, label, icon: Icon }) => {
              const link = (
                <NavLink key={to} to={to} end={to === '/app' || to === '/app/data-lab' || to === '/app/blockchain'} onClick={onNavigate} aria-label={small ? label : undefined}
                  className={({ isActive }) => cn('relative flex h-9 items-center gap-3 rounded-lg px-3 text-[13.5px] transition-colors', small && 'justify-center px-0',
                    isActive ? 'bg-signal/10 font-medium text-ink [&>svg]:text-signal' : 'text-muted hover:bg-raised hover:text-ink')}>
                  <Icon size={17} strokeWidth={1.8} aria-hidden /> {!small && <span className="truncate">{label}</span>}
                </NavLink>
              )
              return small ? <Tip key={to} text={label}>{link}</Tip> : link
            })}
          </div>
        )
      })}
    </nav>
  )
}

interface Result { kind: string; title: string; detail: string; link: string }
function SearchBox() {
  const me = useMe()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [asked, setAsked] = useState('')
  const [active, setActive] = useState(0)
  const { data, loading } = useApi<Result[]>(open && asked.length >= 2 ? `/search?q=${encodeURIComponent(asked)}` : null)

  useEffect(() => {
    const timer = setTimeout(() => { setAsked(text.trim()); setActive(0) }, 200)
    return () => clearTimeout(timer)
  }, [text])
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setOpen(true) }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  const needle = text.trim().toLowerCase()
  const pages: Result[] = navFor(me.permissions).flatMap((g) => g.items).filter((i) => !needle || i.label.toLowerCase().includes(needle)).slice(0, needle ? 4 : 8)
    .map((i) => ({ kind: 'Page', title: i.label, detail: i.about, link: i.to }))
  const results = [...(needle.length >= 2 ? (data ?? []) : []), ...pages]
  const go = (result?: Result) => {
    if (!result) return
    setOpen(false)
    setText('')
    navigate(result.link)
  }
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="flex h-9 min-w-0 items-center gap-2 rounded-lg border border-line-strong bg-surface px-3 text-sm text-faint hover:border-faint sm:w-72 lg:w-96">
        <Search size={15} className="shrink-0" aria-hidden /> <span className="hidden flex-1 truncate text-left sm:block">Search incidents, evidence, indicators</span>
        <kbd className="hidden rounded border border-line-strong px-1.5 font-mono text-[11px] lg:block">Ctrl K</kbd> <span className="sr-only sm:hidden">Search</span>
      </button>
      <RadixDialog.Root open={open} onOpenChange={setOpen}>
        <RadixDialog.Portal>
          <RadixDialog.Overlay className="fixed inset-0 z-[1200] bg-black/70" />
          <RadixDialog.Content aria-describedby="" className="fixed top-[12vh] left-1/2 z-[1201] w-[calc(100vw-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-2xl border border-line-strong bg-surface shadow-2xl">
            <RadixDialog.Title className="sr-only">Search</RadixDialog.Title>
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search size={17} className="text-faint" aria-hidden />
              <input autoFocus value={text} onChange={(e) => setText(e.target.value)} role="combobox" aria-expanded aria-controls="search-results" aria-activedescendant={results.length ? `result-${active}` : undefined} aria-label="Search"
                placeholder="A reference, title, domain, hash or page" maxLength={100} className="h-13 flex-1 bg-transparent text-[15px] outline-none"
                onKeyDown={(e) => {
                  if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)) }
                  if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
                  if (e.key === 'Enter') { e.preventDefault(); go(results[active]) }
                }} />
            </div>
            <div id="search-results" role="listbox" aria-label="Results" className="max-h-[55vh] overflow-y-auto p-2">
              {results.map((result, index) => (
                <button key={result.link + result.title} id={`result-${index}`} type="button" role="option" aria-selected={index === active} onMouseEnter={() => setActive(index)} onClick={() => go(result)}
                  className={cn('flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left', index === active && 'bg-raised')}>
                  <span className="w-24 shrink-0 text-xs text-faint">{result.kind}</span>
                  <span className="min-w-0"><span className="block truncate text-sm">{result.title}</span><span className="block truncate text-xs text-faint">{result.detail}</span></span>
                </button>
              ))}
              {!results.length && <p className="px-3 py-6 text-center text-sm text-muted">{loading ? 'Searching…' : 'Nothing found. Try a reference such as INC-0001, or part of a domain.'}</p>}
            </div>
          </RadixDialog.Content>
        </RadixDialog.Portal>
      </RadixDialog.Root>
    </>
  )
}

interface Notice { id: number; title: string; body: string; link: string; read: boolean; created_at: string }
function Notifications() {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const { data } = useApi<{ unread: number; items: Notice[] }>('/notifications', 30_000)
  const read = (id?: number) => void change('POST', `/notifications/read${id ? `?id=${id}` : ''}`).catch(() => undefined)
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger aria-label={`Notifications, ${data?.unread ?? 0} unread`} className="relative grid size-9 place-items-center rounded-lg text-muted hover:bg-raised hover:text-ink">
        <Bell size={18} aria-hidden />
        {!!data?.unread && <span className="absolute top-0.5 right-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-critical px-1 font-mono text-[10px] font-semibold text-[#2a0509]">{data.unread}</span>}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} className="z-[1100] w-[min(24rem,calc(100vw-2rem))] rounded-xl border border-line-strong bg-surface shadow-2xl">
          <div className="flex items-center justify-between border-b border-line px-4 py-3"><h2 className="text-sm font-semibold">Notifications</h2>
            {!!data?.unread && <button type="button" onClick={() => read()} className="text-[13px] text-cyan hover:underline">Mark all as read</button>}</div>
          <div className="max-h-96 overflow-y-auto">
            {data?.items.length ? data.items.map((item) => (
              <button key={item.id} type="button" onClick={() => { read(item.id); setOpen(false); if (item.link) navigate(item.link) }} className="flex w-full gap-3 border-b border-line px-4 py-3 text-left last:border-0 hover:bg-raised">
                <span className={cn('mt-1.5 size-2 shrink-0 rounded-full', item.read ? 'bg-line-strong' : 'bg-signal')} aria-label={item.read ? 'Read' : 'Unread'} />
                <span className="min-w-0"><span className="block text-sm">{item.title}</span><span className="line-clamp-2 text-[13px] text-muted">{item.body}</span><When at={item.created_at} className="text-xs" /></span>
              </button>
            )) : <Empty icon={Bell} title="No notifications">You will see new assignments, transfers and shared intelligence here.</Empty>}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function UserMenu({ onHelp }: { onHelp: () => void }) {
  const me = useMe()
  const { signOut } = useAuth()
  const navigate = useNavigate()
  const item = 'flex cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-muted outline-none data-highlighted:bg-raised data-highlighted:text-ink'
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="flex items-center gap-2.5 rounded-lg p-1 text-left hover:bg-raised">
        <span className="grid size-8 place-items-center rounded-lg bg-signal/15 font-mono text-xs font-semibold text-signal" aria-hidden>{me.name.replace('Dr. ', '').split(' ').map((n) => n[0]).join('').slice(0, 2)}</span>
        <span className="hidden max-w-48 xl:block"><span className="block truncate text-[13px] leading-tight font-medium">{me.name}</span><span className="block truncate text-xs text-faint">{me.role_label}</span></span>
        <span className="sr-only xl:hidden">Account</span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={8} className="z-[1100] w-64 rounded-xl border border-line-strong bg-surface p-1.5 shadow-2xl">
          <div className="border-b border-line px-3 pt-1.5 pb-3"><p className="text-sm font-medium">{me.name}</p><p className="text-[13px] text-muted">{me.role_label}</p><p className="text-[13px] text-faint">{me.org}</p></div>
          <DropdownMenu.Item className={cn(item, 'mt-1.5')} onSelect={() => navigate('/app/settings')}><UserRound size={16} aria-hidden />Account and settings</DropdownMenu.Item>
          <DropdownMenu.Item className={item} onSelect={onHelp}><CircleHelp size={16} aria-hidden />Show the introduction</DropdownMenu.Item>
          <DropdownMenu.Item className={item} onSelect={() => void signOut()}><LogOut size={16} aria-hidden />Sign out</DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export function Shell() {
  const me = useMe()
  const { pathname } = useLocation()
  const [small, setSmall] = useState(() => localStorage.getItem('sentinel.small') === '1')
  const [drawer, setDrawer] = useState(false)
  const [guide, setGuide] = useState(!me.onboarded)
  const { data: system } = useApi<SystemInfo>('/settings')
  const need = neededFor(pathname)
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  return (
    <WalletProvider>
    <div className="flex min-h-dvh">
      <a href="#content" className="sr-only z-[1500] rounded-lg bg-signal px-4 py-2 text-[#04150f] focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to content</a>
      <aside className={cn('sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-line bg-surface/60 transition-[width] duration-200 lg:flex', small ? 'w-[68px]' : 'w-64')}>
        <Link to="/app" aria-label="SENTINEL CORE overview" className={cn('flex h-15 items-center gap-2.5 border-b border-line px-5', small && 'justify-center px-0')}>
          <LogoMark size={28} /> {!small && <span className="text-[13px] font-semibold tracking-[0.14em]">SENTINEL <span className="text-signal">CORE</span></span>}
        </Link>
        <Sidebar small={small} />
        <button type="button" onClick={() => { setSmall(!small); localStorage.setItem('sentinel.small', small ? '0' : '1') }} className="flex h-11 items-center justify-center gap-2 border-t border-line text-[13px] text-faint hover:text-ink">
          {small ? <ChevronsRight size={16} aria-label="Expand menu" /> : <><ChevronsLeft size={16} aria-hidden /> Collapse menu</>}
        </button>
      </aside>

      <RadixDialog.Root open={drawer} onOpenChange={setDrawer}>
        <RadixDialog.Portal>
          <RadixDialog.Overlay className="fixed inset-0 z-[1200] bg-black/70 lg:hidden" />
          <RadixDialog.Content aria-describedby="" className="fixed inset-y-0 left-0 z-[1201] flex w-72 max-w-[85vw] flex-col border-r border-line-strong bg-surface lg:hidden">
            <div className="flex h-15 items-center justify-between border-b border-line px-5"><RadixDialog.Title className="text-[13px] font-semibold tracking-[0.14em]">SENTINEL <span className="text-signal">CORE</span></RadixDialog.Title>
              <RadixDialog.Close aria-label="Close menu" className="grid size-9 place-items-center text-muted"><X size={18} aria-hidden /></RadixDialog.Close></div>
            <Sidebar onNavigate={() => setDrawer(false)} />
          </RadixDialog.Content>
        </RadixDialog.Portal>
      </RadixDialog.Root>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-[1000] flex h-15 items-center gap-2 border-b border-line bg-bg/90 px-4 backdrop-blur sm:gap-3 lg:px-7">
          <button type="button" onClick={() => setDrawer(true)} aria-label="Open menu" className="grid size-9 place-items-center rounded-lg text-muted hover:bg-raised lg:hidden"><Menu size={20} aria-hidden /></button>
          <SearchBox />
          <div className="ml-auto flex items-center gap-1 sm:gap-2">
            {system?.demo_mode && <Tip text="All organizations, people and incidents are fictional. This prototype is not connected to CERT-In, police, courts or any government network."><span tabIndex={0} className="hidden rounded-md border border-medium/40 bg-medium/10 px-2 py-1 font-mono text-[11px] text-medium md:block">DEMO DATA</span></Tip>}
            <WalletButton />
            <Notifications />
            <UserMenu onHelp={() => setGuide(true)} />
          </div>
        </header>
        {system?.demo_mode && <p className="border-b border-medium/20 bg-medium/5 px-4 py-1.5 text-center text-xs text-medium md:hidden">Demo data: everything here is fictional</p>}
        {system?.general.announcement && <p role="status" className="border-b border-cyan/20 bg-cyan/5 px-4 py-2 text-center text-[13px] text-cyan">{system.general.announcement}</p>}
        <main id="content" tabIndex={-1} className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-6 outline-none lg:px-7">
          <ErrorBoundary key={pathname}>
            <motion.div key={pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, ease: 'easeOut' }}>
              {need && !me.can(need)
                ? <Empty icon={ShieldAlert} title="Your role cannot open this page" action={<Link to="/app" className="text-cyan hover:underline">Go to your overview</Link>}>You are signed in as {me.role_label}. An administrator can change roles.</Empty>
                : <Suspense fallback={<Loading rows={5} />}><Outlet /></Suspense>}
            </motion.div>
          </ErrorBoundary>
        </main>
      </div>
      {guide && <Onboarding onClose={() => setGuide(false)} />}
    </div>
    </WalletProvider>
  )
}

export function NotFound() {
  return <div className="grid min-h-[60vh] place-items-center"><Empty title="Page not found" action={<Link to="/app"><Button variant="primary" tabIndex={-1}>Go to the overview</Button></Link>}>The address may be mistyped, or the record was removed.</Empty></div>
}
