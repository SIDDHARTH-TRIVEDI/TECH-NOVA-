import { ArrowRight, Check } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, cn, Dialog, Note } from '../components/ui'
import { change } from '../lib/api'
import { useAuth, useMe } from '../lib/auth'
import type { Me, Role } from '../lib/types'
import { navFor } from './nav'

const FIRST: Record<Role, { text: string; tasks: [string, string][] }> = {
  admin: { text: 'You see every incident and organization, and coordinate the response between them.', tasks: [['See the national picture', '/app/radar'], ['Open the active emergency room', '/app/emergency'], ['Check the audit log', '/app/audit']] },
  police: { text: 'You run investigations, collect evidence and pass custody to forensic experts.', tasks: [['Open an investigation', '/app/investigations'], ['See why incidents are connected', '/app/graph'], ['Read a chain of custody', '/app/custody']] },
  forensic: { text: 'You examine evidence in investigations assigned to you, and sign forensic reports.', tasks: [['Review evidence', '/app/evidence'], ['See your investigations', '/app/investigations'], ['Try the tamper detection lab', '/app/integrity-lab']] },
  org_officer: { text: 'You report incidents for your organization and use intelligence shared by others.', tasks: [['Report an incident', '/app/incidents?new=1'], ['Analyse a suspicious message', '/app/copilot'], ['Work on response tasks', '/app/response']] },
  legal: { text: 'You check evidence integrity, custody history and signed reports. Your access is read-only.', tasks: [['Review an investigation', '/app/investigations'], ['Check a chain of custody', '/app/custody'], ['See how tampering is detected', '/app/integrity-lab']] },
  analyst: { text: 'You study patterns, relationships and trends across incidents.', tasks: [['Explore the relationship graph', '/app/graph'], ['Read early warnings', '/app/early-warning'], ['Analyse a report', '/app/copilot']] },
}

export function Onboarding({ onClose }: { onClose: () => void }) {
  const me = useMe()
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const mine = FIRST[me.role]
  const finish = (to?: string) => {
    onClose()
    if (!me.onboarded) void change<Me>('POST', '/auth/onboarded').then(setUser, () => undefined)
    if (to) navigate(to)
  }
  const steps = [
    { title: `Welcome, ${me.name.split(' ').slice(0, me.name.startsWith('Dr.') ? 2 : 1).join(' ')}`, body: (
      <div className="grid gap-4 text-sm leading-relaxed text-muted"><p>You are signed in as <strong className="text-ink">{me.role_label}</strong> at {me.org}. {mine.text}</p>
        {me.is_demo && <Note tone="medium">This is a demonstration. Every organization, person and incident is fictional, and nothing here is connected to a government network.</Note>}</div>
    ) },
    { title: 'How work flows', body: (
      <ol className="grid gap-3 text-sm">{[['Detect', 'Incidents and suspicious messages are reported and scored.'], ['Connect', 'Shared indicators link reports from different organizations.'], ['Investigate', 'Evidence is encrypted, hashed and tracked at every handover.'], ['Defend', 'Teams share tasks, intelligence and early warnings.']].map(([name, text], i) => (
        <li key={name} className="flex gap-3"><span className="grid size-7 shrink-0 place-items-center rounded-lg bg-signal/10 font-mono text-xs text-signal">{i + 1}</span><span><strong className="block">{name}</strong><span className="text-muted">{text}</span></span></li>))}</ol>
    ) },
    { title: 'Good first steps', body: (
      <div className="grid gap-2">{mine.tasks.map(([label, to]) => (
        <button key={to} type="button" onClick={() => finish(to)} className="flex items-center justify-between rounded-lg border border-line-strong px-4 py-3 text-left text-sm font-medium transition-colors hover:border-signal/60 hover:bg-signal/5">{label}<ArrowRight size={16} className="text-signal" aria-hidden /></button>))}
        <p className="mt-2 text-[13px] text-faint">Your menu has {navFor(me.permissions).flatMap((g) => g.items).length} modules. Press Ctrl K to search from anywhere, and look for the question mark icons for help.</p></div>
    ) },
  ]
  const last = step === steps.length - 1
  return (
    <Dialog open onClose={() => finish()} title={steps[step].title}>
      <div className="min-h-52">{steps[step].body}</div>
      <div className="mt-6 flex items-center justify-between">
        <div className="flex gap-1.5" role="img" aria-label={`Step ${step + 1} of ${steps.length}`}>{steps.map((s, i) => <span key={s.title} className={cn('h-1.5 rounded-full transition-all', i === step ? 'w-6 bg-signal' : 'w-1.5 bg-line-strong')} />)}</div>
        <div className="flex gap-2">
          {step > 0 && <Button variant="ghost" onClick={() => setStep(step - 1)}>Back</Button>}
          {last ? <Button variant="primary" icon={Check} onClick={() => finish()}>Start working</Button> : <Button variant="primary" onClick={() => setStep(step + 1)}>Next</Button>}
        </div>
      </div>
    </Dialog>
  )
}
