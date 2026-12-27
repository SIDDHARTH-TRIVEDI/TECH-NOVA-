import { Building2, Clapperboard, Database, Lock, Presentation, UserX, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useToast, When } from '../../components/bits'
import { DataLabelBadge } from '../../components/datalab'
import { Button, Card, ErrorNote, LinkButton, Loaded, Note, PageHeader } from '../../components/ui'
import { change, useAction, useApi } from '../../lib/api'
import type { Dataset, LabOverview } from '../../lib/datalab'
import { count } from '../../lib/format'

const ICONS: Record<string, LucideIcon> = { phishing: Building2, breach: Database, ransomware: Lock, insider: UserX }

export function Scenarios() {
  const navigate = useNavigate()
  const toast = useToast()
  const request = useApi<LabOverview>('/data-lab')
  const [making, setMaking] = useState<string>()
  const { error, run, busy } = useAction()
  const create = (key: string) => void run(async () => {
    setMaking(key)
    try {
      const dataset = await change<Dataset>('POST', `/data-lab/scenarios/${key}`)
      toast(`${dataset.name} is ready`)
      await navigate(`/app/data-lab/datasets/${dataset.id}`)
    } finally { setMaking(undefined) }
  })
  return (
    <>
      <PageHeader title="Demo Scenarios" crumbs={[['Data Lab', '/app/data-lab'], ['Scenarios']]} description="Each scenario is one connected case: organizations, reports, shared indicators, an investigation, evidence and response tasks. The seed is fixed, so it is the same every time."
        actions={<LinkButton to="/app/data-lab/judge" icon={Presentation}>Guided walkthrough</LinkButton>} />
      <ErrorNote error={error} className="mb-4" />
      <Loaded request={request}>{(data) => (
        <div className="grid gap-4 lg:grid-cols-2">{data.scenarios.map((s) => {
          const Icon = ICONS[s.key] ?? Clapperboard
          const made = data.datasets.filter((d) => d.scenario === s.key)
          return (
            <Card key={s.key}><div className="flex h-full flex-col">
              <div className="flex items-start gap-4"><span className="grid size-12 shrink-0 place-items-center rounded-xl border border-signal/40 bg-signal/10 text-signal"><Icon size={22} aria-hidden /></span>
                <div className="min-w-0"><p className="font-mono text-[13px] text-faint">Scenario {s.letter}, about {s.minutes} minutes to show</p><h2 className="text-lg font-semibold">{s.title}</h2><p className="mt-1 text-sm leading-relaxed text-muted">{s.about}</p></div></div>
              {made.length > 0 && <ul className="mt-5 grid gap-2">{made.slice(0, 3).map((d) => <li key={d.id}><Link to={`/app/data-lab/datasets/${d.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-line px-3 py-2 text-sm hover:border-line-strong"><span className="font-mono text-[13px]">{d.reference}</span><DataLabelBadge value={d.label} /><span className="text-muted">{count(d.counts.incidents, 'incident')}, {count(d.counts.evidence, 'file')}</span><When at={d.created_at} className="ml-auto text-[13px]" /></Link></li>)}</ul>}
              <div className="mt-auto pt-5"><Button variant={made.length ? 'secondary' : 'primary'} icon={Clapperboard} busy={making === s.key} disabled={busy} onClick={() => create(s.key)}>{making === s.key ? 'Creating the case…' : made.length ? 'Create another copy' : 'Create this scenario'}</Button></div>
            </div></Card>
          )
        })}</div>
      )}</Loaded>
      <Note className="mt-5">Nothing is attacked, encrypted or sent. The scenarios are written records, and every address in them is reserved for documentation.</Note>
    </>
  )
}
