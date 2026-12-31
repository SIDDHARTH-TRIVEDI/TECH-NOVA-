import { Download, ScrollText, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { CopyText, useToast } from '../components/bits'
import { Badge, Button, Card, Empty, ErrorNote, Input, Loaded, Note, PageHeader, Select } from '../components/ui'
import { download, get, query, useAction, useApi } from '../lib/api'
import { formatTime, shortHash, words } from '../lib/format'
import { DAYS } from './Radar'

interface Entry { id: number; user: string; action: string; outcome: string; target: string; detail: string; ip: string; created_at: string; entry_hash: string }
interface Page { total: number; page: number; pages: number; items: Entry[] }
interface ChainResult { intact: boolean; entries: number; problem: string | null }
const AREAS = { '': 'All', auth: 'Sign-in', incident: 'Incidents', response: 'Response plans', task: 'Tasks', copilot: 'Copilot', intel: 'Sharing', alert: 'Early warning', evidence: 'Evidence', custody: 'Custody', lab: 'Tamper lab', investigation: 'Investigations', report: 'Forensic reports', room: 'Emergency rooms', chain: 'Blockchain', wallet: 'Wallets', org: 'Organizations', user: 'People', settings: 'Settings', demo: 'Demo' }

export function Audit() {
  const toast = useToast()
  const [filters, setFilters] = useState({ q: '', action: '', outcome: '', days: '' })
  const [text, setText] = useState('')
  const [page, setPage] = useState(1)
  const [chain, setChain] = useState<ChainResult>()
  const { busy, error, run } = useAction()
  const request = useApi<Page>(`/audit${query({ ...filters, page })}`)
  const set = (key: string, value: string) => { setPage(1); setFilters((old) => ({ ...old, [key]: value === '0' ? '' : value })) }
  useEffect(() => {
    const timer = setTimeout(() => { setPage(1); setFilters((old) => (old.q === text ? old : { ...old, q: text })) }, 250)
    return () => clearTimeout(timer)
  }, [text])
  return (
    <>
      <PageHeader title="Audit Logs" crumbs={[['Audit Logs']]} description="Every important action, who did it and whether it was allowed. Each entry is linked to the one before it."
        actions={<><Button icon={ShieldCheck} busy={busy} onClick={() => void run(async () => setChain(await get<ChainResult>('/audit/check')))}>Check the log</Button><Button icon={Download} disabled={busy} onClick={() => void run(async () => { await download(`/audit/export.csv${query(filters)}`, 'sentinel-audit.csv'); toast('The log was downloaded') })}>Export CSV</Button></>} />
      <ErrorNote error={error} className="mb-4" />
      {chain && <Note className="mb-4" tone={chain.intact ? 'signal' : 'critical'} icon={chain.intact ? ShieldCheck : ShieldAlert}>{chain.intact ? `All ${chain.entries} entries are linked correctly. None was changed or removed.` : `The log was changed: ${chain.problem}`}</Note>}
      <div className="card mb-4 grid grid-cols-2 gap-3 p-4 lg:grid-cols-[2fr_1fr_1fr_1fr]"><Input label="Search" type="search" value={text} maxLength={100} onChange={(e) => setText(e.target.value)} placeholder="Person, record or detail" className="max-lg:col-span-2" /><Select label="Area" value={filters.action} onChange={(e) => set('action', e.target.value)} options={AREAS} /><Select label="Outcome" value={filters.outcome} onChange={(e) => set('outcome', e.target.value)} options={{ '': 'All', success: 'Allowed', denied: 'Denied', failure: 'Failed' }} /><Select label="Period" value={filters.days || '0'} onChange={(e) => set('days', e.target.value)} options={DAYS} /></div>
      <Loaded request={request} rows={8}>{(data) => (
        <Card bodyClass="pt-2">{data.items.length ? <div className="relative overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-[13px] text-faint">{['Time', 'Person', 'Action', 'Record', 'Detail', 'Entry hash'].map((h) => <th key={h} scope="col" className="py-2.5 pr-4 font-medium">{h}</th>)}</tr></thead>
          <tbody>{data.items.map((a) => <tr key={a.id} className="border-b border-line align-top last:border-0"><td className="py-2.5 pr-4 whitespace-nowrap text-muted">{formatTime(a.created_at)}</td><td className="pr-4 py-2.5">{a.user}<span className="block font-mono text-xs text-faint">{a.ip}</span></td><td className="pr-4 py-2.5 whitespace-nowrap">{words(a.action.replace('.', ': '))}{a.outcome !== 'success' && <Badge tone="critical" className="ml-2 py-0">{words(a.outcome)}</Badge>}</td><td className="pr-4 py-2.5 font-mono text-[13px] whitespace-nowrap">{a.target}</td><td className="max-w-96 min-w-52 pr-4 py-2.5 break-words text-muted">{a.detail}</td><td className="py-2.5"><CopyText value={a.entry_hash} label="entry hash" className="text-xs whitespace-nowrap text-faint">{shortHash(a.entry_hash, 8)}</CopyText></td></tr>)}</tbody></table></div> : <Empty icon={ScrollText} title="No entries match" />}
          <div className="mt-4 flex items-center justify-between text-[13px] text-muted"><span>{data.total} entries</span><span className="flex items-center gap-3"><Button size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>Page {data.page} of {data.pages}<Button size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Next</Button></span></div></Card>
      )}</Loaded>
    </>
  )
}
