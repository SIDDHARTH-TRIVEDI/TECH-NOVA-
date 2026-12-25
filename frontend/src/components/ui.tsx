// shadcn-style building blocks: Radix behaviour, Tailwind styling, one place to change the look.
import { cva, type VariantProps } from 'class-variance-authority'
import { clsx, type ClassValue } from 'clsx'
import { AlertTriangle, ChevronRight, CircleHelp, Inbox, LoaderCircle, X, type LucideIcon } from 'lucide-react'
import { Dialog as RadixDialog, Tabs as RadixTabs, Tooltip as RadixTooltip } from 'radix-ui'
import { useId, useState, type ComponentProps, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { twMerge } from 'tailwind-merge'
import { useAction, type ApiError } from '../lib/api'

export const cn = (...values: ClassValue[]) => twMerge(clsx(values))

export const buttonStyle = cva(
  'inline-flex items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-colors disabled:opacity-50 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        primary: 'bg-signal text-[#04150f] hover:bg-[#5cf0b8]',
        secondary: 'border border-line-strong bg-raised text-ink hover:border-faint hover:bg-[#18243a]',
        ghost: 'text-muted hover:bg-raised hover:text-ink',
        danger: 'border border-critical/50 bg-critical/10 text-critical hover:bg-critical/20',
      },
      size: { sm: 'h-8 px-3 text-[13px]', md: 'h-10 px-4 text-sm', lg: 'h-12 px-6 text-[15px]', icon: 'size-9' },
    },
    defaultVariants: { variant: 'secondary', size: 'md' },
  },
)
type ButtonProps = ComponentProps<'button'> & VariantProps<typeof buttonStyle> & { busy?: boolean; icon?: LucideIcon }

export function Button({ variant, size, busy, icon: Icon, className, children, disabled, type = 'button', ...props }: ButtonProps) {
  return (
    <button type={type} className={cn(buttonStyle({ variant, size }), className)} disabled={disabled || busy} aria-busy={busy} {...props}>
      {busy ? <LoaderCircle size={16} className="animate-spin" aria-hidden /> : Icon && <Icon size={16} aria-hidden />}
      {children}
    </button>
  )
}

export function LinkButton({ variant, size, icon: Icon, className, children, ...props }: ComponentProps<typeof Link> & VariantProps<typeof buttonStyle> & { icon?: LucideIcon }) {
  return (
    <Link className={cn(buttonStyle({ variant, size }), className)} {...props}>
      {Icon && <Icon size={16} aria-hidden />}
      {children as ReactNode}
    </Link>
  )
}

export function Card({ title, description, action, className, bodyClass, children, ...props }: Omit<ComponentProps<'section'>, 'title'> & { title?: ReactNode; description?: ReactNode; action?: ReactNode; bodyClass?: string }) {
  return (
    <section className={cn('card flex min-w-0 flex-col', className)} {...props}>
      {(title || action) && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pt-4">
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold">{title}</h2>
            {description && <p className="mt-0.5 text-[13px] text-muted">{description}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={cn('min-w-0 flex-1 p-5', !!title && 'pt-4', bodyClass)}>{children}</div>
    </section>
  )
}

const badge = cva('inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap', {
  variants: {
    tone: {
      neutral: 'border-line-strong bg-raised text-muted', signal: 'border-signal/35 bg-signal/10 text-signal', cyan: 'border-cyan/35 bg-cyan/10 text-cyan',
      critical: 'border-critical/40 bg-critical/10 text-critical', high: 'border-high/40 bg-high/10 text-high', medium: 'border-medium/40 bg-medium/10 text-medium', low: 'border-low/40 bg-low/10 text-low',
    },
  },
  defaultVariants: { tone: 'neutral' },
})
export type Tone = NonNullable<VariantProps<typeof badge>['tone']>
export function Badge({ tone, className, ...props }: ComponentProps<'span'> & { tone?: Tone }) {
  return <span className={cn(badge({ tone }), className)} {...props} />
}

interface FieldProps { label: ReactNode; hint?: ReactNode; error?: string; className?: string }
function FieldShell({ label, hint, error, id, className, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div className={cn('grid content-start gap-1.5', className)}>
      <label htmlFor={id} className="text-[13px] font-medium">{label}</label>
      {children}
      {error ? <p id={`${id}-note`} role="alert" className="text-[13px] text-critical">{error}</p> : hint && <p id={`${id}-note`} className="text-[13px] text-faint">{hint}</p>}
    </div>
  )
}
export function Input({ label, hint, error, className, ...props }: FieldProps & ComponentProps<'input'>) {
  const id = useId()
  return (
    <FieldShell {...{ label, hint, error, id, className }}>
      <input id={id} aria-describedby={hint || error ? `${id}-note` : undefined} aria-invalid={!!error} className={cn('field', error && 'border-critical')} {...props} />
    </FieldShell>
  )
}
export function TextArea({ label, hint, error, className, inputClass, ...props }: FieldProps & ComponentProps<'textarea'> & { inputClass?: string }) {
  const id = useId()
  return (
    <FieldShell {...{ label, hint, error, id, className }}>
      <textarea id={id} rows={4} aria-describedby={hint || error ? `${id}-note` : undefined} aria-invalid={!!error} className={cn('field min-h-20 leading-relaxed', error && 'border-critical', inputClass)} {...props} />
    </FieldShell>
  )
}
export function Select({ label, hint, error, className, options, children, ...props }: FieldProps & ComponentProps<'select'> & { options?: Record<string, string> }) {
  const id = useId()
  return (
    <FieldShell {...{ label, hint, error, id, className }}>
      <select id={id} aria-describedby={hint || error ? `${id}-note` : undefined} aria-invalid={!!error} className={cn('field h-[38px]', error && 'border-critical')} {...props}>
        {children}
        {options && Object.entries(options).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </FieldShell>
  )
}
export function Check({ label, hint, ...props }: { label: ReactNode; hint?: ReactNode } & ComponentProps<'input'>) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line px-3 py-2.5 text-sm transition-colors hover:border-line-strong has-checked:border-signal/50 has-checked:bg-signal/5 has-disabled:cursor-not-allowed has-disabled:opacity-60">
      <input type="checkbox" className="mt-0.5 size-4 accent-signal" {...props} />
      <span className="min-w-0"><span className="font-medium">{label}</span>{hint && <span className="mt-0.5 block text-[13px] text-muted">{hint}</span>}</span>
    </label>
  )
}

export function ErrorNote({ error, className }: { error?: ApiError | Error | string | null; className?: string }) {
  if (!error) return null
  return (
    <p role="alert" className={cn('flex items-start gap-2 rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm text-[#ffc2c8]', className)}>
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-critical" aria-hidden /> {typeof error === 'string' ? error : error.message}
    </p>
  )
}
export function Note({ tone = 'cyan', icon: Icon = CircleHelp, className, children }: { tone?: 'cyan' | 'medium' | 'signal' | 'critical'; icon?: LucideIcon; className?: string; children: ReactNode }) {
  const styles = { cyan: 'border-cyan/25 bg-cyan/5 [&>svg]:text-cyan', medium: 'border-medium/30 bg-medium/5 [&>svg]:text-medium', signal: 'border-signal/30 bg-signal/5 [&>svg]:text-signal', critical: 'border-critical/40 bg-critical/10 [&>svg]:text-critical' }
  return (
    <div className={cn('flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-[13px] leading-relaxed text-muted', styles[tone], className)}>
      <Icon size={16} className="mt-0.5 shrink-0" aria-hidden /> <div className="min-w-0">{children}</div>
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn('animate-pulse rounded-lg bg-raised', className)} />
}
export function Loading({ rows = 4, label = 'Loading' }: { rows?: number; label?: string }) {
  return <div role="status" className="grid gap-3"><span className="sr-only">{label}</span>{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-14" />)}</div>
}
export function Empty({ icon: Icon = Inbox, title, children, action }: { icon?: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="relative mb-4 grid size-16 place-items-center rounded-2xl border border-line-strong bg-raised text-faint">
        <Icon size={26} strokeWidth={1.5} aria-hidden />
        <span className="absolute -right-1 -bottom-1 size-3 rounded-full border-2 border-surface bg-signal/70" aria-hidden />
      </div>
      <h3 className="font-semibold">{title}</h3>
      {children && <p className="mt-1 max-w-md text-sm text-muted">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
/** Shows loading, error or content for a request. */
export function Loaded<T>({ request, children, rows }: { request: { data?: T; error?: ApiError; reload: () => void }; children: (data: T) => ReactNode; rows?: number }) {
  if (request.data !== undefined && !request.error) return children(request.data)
  if (request.error)
    return (
      <div className="card p-6">
        <ErrorNote error={request.error} />
        <Button className="mt-4" onClick={request.reload}>Try again</Button>
      </div>
    )
  return <Loading rows={rows} />
}

export function Tip({ text, children }: { text: ReactNode; children: ReactNode }) {
  return (
    <RadixTooltip.Root>
      <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
      <RadixTooltip.Portal>
        <RadixTooltip.Content sideOffset={6} collisionPadding={12} className="z-[1300] max-w-72 rounded-lg border border-line-strong bg-raised px-3 py-2 text-[13px] leading-snug text-ink shadow-card">{text}</RadixTooltip.Content>
      </RadixTooltip.Portal>
    </RadixTooltip.Root>
  )
}
export const TipProvider = RadixTooltip.Provider
export function Help({ children }: { children: ReactNode }) {
  return <Tip text={children}><button type="button" aria-label="Help" className="inline-grid size-5 place-items-center rounded-full align-middle text-faint hover:text-cyan"><CircleHelp size={14} aria-hidden /></button></Tip>
}

export function Dialog({ open, onClose, title, description, wide, children }: { open: boolean; onClose: () => void; title: string; description?: ReactNode; wide?: boolean; children: ReactNode }) {
  return (
    <RadixDialog.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-[1200] bg-black/70 backdrop-blur-[2px]" />
        <RadixDialog.Content aria-describedby={description ? undefined : ''} className={cn('fixed top-1/2 left-1/2 z-[1201] max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-line-strong bg-surface p-6 shadow-2xl', wide ? 'max-w-3xl' : 'max-w-lg')}>
          <RadixDialog.Title className="pr-8 text-lg font-semibold">{title}</RadixDialog.Title>
          {description && <RadixDialog.Description className="mt-1 text-sm text-muted">{description}</RadixDialog.Description>}
          <div className="mt-5">{children}</div>
          <RadixDialog.Close aria-label="Close" className="absolute top-4 right-4 grid size-8 place-items-center rounded-lg text-faint hover:bg-raised hover:text-ink"><X size={18} aria-hidden /></RadixDialog.Close>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  )
}

/** A dialog with a form. It closes itself when the action succeeds. */
export function FormDialog({ open, onClose, title, description, wide, submit, danger, onSubmit, children }: {
  open: boolean; onClose: () => void; title: string; description?: ReactNode; wide?: boolean; submit: string; danger?: boolean
  onSubmit: (data: FormData) => Promise<unknown>; children?: ReactNode
}) {
  const { busy, error, run, clear } = useAction()
  const close = () => { clear(); onClose() }
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const page = window.location.pathname
    // Closing often resets the address of this page, which would undo a move to the new record.
    void run(async () => { await onSubmit(data); if (window.location.pathname === page) onClose() })
  }
  return (
    <Dialog {...{ open, title, description, wide }} onClose={close}>
      <form onSubmit={send} className="grid gap-4">
        {children}
        <ErrorNote error={error} />
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={close}>Cancel</Button>
          <Button type="submit" variant={danger ? 'danger' : 'primary'} busy={busy}>{submit}</Button>
        </div>
      </form>
    </Dialog>
  )
}

export function Tabs({ tabs, value, onChange }: { tabs: { key: string; label: string; count?: number; content: ReactNode }[]; value?: string; onChange?: (key: string) => void }) {
  const [own, setOwn] = useState(tabs[0]?.key)
  const current = tabs.some((t) => t.key === value) ? value : own
  return (
    <RadixTabs.Root value={current} onValueChange={(key) => { setOwn(key); onChange?.(key) }}>
      <RadixTabs.List className="mb-5 flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map((tab) => (
          <RadixTabs.Trigger key={tab.key} value={tab.key} className="-mb-px flex shrink-0 items-center gap-2 border-b-2 border-transparent px-3 py-2.5 text-sm font-medium text-muted transition-colors hover:text-ink data-[state=active]:border-signal data-[state=active]:text-ink">
            {tab.label} {tab.count !== undefined && <span className="rounded bg-raised px-1.5 font-mono text-[11px] text-muted">{tab.count}</span>}
          </RadixTabs.Trigger>
        ))}
      </RadixTabs.List>
      {tabs.map((tab) => <RadixTabs.Content key={tab.key} value={tab.key} className="outline-none">{tab.content}</RadixTabs.Content>)}
    </RadixTabs.Root>
  )
}

export function PageHeader({ title, description, help, crumbs, badges, actions }: { title: ReactNode; description?: ReactNode; help?: ReactNode; crumbs?: [string, string?][]; badges?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6">
      <nav aria-label="Breadcrumb" className="mb-2">
        <ol className="flex flex-wrap items-center gap-1 text-[13px] text-faint">
          {([['Overview', '/app'], ...(crumbs ?? [])] as [string, string?][]).map(([label, to], index) => (
            <li key={label} className="flex items-center gap-1">
              {index > 0 && <ChevronRight size={13} aria-hidden />}
              {to ? <Link to={to} className="hover:text-ink">{label}</Link> : <span aria-current="page" className="text-muted">{label}</span>}
            </li>
          ))}
        </ol>
      </nav>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-3xl">
          <h1 className="flex flex-wrap items-center gap-x-2 text-2xl font-semibold tracking-tight text-balance">{title} {help && <Help>{help}</Help>}</h1>
          {badges && <div className="mt-2 flex flex-wrap gap-2">{badges}</div>}
          {description && <p className="mt-1.5 text-sm leading-relaxed text-muted">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  )
}

export function Meter({ percent, label, className }: { percent: number; label: string; className?: string }) {
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} className={cn('h-1.5 overflow-hidden rounded-full bg-line', className)}>
      <div className="h-full rounded-full bg-signal transition-[width] duration-500" style={{ width: `${percent}%` }} />
    </div>
  )
}

/** Facts as label and value pairs. */
export function Facts({ items, className }: { items: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={cn('grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2', className)}>
      {items.map(([label, value]) => <div key={label} className="min-w-0"><dt className="text-[13px] text-faint">{label}</dt><dd className="mt-0.5 break-words">{value ?? '—'}</dd></div>)}
    </dl>
  )
}
