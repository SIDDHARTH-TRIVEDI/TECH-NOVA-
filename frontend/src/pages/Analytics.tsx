import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CategorySeverityChart, CountChart, Table, TrendChart, type CategorySeverity } from '../components/charts'
import { Badge, Card, Empty, Loaded, PageHeader, Select } from '../components/ui'
import { useApi } from '../lib/api'
import { INDICATORS, ORG_KINDS, STATUSES } from '../lib/format'
import type { Count, Progress, TrendPoint } from '../lib/types'

interface Data {
  days: number; total: number; previous: number; resolved: number; median_resolution_hours: number | null; tasks: Progress; trend: TrendPoint[]; category_severity: CategorySeverity[]
  states: Count[]; sectors: Count[]; statuses: Count[]; indicators: { type: string; value: string; count: number }[]
}

export function Analytics() {
  const [days, setDays] = useState('30')
  const request = useApi<Data>(`/analytics?days=${days}`)
  return (
    <>
      <PageHeader title="Analytics" crumbs={[['Analytics']]} description="Counted from the incidents you can see. Every chart can also be read as a table."
        actions={<Select label="Period" className="w-44" value={days} onChange={(e) => setDays(e.target.value)} options={{ '7': 'Last 7 days', '30': 'Last 30 days', '90': 'Last 90 days', '365': 'Last year' }} />} />
      <Loaded request={request} rows={6}>{(data) => {
        const difference = data.total - data.previous
        const facts: [string, string, string][] = [
          ['Incidents', String(data.total), difference === 0 ? 'Same as the period before' : `${Math.abs(difference)} ${difference > 0 ? 'more' : 'fewer'} than the period before`],
          ['Resolved or closed', String(data.resolved), data.total ? `${Math.round((100 * data.resolved) / data.total)}% of incidents` : 'No incidents'],
          ['Median time to resolve', data.median_resolution_hours === null ? '—' : data.median_resolution_hours < 48 ? `${data.median_resolution_hours} h` : `${(data.median_resolution_hours / 24).toFixed(1)} days`, 'From report to resolved'],
          ['Response tasks finished', `${data.tasks.percent}%`, `${data.tasks.done} of ${data.tasks.total}`],
        ]
        return (
          <div className="grid gap-4 lg:grid-cols-6">
            <dl className="card grid grid-cols-2 lg:col-span-6 lg:grid-cols-4">{facts.map(([label, value, detail]) => <div key={label} className="px-5 py-4"><dt className="text-[13px] text-muted">{label}</dt><dd className="mt-1 text-[28px] leading-none font-semibold tracking-tight">{value}</dd><dd className="mt-1.5 text-[13px] text-faint">{detail}</dd></div>)}</dl>
            <TrendChart trend={data.trend} className="lg:col-span-6" />
            <CategorySeverityChart items={data.category_severity} className="lg:col-span-3" />
            <CountChart title="Most affected states" items={data.states} className="lg:col-span-3" />
            <CountChart title="Affected sectors" items={data.sectors} names={ORG_KINDS} className="lg:col-span-3" />
            <CountChart title="Current status" items={data.statuses} names={STATUSES} className="lg:col-span-3" />
            <Card title="Most repeated indicators" description="A repeated indicator suggests a connection, not a shared attacker" className="lg:col-span-6">
              {data.indicators.length ? <Table head={['Indicator', 'Type', 'Incidents']} numeric={false} rows={data.indicators.map((i) => [<Link key="v" to={`/app/incidents?q=${encodeURIComponent(i.value)}`} className="font-mono text-[13px] break-all hover:text-signal">{i.value}</Link>, <Badge key="t">{INDICATORS[i.type]}</Badge>, <span key="n" className="font-mono">{i.count}</span>])} /> : <Empty title="No indicators in this period" />}
            </Card>
          </div>
        )
      }}</Loaded>
    </>
  )
}
