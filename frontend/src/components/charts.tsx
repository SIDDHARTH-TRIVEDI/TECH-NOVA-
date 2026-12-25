import { ChartColumn, Table2 } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CATEGORIES, formatDate, SEVERITIES, SEVERITY_COLOR, words } from '../lib/format'
import type { Count, TrendPoint } from '../lib/types'
import { Card, cn, Empty } from './ui'

const AXIS = { stroke: '#30415e', tick: { fill: '#7a8da7', fontSize: 12 }, tickLine: false } as const
const TOOLTIP = {
  contentStyle: { background: '#111b2d', border: '1px solid #30415e', borderRadius: 8, fontSize: 13 }, labelStyle: { color: '#9cadc3' }, itemStyle: { color: '#e8eef7' },
  cursor: { fill: 'rgb(255 255 255 / 0.04)', stroke: '#30415e' },
} as const
const BLUE = '#338ced'

export function Table({ head, rows, caption, numeric = true }: { head: ReactNode[]; rows: ReactNode[][]; caption?: string; numeric?: boolean }) {
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-left text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead><tr>{head.map((cell, i) => <th key={i} scope="col" className={cn('border-b border-line-strong px-2 py-2 text-[13px] font-medium whitespace-nowrap text-muted first:pl-0', numeric && i > 0 && 'text-right')}>{cell}</th>)}</tr></thead>
        <tbody>{rows.map((row, i) => <tr key={i} className="border-b border-line last:border-0">{row.map((cell, j) => <td key={j} className={cn('px-2 py-2 first:pl-0', numeric && j > 0 && 'text-right font-mono text-[13px]')}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

/** A chart that can also be read as a table. */
export function ChartCard({ title, description, head, rows, legend, className, children }: { title: string; description?: string; head: string[]; rows: ReactNode[][]; legend?: [string, string][]; className?: string; children: ReactNode }) {
  const [table, setTable] = useState(false)
  const Icon = table ? ChartColumn : Table2
  return (
    <Card title={title} description={description} className={className}
      action={rows.length > 0 && <button type="button" onClick={() => setTable(!table)} aria-label={table ? `Show ${title} as a chart` : `Show ${title} as a table`} className="grid size-8 place-items-center rounded-lg text-faint hover:bg-raised hover:text-ink"><Icon size={16} aria-hidden /></button>}>
      {!rows.length ? <Empty title="Nothing to show yet">Data appears here once matching records exist.</Empty> : table ? <div className="max-h-72 overflow-y-auto"><Table head={head} rows={rows} caption={title} /></div> : (
        <>
          {legend && <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted">{legend.map(([label, color]) => <li key={label} className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: color }} aria-hidden />{label}</li>)}</ul>}
          {children}
        </>
      )}
    </Card>
  )
}

export function TrendChart({ trend, title = 'Incidents over time', className }: { trend: TrendPoint[]; title?: string; className?: string }) {
  const some = trend.some((p) => p.incidents)
  const data = trend.map((p) => ({ ...p, other: p.incidents - p.critical }))
  return (
    <ChartCard title={title} description={`Occurred per day, last ${trend.length} days`} className={className} legend={[['Critical', SEVERITY_COLOR.critical], ['Other severities', BLUE]]}
      head={['Day', 'Incidents', 'Critical']} rows={some ? trend.filter((p) => p.incidents).reverse().map((p) => [formatDate(p.date), p.incidents, p.critical]) : []}>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={data} margin={{ top: 6, right: 0, left: -26, bottom: 0 }}>
          <CartesianGrid stroke="#1d2a41" vertical={false} />
          <XAxis dataKey="date" {...AXIS} minTickGap={36} tickFormatter={(v: string) => new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })} />
          <YAxis {...AXIS} allowDecimals={false} axisLine={false} />
          <Tooltip {...TOOLTIP} labelFormatter={(v) => formatDate(String(v))} />
          <Bar dataKey="critical" name="Critical" stackId="a" fill={SEVERITY_COLOR.critical} maxBarSize={18} isAnimationActive={false} />
          <Bar dataKey="other" name="Other severities" stackId="a" fill={BLUE} maxBarSize={18} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

/** Horizontal bars for one measure. One colour, because the labels already name each bar. */
export function CountChart({ title, description, items, names, unit = 'Incidents', className }: { title: string; description?: string; items: Count[]; names?: Record<string, string>; unit?: string; className?: string }) {
  const data = items.filter((i) => i.count > 0).sort((a, b) => b.count - a.count).map((i) => ({ ...i, name: names?.[i.key] ?? words(i.key) }))
  return (
    <ChartCard title={title} description={description} className={className} head={['Name', unit]} rows={data.map((i) => [i.name, i.count])}>
      <ResponsiveContainer width="100%" height={data.length * 34 + 8}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 30, left: 0, bottom: 0 }}>
          <XAxis type="number" hide allowDecimals={false} />
          <YAxis type="category" dataKey="name" width={128} {...AXIS} axisLine={false} tick={{ fill: '#9cadc3', fontSize: 13 }} />
          <Tooltip {...TOOLTIP} />
          <Bar dataKey="count" name={unit} fill={BLUE} barSize={12} isAnimationActive={false} radius={[0, 4, 4, 0]}><LabelList dataKey="count" position="right" fill="#e8eef7" fontSize={12} /></Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

/** One bar split by severity. */
export function SeverityBar({ items }: { items: Count[] }) {
  const total = items.reduce((sum, i) => sum + i.count, 0)
  if (!total) return <Empty title="No incidents yet" />
  return (
    <div>
      <div className="flex h-3.5 gap-0.5 overflow-hidden rounded" aria-hidden>{items.filter((i) => i.count).map((i) => <span key={i.key} title={`${words(i.key)}: ${i.count}`} style={{ flexGrow: i.count, background: SEVERITY_COLOR[i.key as keyof typeof SEVERITY_COLOR] }} />)}</div>
      <ul className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2.5 text-sm">{items.map((i) => (
        <li key={i.key} className="flex items-center gap-2"><span className="size-2.5 rounded-sm" style={{ background: SEVERITY_COLOR[i.key as keyof typeof SEVERITY_COLOR] }} aria-hidden /><span className="text-muted">{words(i.key)}</span><span className="ml-auto font-mono">{i.count}</span></li>))}
      </ul>
    </div>
  )
}

export type CategorySeverity = { key: string } & Record<(typeof SEVERITIES)[number], number>
export function CategorySeverityChart({ items, className }: { items: CategorySeverity[]; className?: string }) {
  const data = items.map((i) => ({ ...i, name: CATEGORIES[i.key] }))
  const order = [...SEVERITIES].reverse()
  return (
    <ChartCard title="Severity by attack type" className={className} legend={order.map((s) => [words(s), SEVERITY_COLOR[s]])} head={['Attack type', ...order.map(words)]} rows={data.map((i) => [i.name, ...order.map((s) => i[s])])}>
      <ResponsiveContainer width="100%" height={data.length * 36 + 30}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#1d2a41" horizontal={false} />
          <XAxis type="number" {...AXIS} axisLine={false} allowDecimals={false} />
          <YAxis type="category" dataKey="name" width={128} {...AXIS} axisLine={false} tick={{ fill: '#9cadc3', fontSize: 13 }} />
          <Tooltip {...TOOLTIP} />
          {order.map((s) => <Bar key={s} dataKey={s} name={words(s)} stackId="a" fill={SEVERITY_COLOR[s]} barSize={14} isAnimationActive={false} stroke="#0b1220" strokeWidth={2} />)}
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}
