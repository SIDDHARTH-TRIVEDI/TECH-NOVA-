import { Bell, Check, ChartNoAxesColumn, RefreshCw } from 'lucide-react'
import { StatusBadge, useToast, When } from '../components/bits'
import { Badge, Button, Card, Empty, ErrorNote, Loaded, Note, PageHeader, Tabs, type Tone } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { words } from '../lib/format'
import type { Alert } from '../lib/types'

const RULES: Record<string, string> = { repeated_indicator: 'Repeated indicator', similar_phishing: 'Similar phishing', emerging_category: 'Emerging attack type', rising_trend: 'Rising trend' }
const TONES: Record<string, Tone> = { high: 'high', medium: 'medium', low: 'low' }

function Item({ alert }: { alert: Alert }) {
  const me = useMe()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const orgs = [...alert.organizations, ...(alert.other_organizations ? [`${alert.other_organizations} other organization${alert.other_organizations === 1 ? '' : 's'}`] : [])]
  return (
    <Card title={alert.title} action={<div className="flex flex-wrap gap-2"><Badge>{RULES[alert.rule]}</Badge><Badge tone={TONES[alert.confidence]}>{words(alert.confidence)} confidence</Badge>{alert.affects_you && <Badge tone="critical">Affects your organization</Badge>}{alert.status !== 'active' && <StatusBadge value={alert.status} />}</div>}>
      <div className="grid gap-6 md:grid-cols-2">
        <div><h3 className="mb-2 text-[13px] font-medium">What was observed</h3><ul className="grid list-disc gap-1.5 pl-4 text-sm leading-relaxed text-muted marker:text-faint">{alert.observations.map((o) => <li key={o}>{o}</li>)}</ul>{orgs.length > 0 && <p className="mt-3 text-[13px] text-faint">Reported by {orgs.join(', ')}</p>}</div>
        <div><h3 className="mb-2 text-[13px] font-medium">What you can do now</h3><ul className="grid gap-1.5 text-sm text-muted">{alert.recommendations.map((r) => <li key={r} className="flex gap-2"><Check size={15} className="mt-0.5 shrink-0 text-signal" aria-hidden />{r}</li>)}</ul></div>
      </div>
      <ErrorNote error={error} className="mt-4" />
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4 text-[13px] text-faint"><span>{alert.confidence_basis} Updated <When at={alert.updated_at} />{alert.acknowledged_by && <>. Acknowledged by {alert.acknowledged_by.name}</>}</span>
        {alert.status === 'active' && me.can('alert.manage') && <Button size="sm" busy={busy} onClick={() => void run(async () => { await change('POST', `/alerts/${alert.id}/acknowledge`); toast('Warning acknowledged') })}>Acknowledge</Button>}</div>
    </Card>
  )
}

export function EarlyWarning() {
  const me = useMe()
  const toast = useToast()
  const scan = useAction()
  const request = useApi<Alert[]>('/alerts', 60_000)
  const list = (alerts: Alert[], empty: string) => alerts.length ? <div className="grid gap-4">{alerts.map((a) => <Item key={a.id} alert={a} />)}</div> : <div className="card"><Empty icon={Bell} title="No warnings">{empty}</Empty></div>
  return (
    <>
      <PageHeader title="Threat Intelligence Early Warning Centre" crumbs={[['Early Warning Centre']]} description="Patterns found across recent reports, with the observations behind each one."
        actions={me.can('alert.manage') && <Button variant="primary" icon={RefreshCw} busy={scan.busy} onClick={() => void scan.run(async () => { const r = await change<{ created: number; active: number }>('POST', '/alerts/scan'); toast(`Reports checked: ${r.created} new, ${r.active} active`) })}>Check reports now</Button>} />
      <Note icon={ChartNoAxesColumn} tone="medium" className="mb-5">These are statistical patterns in reports from the last 30 days. They are not confirmed attacks and not predictions.</Note>
      <ErrorNote error={scan.error} className="mb-4" />
      <Loaded request={request}>{(alerts) => {
        const active = alerts.filter((a) => a.status === 'active')
        const past = alerts.filter((a) => a.status !== 'active')
        return <Tabs tabs={[{ key: 'active', label: 'Active', count: active.length, content: list(active, 'No pattern stands out in the current reports.') }, { key: 'past', label: 'Acknowledged and past', count: past.length, content: list(past, 'Acknowledged warnings are kept here.') }]} />
      }}</Loaded>
    </>
  )
}
