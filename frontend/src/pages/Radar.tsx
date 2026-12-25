import { ArrowRight, Lock, X } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Category, CATEGORY_ICONS, OriginBadge, SeverityBadge, StatusBadge } from '../components/bits'
import { IndiaMap } from '../components/IndiaMap'
import { Button, Card, cn, Empty, Facts, LinkButton, Loaded, Note, PageHeader, Select } from '../components/ui'
import { query, useApi } from '../lib/api'
import { CATEGORIES, formatTime, ORG_KINDS, SEVERITIES, SEVERITY_COLOR, words } from '../lib/format'
import type { Incident } from '../lib/types'

interface Data { incidents: Incident[]; states: Record<string, number>; total: number; critical: number; states_affected: number; restricted: number }
export const DAYS = { '0': 'Any time', '1': 'Last 24 hours', '7': 'Last 7 days', '30': 'Last 30 days', '90': 'Last 90 days' }

export function Radar() {
  const [params, setParams] = useSearchParams()
  const filters = { state: params.get('state') ?? '', category: params.get('category') ?? '', severity: params.get('severity') ?? '', days: params.get('days') ?? '' }
  const request = useApi<Data>(`/radar${query({ ...filters, days: Number(filters.days) })}`, 60_000)
  const { data: options } = useApi<{ states: string[] }>('/incidents/options')
  const [selected, setSelected] = useState<Incident | null>(null)
  const set = (key: string, value: string) => {
    setSelected(null)
    setParams((old) => { if (value && value !== '0') old.set(key, value); else old.delete(key); return old }, { replace: true })
  }
  const active = Object.values(filters).some(Boolean)
  return (
    <>
      <PageHeader title="National Threat Radar" crumbs={[['National Threat Radar']]} description="Reported incidents across India. The icon shows the attack type and the colour shows severity."
        help="Incidents that were not shared with you show only category, severity, state and day, near the middle of the state." />
      <div className="card mb-4 grid grid-cols-2 items-end gap-3 p-4 md:grid-cols-4 lg:grid-cols-[repeat(4,1fr)_auto]">
        <Select label="State" value={filters.state} onChange={(e) => set('state', e.target.value)}><option value="">All of India</option>{options?.states.map((s) => <option key={s}>{s}</option>)}</Select>
        <Select label="Attack type" value={filters.category} onChange={(e) => set('category', e.target.value)} options={{ '': 'All types', ...CATEGORIES }} />
        <Select label="Severity" value={filters.severity} onChange={(e) => set('severity', e.target.value)} options={{ '': 'All levels', ...Object.fromEntries(SEVERITIES.map((s) => [s, words(s)])) }} />
        <Select label="Reported" value={filters.days || '0'} onChange={(e) => set('days', e.target.value)} options={DAYS} />
        <Button variant="ghost" icon={X} disabled={!active} onClick={() => { setSelected(null); setParams({}, { replace: true }) }}>Clear</Button>
      </div>
      <Loaded request={request} rows={7}>{(data) => (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_400px]">
          <div className="card relative overflow-hidden p-2">
            <IndiaMap wheel className="h-[56vh] min-h-96 lg:h-[calc(100dvh-300px)] lg:min-h-[560px]" incidents={data.incidents} counts={data.states} state={filters.state} selected={selected} onIncident={setSelected} onState={(s) => set('state', s === filters.state ? '' : s)} />
            <dl className="pointer-events-none absolute top-4 right-4 z-[500] hidden gap-2 sm:grid rounded-lg border border-line bg-surface/90 px-4 py-3 text-right">
              {([['Incidents', data.total], ['Critical', data.critical], ['States affected', data.states_affected]] as const).map(([label, value]) => <div key={label}><dt className="text-[11px] text-muted">{label}</dt><dd className={cn('text-xl leading-tight font-semibold tabular-nums', label === 'Critical' && value > 0 && 'text-critical')}>{value}</dd></div>)}
            </dl>
          </div>
          <div className="flex min-h-0 flex-col gap-4">
            {selected && (
              <Card title={selected.title} action={<button type="button" aria-label="Close details" onClick={() => setSelected(null)} className="text-faint hover:text-ink"><X size={18} aria-hidden /></button>} className="border-line-strong">
                <div className="mb-4 flex flex-wrap gap-2"><SeverityBadge value={selected.severity} /><StatusBadge value={selected.status} /><OriginBadge value={selected.origin} /></div>
                <Facts items={[['Attack type', <Category key="c" value={selected.category} />], ['Organization', selected.org.name], ['Place', [selected.city, selected.state].filter(Boolean).join(', ')], ['Sector', ORG_KINDS[selected.org.kind]], ['Occurred', formatTime(selected.occurred_at)], ['Reference', <span key="r" className="font-mono text-[13px]">{selected.reference}</span>]]} />
                {selected.redacted ? <Note icon={Lock} className="mt-4">This incident was not shared with you. Only category, severity, state and day are shown.</Note>
                  : <div className="mt-5 flex gap-2"><LinkButton to={`/app/incidents/${selected.id}`} variant="primary" size="sm">Open incident<ArrowRight size={14} aria-hidden /></LinkButton></div>}
              </Card>
            )}
            <Card title={filters.state ? `Incidents in ${filters.state}` : 'Incidents'} description={data.restricted ? `${data.total} shown, ${data.restricted} with limited details` : `${data.total} shown`} className="min-h-0 flex-1 lg:max-h-[calc(100dvh-300px)] lg:min-h-80" bodyClass="overflow-y-auto px-2 pt-3">
              {data.incidents.length ? <ul>{data.incidents.map((incident, index) => {
                const Icon = CATEGORY_ICONS[incident.category]
                return (
                  <li key={incident.id ?? index}><button type="button" aria-pressed={selected === incident} onClick={() => setSelected(incident)} className={cn('flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-raised', selected === incident && 'bg-raised')}>
                    <span className="grid size-8 shrink-0 place-items-center rounded-full border" style={{ color: SEVERITY_COLOR[incident.severity], borderColor: SEVERITY_COLOR[incident.severity] }}><Icon size={15} aria-hidden /></span>
                    <span className="min-w-0 flex-1"><span className={cn('block truncate text-sm font-medium', incident.redacted && 'text-muted')}>{incident.title}</span><span className="block truncate text-[13px] text-faint">{words(incident.severity)}, {incident.city || incident.state}, {formatTime(incident.occurred_at)}</span></span></button></li>
                )
              })}</ul> : <Empty title={active ? 'No incidents match' : 'No incidents yet'}>{active ? 'Try a longer period or fewer filters.' : 'Reported incidents appear here and on the map.'}</Empty>}
            </Card>
          </div>
        </div>
      )}</Loaded>
    </>
  )
}
