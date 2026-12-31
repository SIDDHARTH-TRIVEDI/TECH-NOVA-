import { ArrowRightLeft, Link2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { LedgerBadge, StatusBadge, useToast, When } from '../components/bits'
import { CustodyCheck, CustodyTimeline } from '../components/custody'
import { Button, Card, Empty, ErrorNote, Input, LinkButton, Loaded, Note, PageHeader, Select, Tabs } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { formatTime, words } from '../lib/format'
import type { ChainEvidence, CustodyEvent, Evidence, EvidenceDetail, SystemInfo, Transfer } from '../lib/types'

function Chain({ items }: { items: Evidence[] }) {
  const [params, setParams] = useSearchParams()
  const chosen = params.get('evidence') ?? items[0].id
  const request = useApi<EvidenceDetail>(`/evidence/${chosen}`, 5_000)
  const chain = useApi<ChainEvidence>(`/chain/evidence/${chosen}`, 10_000).data
  return (
    <Card>
      <div className="mb-6 flex flex-wrap items-end gap-3"><Select label="Evidence" className="min-w-0 flex-1 basis-72" value={chosen} onChange={(e) => setParams({ evidence: e.target.value }, { replace: true })} options={Object.fromEntries(items.map((e) => [e.id, `${e.reference}: ${e.filename}`]))} /><LinkButton to={`/app/evidence/${chosen}`}>Open evidence</LinkButton></div>
      <Loaded request={request}>{(e) => <><div className="mb-7"><CustodyCheck check={e.custody_check} /></div><CustodyTimeline key={e.id} events={e.custody} chain={chain} /></>}</Loaded>
    </Card>
  )
}

function Transfers() {
  const me = useMe()
  const toast = useToast()
  const request = useApi<Transfer[]>('/custody/transfers', 20_000)
  const { busy, error, run } = useAction()
  const decide = (t: Transfer, decision: string) => void run(async () => { await change('POST', `/custody/transfers/${t.id}?decision=${decision}`); toast(`Transfer ${decision}`) })
  return <Loaded request={request}>{(items) => items.length ? (
    <Card bodyClass="py-2"><ErrorNote error={error} className="my-3" /><ul>{items.map((t) => (
      <li key={t.id} className="flex flex-wrap items-center gap-3 border-b border-line py-4 last:border-0"><div className="min-w-0 flex-1 basis-72"><Link to={`/app/evidence/${t.evidence.id}`} className="font-medium hover:text-signal">{t.evidence.reference}: {t.evidence.filename}</Link><p className="text-sm text-muted">{t.from.name} to {t.to.name}: {t.reason}</p><When at={t.created_at} className="text-[13px]" /></div><StatusBadge value={t.status} />
        {t.status === 'pending' && t.to.id === me.id && <><Button size="sm" variant="primary" disabled={busy} onClick={() => decide(t, 'accepted')}>Accept</Button><Button size="sm" disabled={busy} onClick={() => decide(t, 'rejected')}>Reject</Button></>}{t.status === 'pending' && t.from.id === me.id && <Button size="sm" disabled={busy} onClick={() => decide(t, 'cancelled')}>Cancel</Button>}</li>))}</ul></Card>
  ) : <div className="card"><Empty icon={ArrowRightLeft} title="No transfers">Start one from an evidence item you hold.</Empty></div>}</Loaded>
}

function Events() {
  const request = useApi<CustodyEvent[]>('/custody/events', 20_000)
  const [text, setText] = useState('')
  return <Loaded request={request}>{(events) => {
    const needle = text.toLowerCase()
    const shown = events.filter((e) => !needle || `${e.evidence_reference} ${e.filename} ${e.user_name} ${words(e.action)}`.toLowerCase().includes(needle))
    return <Card><Input label="Filter" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Person, file or event" className="mb-4 max-w-sm" />
      {shown.length ? <div className="relative overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-[13px] text-faint">{['Event', 'Evidence', 'By', 'Time', 'Ledger'].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
        <tbody>{shown.map((e) => <tr key={e.id} className="border-b border-line last:border-0"><td className="py-2.5 pr-4 font-medium whitespace-nowrap">{words(e.action)}</td><td className="pr-4"><Link to={`/app/evidence/${e.evidence_id}`} className="hover:text-signal"><span className="font-mono text-[13px] text-faint">{e.evidence_reference}</span> {e.filename}</Link></td><td className="pr-4 whitespace-nowrap text-muted">{e.user_name}</td><td className="pr-4 whitespace-nowrap text-muted">{formatTime(e.created_at)}</td><td><LedgerBadge ledger={e.ledger} /></td></tr>)}</tbody></table></div> : <Empty title="No events match" />}</Card>
  }}</Loaded>
}

export function Custody() {
  const { data: system } = useApi<SystemInfo>('/settings')
  const request = useApi<Evidence[]>('/evidence')
  return (
    <>
      <PageHeader title="Chain of Custody" crumbs={[['Chain of Custody']]} description="Who held each item, what they did and when. Events are signed, linked to each other and recorded on the ledger." help="If someone changes or removes an earlier event, the links and signatures no longer match and the check fails." />
      {system && <Note tone={system.ledger.is_blockchain ? 'signal' : 'medium'} icon={Link2} className="mb-5"><strong className="text-ink">{system.ledger.label}.</strong> {system.ledger.is_blockchain ? `${system.ledger.online ? `Online, block ${system.ledger.height}.` : 'Offline: new events wait until it returns.'} Only hashes are stored on the chain, never the files.` : 'A signed, hash-linked log on this server. Run the Docker setup to use the Hyperledger Besu blockchain.'}</Note>}
      <Tabs tabs={[
        { key: 'chain', label: 'Timeline', content: <Loaded request={request}>{(items) => items.length ? <Chain items={items} /> : <div className="card"><Empty icon={Link2} title="No evidence yet">Custody starts when evidence is added to an investigation.</Empty></div>}</Loaded> },
        { key: 'transfers', label: 'Transfers', content: <Transfers /> }, { key: 'events', label: 'All events', content: <Events /> },
      ]} />
    </>
  )
}
