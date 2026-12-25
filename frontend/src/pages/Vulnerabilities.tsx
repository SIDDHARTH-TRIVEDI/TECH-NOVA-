import { ShieldAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button, Card, Check, Empty, Input, Loaded, Note, PageHeader } from '../components/ui'
import { FeedSource, VulnerabilityItem } from '../components/vulnerabilities'
import { query, useApi } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Feed, Vulnerability } from '../lib/types'

const SIZE = 25

export function Vulnerabilities() {
  const [text, setText] = useState('')
  const [filters, setFilters] = useState({ q: '', ransomware: false, offset: 0 })
  const request = useApi<Feed & { found: number; items: Vulnerability[] }>(`/vulnerabilities${query({ ...filters, ransomware: filters.ransomware || undefined })}`, 60_000)
  useEffect(() => {
    const timer = setTimeout(() => setFilters((old) => (old.q === text ? old : { ...old, q: text, offset: 0 })), 250)
    return () => clearTimeout(timer)
  }, [text])
  const page = filters.offset / SIZE + 1
  return (
    <>
      <PageHeader title="Live Vulnerability Feed" crumbs={[['Live Vulnerability Feed']]} description="Security holes that attackers are using right now, from a public catalogue. Check whether your organization runs any of these products."
        help="The list covers the whole world. An entry does not mean that an organization on this platform was attacked." />
      <div className="card mb-4 grid items-end gap-4 p-4 sm:grid-cols-[minmax(0,1fr)_auto]">
        <Input label="Search" type="search" value={text} maxLength={100} onChange={(e) => setText(e.target.value)} placeholder="Product, vendor or CVE number" />
        <Check label="Only those used in ransomware attacks" checked={filters.ransomware} onChange={(e) => setFilters((old) => ({ ...old, ransomware: e.target.checked, offset: 0 }))} />
      </div>
      <Loaded request={request} rows={8}>{(data) => {
        const pages = Math.max(1, Math.ceil(data.found / SIZE))
        return (
          <div className="grid gap-4">
            {data.error && <Note tone="medium">{data.error} The entries below are from the last good download.</Note>}
            <Card title={`${data.found} ${data.found === 1 ? 'vulnerability' : 'vulnerabilities'}`} description="Newest first">
              {data.items.length ? <ul>{data.items.map((item) => (
                <VulnerabilityItem key={item.cve} item={item}>
                  <p className="mt-2 max-w-4xl text-sm leading-relaxed text-muted">{item.description}</p>
                  <details className="mt-2 text-sm"><summary className="cursor-pointer text-[13px] text-cyan hover:underline">What to do</summary>
                    <p className="mt-2 max-w-4xl leading-relaxed text-muted">{item.action}</p>
                    {item.links.length > 0 && <ul aria-label="Notes" className="mt-2 grid gap-1">{item.links.map((link) => <li key={link}><a href={link} target="_blank" rel="noreferrer" className="text-[13px] break-all text-cyan hover:underline">{link}</a></li>)}</ul>}
                    <p className="mt-1.5 text-[13px] text-faint">{item.vendor}, {item.product}.{item.due_date && ` Deadline for US federal agencies: ${formatDate(item.due_date)}.`}</p></details>
                </VulnerabilityItem>))}</ul>
                : data.total ? <Empty title="Nothing matches">Try another product name, or fewer words.</Empty>
                  : <Empty icon={ShieldAlert} title={data.enabled ? 'The list is being downloaded' : 'The feed is turned off'}>{data.enabled ? 'It needs an internet connection and appears here by itself.' : 'Set THREAT_FEED=true in the server configuration to turn it on.'}</Empty>}
              {pages > 1 && <div className="mt-5 flex items-center justify-between border-t border-line pt-4 text-[13px] text-muted"><span>Page {page} of {pages}</span><span className="flex gap-2"><Button size="sm" disabled={page <= 1} onClick={() => setFilters((old) => ({ ...old, offset: old.offset - SIZE }))}>Previous</Button><Button size="sm" disabled={page >= pages} onClick={() => setFilters((old) => ({ ...old, offset: old.offset + SIZE }))}>Next</Button></span></div>}
            </Card>
            <FeedSource feed={data} />
          </div>
        )
      }}</Loaded>
    </>
  )
}
