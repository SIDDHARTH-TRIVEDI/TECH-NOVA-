import { Download, Plus, Search, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Category, OriginBadge, SeverityBadge, StatusBadge, useToast } from '../components/bits'
import { IncidentForm, IncidentRow } from '../components/incidents'
import { Button, Empty, Input, Loaded, PageHeader, Select } from '../components/ui'
import { download, query, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { CATEGORIES, formatTime, SEVERITIES, STATUSES, words } from '../lib/format'
import type { Incident } from '../lib/types'
import { DAYS } from './Radar'

const KEYS = ['q', 'state', 'category', 'severity', 'status', 'days'] as const

export function Incidents() {
  const me = useMe()
  const navigate = useNavigate()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('q') ?? '')
  const filters = Object.fromEntries(KEYS.map((k) => [k, params.get(k) ?? ''])) as Record<(typeof KEYS)[number], string>
  const suffix = query(filters)
  const request = useApi<Incident[]>(`/incidents${suffix}`, 60_000)
  const { data: options } = useApi<{ states: string[] }>('/incidents/options')
  const set = (key: string, value: string) => setParams((old) => { if (value && value !== '0') old.set(key, value); else old.delete(key); return old }, { replace: true })
  useEffect(() => {
    if (text === (params.get('q') ?? '')) return
    const timer = setTimeout(() => setParams((old) => { if (text) old.set('q', text); else old.delete('q'); return old }, { replace: true }), 250)
    return () => clearTimeout(timer)
  }, [text, params, setParams])
  const active = KEYS.some((k) => filters[k])
  return (
    <>
      <PageHeader title="Incident Management" crumbs={[['Incident Management']]} description="Incidents you can see: your organization's own, and those others shared with your role."
        actions={<><Button icon={Download} busy={busy} onClick={() => void run(async () => { await download(`/incidents/export.csv${suffix}`, 'sentinel-incidents.csv'); toast('The list was downloaded') })}>Export CSV</Button>{me.can('incident.create') && <Button variant="primary" icon={Plus} onClick={() => set('new', '1')}>Report incident</Button>}</>} />
      <div className="card mb-4 grid grid-cols-2 items-end gap-3 p-4 md:grid-cols-3 xl:grid-cols-[2fr_repeat(5,1fr)_auto]">
        <Input label={<span className="flex items-center gap-1.5"><Search size={13} aria-hidden />Search</span>} type="search" value={text} maxLength={100} onChange={(e) => setText(e.target.value)} placeholder="Title, city, indicator or INC-0001" className="col-span-2 md:col-span-3 xl:col-span-1" />
        <Select label="State" value={filters.state} onChange={(e) => set('state', e.target.value)}><option value="">All</option>{options?.states.map((s) => <option key={s}>{s}</option>)}</Select>
        <Select label="Attack type" value={filters.category} onChange={(e) => set('category', e.target.value)} options={{ '': 'All', ...CATEGORIES }} />
        <Select label="Severity" value={filters.severity} onChange={(e) => set('severity', e.target.value)} options={{ '': 'All', ...Object.fromEntries(SEVERITIES.map((s) => [s, words(s)])) }} />
        <Select label="Status" value={filters.status} onChange={(e) => set('status', e.target.value)} options={{ '': 'All', ...STATUSES }} />
        <Select label="Occurred" value={filters.days || '0'} onChange={(e) => set('days', e.target.value)} options={DAYS} />
        <Button variant="ghost" icon={X} disabled={!active} onClick={() => { setText(''); setParams({}, { replace: true }) }}>Clear</Button>
      </div>
      {error && <p role="alert" className="mb-4 text-sm text-critical">{error.message}</p>}
      <Loaded request={request} rows={7}>{(incidents) => incidents.length ? (
        <div className="card">
          <p className="border-b border-line px-5 py-3 text-[13px] text-muted">{incidents.length} incident{incidents.length === 1 ? '' : 's'}</p>
          <div className="p-2 lg:hidden">{incidents.map((i) => <IncidentRow key={i.id} incident={i} />)}</div>
          <table className="hidden w-full text-left text-sm lg:table">
            <thead><tr className="border-b border-line text-[13px] text-faint">{['Incident', 'Attack type', 'Severity', 'Status', 'Organization', 'Occurred'].map((h) => <th key={h} scope="col" className="px-3 py-2.5 font-medium first:pl-5 last:pr-5">{h}</th>)}</tr></thead>
            <tbody>{incidents.map((i) => (
              <tr key={i.id} onClick={() => navigate(`/app/incidents/${i.id}`)} className="cursor-pointer border-b border-line last:border-0 hover:bg-raised/60">
                <td className="max-w-96 px-3 py-3 pl-5"><a href={`/app/incidents/${i.id}`} onClick={(e) => { e.preventDefault() }} className="block truncate font-medium">{i.title}</a><span className="mt-0.5 flex items-center gap-2 text-[13px] text-faint"><span className="font-mono">{i.reference}</span><OriginBadge value={i.origin} /></span></td>
                <td className="px-3 text-muted"><Category value={i.category} /></td><td className="px-3"><SeverityBadge value={i.severity} /></td><td className="px-3"><StatusBadge value={i.status} /></td>
                <td className="px-3 text-muted">{i.org.name}<span className="block text-[13px] text-faint">{[i.city, i.state].filter(Boolean).join(', ')}</span></td><td className="px-3 pr-5 whitespace-nowrap text-muted">{formatTime(i.occurred_at)}</td>
              </tr>))}</tbody>
          </table>
        </div>
      ) : <div className="card"><Empty title={active ? 'No incidents match these filters' : 'No incidents yet'} action={active ? <Button onClick={() => { setText(''); setParams({}, { replace: true }) }}>Clear the filters</Button> : undefined}>{active ? 'Try fewer filters or another search.' : 'Incidents appear here once your organization reports one, or another shares one with you.'}</Empty></div>}</Loaded>
      <IncidentForm open={params.get('new') === '1' && me.can('incident.create')} onClose={() => set('new', '')} />
    </>
  )
}
