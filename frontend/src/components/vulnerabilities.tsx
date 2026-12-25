import { ExternalLink } from 'lucide-react'
import type { ReactNode } from 'react'
import { useApi } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Feed, Vulnerability } from '../lib/types'
import { When } from './bits'
import { Badge, cn, Loading } from './ui'

export function CveLink({ cve, className }: { cve: string; className?: string }) {
  return <a href={`https://nvd.nist.gov/vuln/detail/${cve}`} target="_blank" rel="noreferrer" title="Opens the National Vulnerability Database" className={cn('inline-flex items-center gap-1 font-mono text-[13px] text-cyan hover:underline', className)}>{cve}<ExternalLink size={12} aria-hidden /><span className="sr-only"> (opens in a new tab)</span></a>
}

export function VulnerabilityItem({ item, children }: { item: Vulnerability; children?: ReactNode }) {
  return (
    <li className="min-w-0 border-t border-line py-3.5 first:border-0 first:pt-0 last:pb-0">
      <p className="text-sm font-medium">{item.name}</p>
      <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-faint"><CveLink cve={item.cve} />Added {formatDate(item.date_added)}{item.ransomware && <Badge tone="high">Used in ransomware attacks</Badge>}</p>
      {children}
    </li>
  )
}

/** Where the data comes from and how old it is. Shown wherever the feed is used. */
export function FeedSource({ feed, className }: { feed: Feed; className?: string }) {
  return (
    <p className={cn('text-[13px] leading-relaxed text-faint', className)}>
      Real public data: <a href={feed.source.url} target="_blank" rel="noreferrer" className="text-muted underline hover:text-ink">{feed.source.name}</a>, {feed.source.licence}.{' '}
      {feed.updated_at ? <>Updated <When at={feed.updated_at} />.</> : 'Not downloaded yet.'}{feed.error && ` ${feed.error}`}
    </p>
  )
}

/** The newest entries for visitors who are not signed in. */
export function LatestVulnerabilities() {
  const { data } = useApi<Feed & { items: Vulnerability[] }>('/vulnerabilities/latest', 60_000)
  return (
    <section aria-label="Latest vulnerabilities" className="card p-5 sm:p-6">
      <h2 className="text-lg font-semibold tracking-tight">Used by attackers now</h2>
      <p className="mt-1 text-sm text-muted">The newest vulnerabilities known to be used in real attacks, worldwide.</p>
      <div className="mt-5">{!data ? <Loading rows={4} /> : data.items.length ? <ul>{data.items.map((item) => <VulnerabilityItem key={item.cve} item={item} />)}</ul> : <p className="text-sm text-muted">{data.enabled ? 'The list is being downloaded.' : 'The live feed is turned off on this server.'}</p>}</div>
      {data && <FeedSource feed={data} className="mt-5 border-t border-line pt-4" />}
    </section>
  )
}
