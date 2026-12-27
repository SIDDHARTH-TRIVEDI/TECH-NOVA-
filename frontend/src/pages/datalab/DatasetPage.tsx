import { Download, Network, Presentation, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Category, IntegrityBadge, SeverityBadge, StatusBadge, useToast } from '../../components/bits'
import { Table } from '../../components/charts'
import { DataLabelBadge, ExportDialog, QualityBadge, QualityRules, ResetDialog, Risk, Tile } from '../../components/datalab'
import { AnalysisPanel, CustodyPanel, IndicatorTable, TamperPanel } from '../../components/datalab-case'
import { ImportSummary } from '../../components/datalab-import'
import { Badge, Button, Card, Empty, ErrorNote, Facts, LinkButton, Loaded, Note, PageHeader, Tabs } from '../../components/ui'
import { change, useAction, useApi } from '../../lib/api'
import { useMe } from '../../lib/auth'
import { KINDS, LABELS, type DatasetDetail, type LabOrg } from '../../lib/datalab'
import { formatSize, formatTime, ORG_KINDS, words } from '../../lib/format'

const th = (labels: string[]) => <thead><tr className="border-b border-line text-[13px] text-faint">{labels.map((l) => <th key={l} scope="col" className="py-2.5 pr-4 font-medium">{l}</th>)}</tr></thead>
const row = 'border-b border-line align-top last:border-0'

function Story({ data }: { data: DatasetDetail }) {
  return (
    <div className="grid gap-4">
      <Card title="What happens in this case" action={data.incidents[0] && <LinkButton size="sm" icon={Network} to={`/app/graph?focus=${data.incidents[0].id}`}>See the connections</LinkButton>}><ol className="grid gap-3">{data.options.story?.map((line, i) => <li key={line} className="flex gap-3 text-sm leading-relaxed"><span className="font-mono text-signal">{i + 1}</span>{line}</li>)}</ol></Card>
      {data.options.analysis && <Card title="Analyse the message" description="Uses the Intelligence Copilot of this platform"><AnalysisPanel datasetId={data.id} input={data.options.analysis} /></Card>}
    </div>
  )
}

function Orgs({ items }: { items: LabOrg[] }) {
  return <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{items.map((o) => (
    <Card key={o.id} title={o.name}><Facts className="sm:grid-cols-1" items={[['Type', ORG_KINDS[o.kind]], ['Invented place', [o.city, o.state].filter(Boolean).join(', ')], ['Department', o.department], ['Security contact', o.contact_role], ['Risk profile', o.risk_level && <span key="r">{words(o.risk_level)}{o.risk_factors?.length ? <span className="block text-[13px] text-muted">{o.risk_factors.join('. ')}</span> : null}</span>], ['Created', formatTime(o.created_at)], ['Record ID', <span key="i" className="font-mono text-xs">{o.id}</span>]]} /></Card>))}</div>
}

function Incidents({ data }: { data: DatasetDetail }) {
  return (
    <Card><div className="relative overflow-x-auto"><table className="w-full text-left text-sm">{th(['Incident', 'Type', 'Severity', 'Status', 'Risk', 'Detected and reported', 'Assigned to'])}<tbody>{data.incidents.map((i) => (
      <tr key={i.id} className={row}><td className="max-w-96 min-w-64 py-3 pr-4"><Link to={`/app/incidents/${i.id}`} className="font-medium hover:text-signal">{i.title}</Link><span className="block text-[13px] text-faint"><span className="font-mono">{i.reference}</span>, {i.organization}</span></td><td className="py-3 pr-4"><Category value={i.category} /></td>
        <td className="py-3 pr-4"><SeverityBadge value={i.severity} /></td><td className="py-3 pr-4"><StatusBadge value={i.status} /></td><td className="py-3 pr-4"><Risk value={i.risk} /></td><td className="py-3 pr-4 text-[13px] whitespace-nowrap text-muted">{formatTime(i.detected_at)}<br />{formatTime(i.reported_at)}</td><td className="py-3 text-muted">{i.assigned_to ?? 'Nobody yet'}</td></tr>))}</tbody></table></div>
      <Note className="mt-4">Risk = severity + indicators + possibly related incidents, minus progress. Select a score to see its parts. It orders work and is not a probability.</Note></Card>
  )
}

function EvidenceList({ data }: { data: DatasetDetail }) {
  if (!data.sees_evidence) return <div className="card"><Empty title="Your role cannot open evidence">This dataset has {data.counts.evidence} evidence files. Police, forensic, legal and administrator roles can see them.</Empty></div>
  if (!data.evidence.length) return <div className="card"><Empty title="No evidence files you can see">Evidence is visible to the members of its investigation.</Empty></div>
  return (
    <div className="grid gap-4"><Card title="Files"><div className="relative overflow-x-auto"><table className="w-full text-left text-sm">{th(['File', 'Size', 'Status', 'Held by', 'Collected'])}<tbody>{data.evidence.map((e) => <tr key={e.id} className={row}><td className="py-3 pr-4"><Link to={`/app/evidence/${e.id}`} className="font-medium hover:text-signal">{e.filename}</Link><span className="block font-mono text-xs text-faint">{e.reference}</span></td><td className="py-3 pr-4 whitespace-nowrap text-muted">{formatSize(e.size)}</td><td className="py-3 pr-4"><IntegrityBadge value={e.status} /></td><td className="py-3 pr-4 text-muted">{e.custodian}</td><td className="py-3 whitespace-nowrap text-muted">{formatTime(e.collected_at)}</td></tr>)}</tbody></table></div></Card>
      <Card title="Tamper test" description="Original hash, a changed copy, its new hash, and the comparison"><TamperPanel datasetId={data.id} files={data.evidence} /></Card>
      <Card title="Custody and ledger" description="Checked now, and again every ten seconds"><CustodyPanel datasetId={data.id} /></Card></div>
  )
}

function Rows({ id }: { id: string }) {
  const request = useApi<{ row: number; data: Record<string, string>; mapped: Record<string, string> }[]>(`/data-lab/datasets/${id}/records`)
  return <Loaded request={request}>{(rows) => { const columns = Object.keys(rows[0]?.data ?? {}).slice(0, 8); return rows.length ? <Card title="Stored rows" description={`The first ${rows.length}, exactly as they were read${Object.keys(rows[0].data).length > 8 ? '. Eight columns are shown, and all are in the export' : ''}`}><Table numeric={false} head={['Row', ...columns]} rows={rows.map((r) => [r.row, ...columns.map((c) => <span key={c} className="block max-w-64 truncate font-mono text-xs">{r.data[c]}</span>)])} /></Card> : null }}</Loaded>
}

export function DatasetPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const [dialog, setDialog] = useState<'export' | 'reset'>()
  const request = useApi<DatasetDetail>(`/data-lab/datasets/${id}`)
  const check = useAction()
  return (
    <Loaded request={request} rows={6}>{(data) => {
      const c = data.counts
      const list = [{ ...data, quality: null }]
      return (
        <>
          <PageHeader title={data.name} crumbs={[['Data Lab', '/app/data-lab'], [data.reference]]} badges={<><DataLabelBadge value={data.label} /><Badge>{KINDS[data.kind]}</Badge>{data.seed !== null && <Badge className="font-mono">Seed {data.seed}</Badge>}<QualityBadge quality={data.quality} /></>} description={LABELS[data.label].about}
            actions={<>{data.scenario === 'phishing' && <LinkButton to={`/app/data-lab/judge?dataset=${data.id}`} icon={Presentation}>Walk through it</LinkButton>}<Button icon={Download} onClick={() => setDialog('export')}>Export</Button>{data.can_reset && <Button variant="danger" icon={Trash2} onClick={() => setDialog('reset')}>Delete</Button>}</>} />
          <div className="card mb-5 grid grid-cols-2 overflow-hidden sm:grid-cols-3 lg:grid-cols-6"><Tile label="Organizations" value={c.organizations} /><Tile label="Incidents" value={c.incidents} /><Tile label="Indicators" value={c.indicators} /><Tile label="Investigations" value={c.investigations} /><Tile label="Evidence files" value={c.evidence} />{c.records ? <Tile label="Stored rows" value={c.records} /> : <Tile label="Custody events" value={c.custody_events} />}</div>
          {data.blockers.length > 0 && me.can('datalab.reset') && <Note tone="medium" className="mb-4">This dataset cannot be deleted yet: {data.blockers.join('; ')}.</Note>}
          <Tabs value={params.get('tab') ?? undefined} onChange={(tab) => setParams({ tab }, { replace: true })} tabs={[
            ...(data.options.story ? [{ key: 'story', label: 'The case', content: <Story data={data} /> }] : []),
            ...(data.report ? [{ key: 'report', label: 'Import report', content: <div className="grid gap-4"><ImportSummary report={data.report} source={data.source} /><Rows id={data.id} /></div> }] : []),
            { key: 'incidents', label: 'Incidents', count: data.incidents.length, content: <Incidents data={data} /> },
            { key: 'organizations', label: 'Organizations', count: data.organizations.length, content: <Orgs items={data.organizations} /> },
            { key: 'indicators', label: 'Indicators', count: data.indicators.length, content: <Card><IndicatorTable items={data.indicators} /></Card> },
            ...(c.evidence ? [{ key: 'evidence', label: 'Evidence', count: c.evidence, content: <EvidenceList data={data} /> }] : []),
            ...(c.investigations ? [{ key: 'investigations', label: 'Investigations', count: c.investigations, content: data.investigations.length ? <div className="grid gap-3">{data.investigations.map((i) => <Card key={i.id}><div className="flex flex-wrap items-center gap-2"><span className="font-mono text-[13px] text-faint">{i.reference}</span><StatusBadge value={i.status} /><span className="text-[13px] text-muted">Led by {i.lead}</span></div><Link to={`/app/investigations/${i.id}`} className="mt-1.5 block font-medium hover:text-signal">{i.title}</Link><p className="mt-1 text-sm leading-relaxed text-muted">{i.summary}</p></Card>)}</div> : <div className="card"><Empty title="Not visible for you">Investigations are open to their members and to administrators.</Empty></div> }] : []),
            { key: 'quality', label: 'Data quality', content: <Card title="Quality rules" description={data.quality ? `Checked ${formatTime(data.quality.checked_at)}` : undefined} action={<Button size="sm" icon={RefreshCw} busy={check.busy} onClick={() => void check.run(async () => { await change('POST', `/data-lab/datasets/${data.id}/quality`); toast('All rules were checked again') })}>Check again</Button>}><ErrorNote error={check.error} className="mb-3" />{data.quality && <QualityRules quality={data.quality} />}</Card> },
          ]} />
          <ExportDialog open={dialog === 'export'} onClose={() => setDialog(undefined)} datasets={list} />
          <ResetDialog open={dialog === 'reset'} onClose={() => setDialog(undefined)} datasets={list} chosen={[data.id]} onDone={() => void navigate('/app/data-lab')} />
        </>
      )
    }}</Loaded>
  )
}
