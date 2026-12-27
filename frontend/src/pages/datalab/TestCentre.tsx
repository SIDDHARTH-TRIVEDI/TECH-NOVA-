import { Bot, ChevronRight, ListChecks, Play } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { EngineBadge, SeverityBadge, When } from '../../components/bits'
import { ResultMark, RunDownloads, RunSummary, useTestRun } from '../../components/datalab'
import { ModeBadge } from '../../components/datalab-case'
import { Badge, Button, Card, cn, ErrorNote, Loaded, Note, PageHeader, Tabs } from '../../components/ui'
import { change, get, useAction, useApi } from '../../lib/api'
import { totalsText, type Environment, type Result, type TestResult, type TestRun } from '../../lib/datalab'
import { CATEGORIES, formatTime, words } from '../../lib/format'
import type { Engine, Severity } from '../../lib/types'

interface Info { code: string; category: string; name: string; about: string; expected: string }
interface Data { categories: Record<string, string>; tests: Info[]; environment: Environment; runs: TestRun[] }

function TestRow({ test, result, running }: { test: Info; result?: TestResult; running: boolean }) {
  return (
    <li className="border-b border-line last:border-0"><details className="group"><summary className="flex list-none items-center gap-3 py-3 text-sm"><ChevronRight size={14} className="shrink-0 text-faint transition-transform group-open:rotate-90" aria-hidden /><span className="w-8 shrink-0 font-mono text-[13px] text-faint">{test.code}</span><span className="min-w-0 flex-1">{test.name}</span>{result && <span className="hidden font-mono text-xs text-faint sm:block">{result.duration_ms} ms</span>}<span className="w-24 shrink-0"><ResultMark value={result?.status} running={running} /></span></summary>
      <dl className="mb-4 ml-7 grid gap-2.5 rounded-lg border border-line bg-bg p-4 text-sm">{([['Checks', test.about], ['Expected', test.expected], ['What happened', result?.actual ?? 'Not run yet'], ...(result?.error ? [['Error', result.error]] : []), ...(result ? [['Run at', `${formatTime(result.at)}, in ${result.duration_ms} ms`]] : [])] as [string, string][]).map(([label, value]) => <div key={label} className="grid gap-x-4 sm:grid-cols-[110px_1fr]"><dt className="text-[13px] text-faint">{label}</dt><dd className={cn('min-w-0 break-words', label === 'Error' && 'text-critical')}>{value}</dd></div>)}</dl></details></li>
  )
}

function Suite({ data }: { data: Data }) {
  const test = useTestRun()
  const [older, setOlder] = useState<TestRun>()
  const opening = useAction()
  const shown = test.busy ? test.run : (older ?? test.run ?? data.runs[0])
  const results = new Map(shown?.results.map((r) => [r.code, r]))
  const start = (categories: string[]) => { setOlder(undefined); void test.start(categories) }
  const env = data.environment
  return (
    <div className="grid gap-4">
      <Card><div className="flex flex-wrap items-start justify-between gap-4"><div className="min-w-56 flex-1">{shown ? <><p className="mb-1 text-[13px] text-faint"><span className="font-mono">{shown.reference}</span>, started by {shown.user} <When at={shown.created_at} /></p><RunSummary run={shown} busy={test.busy} /></> : <p className="text-sm text-muted">No run yet. All {data.tests.length} tests together take less than a minute.</p>}</div>
        <div className="flex flex-wrap gap-2">{shown && !test.busy && shown.results.length > 0 && <RunDownloads run={shown} />}<Button size="sm" variant="primary" icon={ListChecks} busy={test.busy} onClick={() => start([])}>{test.busy ? 'Running…' : 'Run all tests'}</Button></div></div>
        <ErrorNote error={test.error ?? opening.error} className="mt-4" /></Card>
      {!(env.is_blockchain && env.ledger_online) && <Note tone="medium">{env.is_blockchain ? 'The blockchain node cannot be reached. Its tests are shown as PENDING.' : 'This installation has no blockchain node. Its tests are shown as SKIPPED.'} They never count as passed.</Note>}
      <div className="grid items-start gap-4 lg:grid-cols-2">{Object.entries(data.categories).map(([key, name]) => {
        const tests = data.tests.filter((t) => t.category === key)
        return <Card key={key} title={name} action={<Button size="sm" variant="ghost" icon={Play} disabled={test.busy} onClick={() => start([key])} aria-label={`Run ${name}`}>Run</Button>} bodyClass="pt-2 pb-2"><ul>{tests.map((t) => <TestRow key={t.code} test={t} result={results.get(t.code)} running={test.busy && test.run?.next === t.code} />)}</ul></Card>
      })}</div>
      {data.runs.length > 0 && <Card title="Earlier runs"><ul>{data.runs.map((r) => <li key={r.id}><button type="button" disabled={test.busy || opening.busy} aria-pressed={shown?.id === r.id} onClick={() => void opening.run(async () => setOlder(await get<TestRun>(`/data-lab/runs/${r.id}`)))} className={cn('flex w-full flex-wrap items-center gap-x-4 gap-y-1 border-b border-line py-3 text-left text-sm hover:text-signal', shown?.id === r.id && 'text-signal')}><span className="font-mono text-[13px]">{r.reference}</span><span>{totalsText(r.totals)}</span><span className="text-muted">{r.planned} planned, {r.user}</span><When at={r.created_at} className="ml-auto text-[13px]" /></button></li>)}</ul></Card>}
    </div>
  )
}

interface AiCheck { key: string; name: string; about: string; input: string; expected: string }
interface AiResult extends AiCheck {
  passed: boolean; mode: 'AI_MODEL' | 'RULE_BASED_DEMO'; engine: string; uses_ai: boolean; classification: string; risk_level: Severity; risk_score: number; confidence: string; explanation: string
  observations: { label: string; evidence: string; explanation: string }[]; indicators: { type: string; value: string }[]; reasoning: string[]; recommendations: string[]; notice?: string
}

function AiCard({ check, result, running, disabled, onRun }: { check: AiCheck; result?: AiResult; running: boolean; disabled: boolean; onRun: () => void }) {
  const status: Result | undefined = result && (result.passed ? 'PASS' : 'FAIL')
  return (
    <Card title={check.name} description={check.about} action={<span className="flex items-center gap-3"><ResultMark value={status} running={running} /><Button size="sm" icon={Play} disabled={disabled} onClick={onRun} aria-label={`Run ${check.name}`}>Run</Button></span>}>
      <p className="text-[13px] text-faint">Expected: {check.expected}</p><details className="mt-3"><summary className="text-[13px] text-cyan">Show the text</summary><pre className="mt-2 rounded-lg border border-line bg-bg p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap text-muted">{check.input}</pre></details>
      {result && !running && <div className="mt-4 border-t border-line pt-4"><div className="flex flex-wrap items-center gap-2"><ModeBadge mode={result.mode} /><Badge tone="cyan">{CATEGORIES[result.classification] ?? words(result.classification)}</Badge><SeverityBadge value={result.risk_level} /><Badge>{result.risk_score} of 100</Badge><Badge>{words(result.confidence)} confidence</Badge></div>
        <p className="mt-3 text-sm leading-relaxed">{result.explanation}</p>{result.notice && <Note tone="medium" className="mt-3">{result.notice}</Note>}
        {result.observations.length > 0 && <><h3 className="mt-4 text-sm font-semibold">Observations</h3><ul className="mt-1.5 grid gap-2">{result.observations.map((o) => <li key={o.label + o.evidence} className="text-sm">{o.label}<span className="block font-mono text-xs break-all text-faint">{o.evidence}</span></li>)}</ul></>}
        {result.reasoning.length > 0 && <><h3 className="mt-4 text-sm font-semibold">The model’s view</h3><ul className="mt-1.5 grid list-disc gap-1 pl-4 text-sm text-muted">{result.reasoning.map((r) => <li key={r}>{r}</li>)}</ul></>}
        <h3 className="mt-4 text-sm font-semibold">Recommendations</h3><ol className="mt-1.5 grid list-decimal gap-1 pl-5 text-sm text-muted">{result.recommendations.map((r) => <li key={r}>{r}</li>)}</ol></div>}
    </Card>
  )
}

function AiChecks() {
  const request = useApi<{ engine: Engine; checks: AiCheck[] }>('/data-lab/ai-checks')
  const [results, setResults] = useState<Record<string, AiResult>>({})
  const [running, setRunning] = useState<string>()
  const { busy, error, run } = useAction()
  const ask = async (key: string) => { setRunning(key); try { const result = await change<AiResult>('POST', `/data-lab/ai-checks/${key}`); setResults((old) => ({ ...old, [key]: result })) } finally { setRunning(undefined) } }
  return (
    <Loaded request={request}>{({ engine, checks }) => (
      <div className="grid gap-4">
        <Card><div className="flex flex-wrap items-center justify-between gap-4"><div className="min-w-0"><EngineBadge label={engine.label} usesAi={engine.uses_ai} /><p className="mt-2 text-sm text-muted">{engine.uses_ai ? 'Answers from the model are labelled AI_MODEL. If the model does not answer, the rules do, labelled RULE_BASED_DEMO. A local model can need a minute for each question.' : 'No AI model is set up. The built-in rules answer, and every answer is labelled RULE_BASED_DEMO.'}</p></div>
          <Button variant="primary" icon={Bot} busy={busy} onClick={() => void run(async () => { for (const c of checks) await ask(c.key) })}>Run all six</Button></div><ErrorNote error={error} className="mt-4" /></Card>
        <div className="grid items-start gap-4 lg:grid-cols-2">{checks.map((c) => <AiCard key={c.key} check={c} result={results[c.key]} running={running === c.key} disabled={busy} onRun={() => void run(() => ask(c.key))} />)}</div>
      </div>
    )}</Loaded>
  )
}

export function TestCentre() {
  const [params, setParams] = useSearchParams()
  const request = useApi<Data>('/data-lab/tests')
  return (
    <>
      <PageHeader title="Automated Test Centre" crumbs={[['Data Lab', '/app/data-lab'], ['Test Centre']]} description="Every test runs the real platform with test records of its own and reports what happened. Nothing is stored in advance." help={<>Test records stay out of the normal pages and are deleted later. The six larger demonstrations are in the <Link to="/app/demo" className="text-cyan">Demo & Testing Centre</Link>.</>} />
      <Tabs value={params.get('tab') ?? 'suite'} onChange={(tab) => setParams({ tab }, { replace: true })} tabs={[{ key: 'suite', label: 'Platform tests', count: request.data?.tests.length, content: <Loaded request={request} rows={6}>{(data) => <Suite data={data} />}</Loaded> }, { key: 'ai', label: 'Analysis tests', content: <AiChecks /> }]} />
    </>
  )
}
