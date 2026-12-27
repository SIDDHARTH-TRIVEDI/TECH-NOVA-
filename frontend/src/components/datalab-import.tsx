import { ExternalLink } from 'lucide-react'
import type { Dataset, ImportReport } from '../lib/datalab'
import { formatTime, words } from '../lib/format'
import { Table } from './charts'
import { Tile } from './datalab'
import { Badge, Card, Facts, Note } from './ui'

/** What happened to every row of an imported file. */
export function ImportSummary({ report, source }: { report: ImportReport; source?: Dataset['source'] }) {
  return (
    <div className="grid gap-4">
      <div className="card grid grid-cols-2 overflow-hidden sm:grid-cols-3 lg:grid-cols-6"><Tile label="Rows read" value={report.rows} /><Tile label="Valid" value={report.valid} color="text-signal" /><Tile label="With missing values" value={report.missing} color={report.missing ? 'text-medium' : undefined} /><Tile label="Invalid" value={report.invalid} color={report.invalid ? 'text-critical' : undefined} /><Tile label="Duplicates" value={report.duplicates} color={report.duplicates ? 'text-medium' : undefined} /><Tile label="Normal traffic, not imported" value={report.normal} /></div>
      {source && <Card title="Source"><Facts items={[['Name', source.name], ['Link', source.url ? <a key="u" href={source.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-cyan hover:underline">{source.url}<ExternalLink size={13} aria-hidden /></a> : undefined], ['Licence or terms', source.licence], ['Retrieved', formatTime(source.retrieved_at)]]} />
        {report.stored_rows !== undefined && <p className="mt-4 text-sm text-muted">{report.stored_rows.toLocaleString('en-IN')} rows are stored, and {report.incidents} incident record{report.incidents === 1 ? ' was' : 's were'} made from them.</p>}</Card>}
      {report.notes.map((n) => <Note key={n}>{n}</Note>)}
      {report.problems.length > 0 && <Card title="Rows that were left out" description={`${report.problems.length === 100 ? 'The first 100' : 'All of them'}, with the reason`}><div className="max-h-80 overflow-y-auto"><Table numeric={false} head={['Row', 'Result', 'Reason']} rows={report.problems.map((p) => [<span key="r" className="font-mono text-[13px]">{p.row}</span>, <Badge key="b" tone={p.outcome === 'invalid' ? 'critical' : 'medium'}>{words(p.outcome)}</Badge>, p.problems.join('. ')])} /></div></Card>}
      {report.unused_columns.length > 0 && <Note>Kept but not used, because the importer does not know what they mean: {report.unused_columns.slice(0, 14).join(', ')}{report.unused_columns.length > 14 && ` and ${report.unused_columns.length - 14} more`}.</Note>}
    </div>
  )
}
