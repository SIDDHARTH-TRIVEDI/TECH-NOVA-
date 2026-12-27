import { Clapperboard, Download, FileInput, FilePlus2, ListChecks, Presentation, RotateCcw, WandSparkles, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CountChart, SeverityBar } from '../../components/charts'
import { DataLabelBadge, ExportDialog, QualityBadge, ResetDialog, Tile } from '../../components/datalab'
import { When } from '../../components/bits'
import { Badge, Card, cn, Empty, Facts, LinkButton, Loaded, Note, PageHeader } from '../../components/ui'
import { useApi } from '../../lib/api'
import { KINDS, totalsText, type LabOverview } from '../../lib/datalab'
import { CATEGORIES, count } from '../../lib/format'

function Action({ icon: Icon, title, text, to, onClick, disabled }: { icon: LucideIcon; title: string; text: string; to?: string; onClick?: () => void; disabled?: boolean }) {
  const inner = <><span className="grid size-9 shrink-0 place-items-center rounded-lg border border-line-strong bg-raised text-signal"><Icon size={17} aria-hidden /></span><span className="min-w-0"><span className="block text-sm font-medium">{title}</span><span className="mt-0.5 block text-[13px] leading-snug text-muted">{text}</span></span></>
  const style = 'flex items-start gap-3 rounded-xl border border-line bg-surface p-4 text-left transition-colors hover:border-line-strong hover:bg-raised'
  return to ? <Link to={to} className={style}>{inner}</Link> : <button type="button" onClick={onClick} disabled={disabled} className={cn(style, disabled && 'opacity-50')}>{inner}</button>
}

export function DataLab() {
  const request = useApi<LabOverview>('/data-lab')
  const [dialog, setDialog] = useState<'export' | 'reset'>()
  return (
    <>
      <PageHeader title="SENTINEL DATA LAB" crumbs={[['Data Lab']]} description="Practice data for this platform. Everything made here becomes a normal record with a clear label, and can be removed again without touching anything else."
        badges={<><Badge tone="medium" className="font-mono text-[10px] tracking-wide">DEMO ENVIRONMENT</Badge><Badge>Defensive research and training only</Badge></>} />
      <Loaded request={request} rows={6}>{(data) => {
        const t = data.totals
        return (
          <div className="grid gap-4">
            <div className="card grid grid-cols-2 overflow-hidden sm:grid-cols-4">
              <Tile label="Generated organizations" value={t.organizations} /><Tile label="Generated incidents" value={t.incidents} /><Tile label="Threat indicators" value={t.indicators} /><Tile label="Evidence files" value={t.evidence} />
              <Tile label="Investigations" value={t.investigations} /><Tile label="Custody events" value={t.custody_events} /><Tile label="Available datasets" value={t.datasets} /><Tile label="Completed test runs" value={t.test_runs} to="/app/data-lab/tests" />
            </div>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Action icon={WandSparkles} title="Generate New Dataset" text="Choose size, types and period" to="/app/data-lab/generate" />
              <Action icon={Clapperboard} title="Create Demo Scenario" text="Four complete cases" to="/app/data-lab/scenarios" />
              <Action icon={FileInput} title="Import Public Dataset" text="CSV or JSON, checked row by row" to="/app/data-lab/import" />
              <Action icon={FilePlus2} title="Generate Evidence Samples" text="Email, logs, documents and PDF" to="/app/data-lab/generate?tab=evidence" />
              <Action icon={ListChecks} title="Run Test Suite" text={data.last_run ? `Last run: ${totalsText(data.last_run.totals)}` : 'No run yet'} to="/app/data-lab/tests" />
              <Action icon={Download} title="Export Dataset" text="JSON, or CSV tables" onClick={() => setDialog('export')} disabled={!data.datasets.length} />
              <Action icon={RotateCcw} title="Reset Demo Environment" text={data.can_reset ? 'Delete the datasets you choose' : 'Only an administrator can do this'} onClick={() => setDialog('reset')} disabled={!data.can_reset || !data.datasets.length} />
              <Action icon={Presentation} title="Start Judge Mode" text="A guided demonstration in six minutes" to="/app/data-lab/judge" />
            </div>
            <Card title="Datasets" description="Newest first">
              {data.datasets.length ? (
                <div className="relative overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-[13px] text-faint">{['Dataset', 'Label', 'Kind', 'Incidents', 'Evidence', 'Quality', 'Made'].map((h) => <th key={h} scope="col" className="py-2.5 pr-4 font-medium">{h}</th>)}</tr></thead>
                  <tbody>{data.datasets.map((d) => (
                    <tr key={d.id} className="border-b border-line last:border-0"><td className="max-w-80 py-3 pr-4"><Link to={`/app/data-lab/datasets/${d.id}`} className="block truncate font-medium hover:text-signal">{d.name}</Link><span className="font-mono text-xs text-faint">{d.reference}{d.seed !== null && `, seed ${d.seed}`}</span></td>
                      <td className="pr-4"><DataLabelBadge value={d.label} /></td><td className="pr-4 whitespace-nowrap text-muted">{KINDS[d.kind]}</td><td className="pr-4 font-mono">{d.counts.incidents}</td><td className="pr-4 font-mono">{d.counts.evidence}</td><td className="pr-4"><QualityBadge quality={d.quality} /></td><td className="whitespace-nowrap"><When at={d.created_at} /></td></tr>))}</tbody></table></div>
              ) : <Empty title="No dataset yet" action={<LinkButton to="/app/data-lab/scenarios" variant="primary" icon={Clapperboard}>Create a demo scenario</LinkButton>}>A scenario is the quickest start. It takes a few seconds.</Empty>}
            </Card>
            {data.datasets.length > 0 && <div className="grid gap-4 lg:grid-cols-2"><CountChart title="Incidents by type" description="All datasets together" items={data.distribution.categories} names={CATEGORIES} /><Card title="Incidents by severity" description={count(t.incidents, 'incident')}><SeverityBar items={data.distribution.severities} /></Card></div>}
            <Card title="This environment"><Facts className="sm:grid-cols-3" items={[['Database', data.environment.database === 'postgresql' ? 'PostgreSQL, the same one the platform uses' : 'SQLite, the same one the platform uses'], ['Ledger', <>{data.environment.ledger} <Badge tone={data.environment.ledger_online ? 'signal' : 'critical'} className="ml-1">{data.environment.ledger_online ? 'Online' : 'Offline'}</Badge></>], ['Analysis engine', data.environment.ai]]} /><Note className="mt-5">{data.staff}</Note></Card>
            <ExportDialog open={dialog === 'export'} onClose={() => setDialog(undefined)} datasets={data.datasets} />
            <ResetDialog open={dialog === 'reset'} onClose={() => setDialog(undefined)} datasets={data.datasets} />
          </div>
        )
      }}</Loaded>
    </>
  )
}
