import { ChevronRight, CircleCheck, CircleDashed, CircleX, ListChecks, LoaderCircle, Network, Play, RotateCcw } from 'lucide-react'
import { count } from '../lib/format'
import { useState } from 'react'
import { useToast, When } from '../components/bits'
import { Badge, Button, Card, cn, ErrorNote, FormDialog, Input, LinkButton, Loaded, Note, PageHeader } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useAuth } from '../lib/auth'

interface Run { id: string; key: string; status: 'passed' | 'failed' | 'error'; actual: string; duration_ms: number; logs: { ms: number; level: string; text: string }[]; user: string; created_at: string; graph_focus: string | null }
interface Test { key: string; name: string; description: string; input: string; expected: string; last: Run | null }
interface Data { tests: Test[]; can_reset: boolean; user_records: { incidents: number; investigations: number; evidence: number } }

function TestCard({ test, run, waiting, running, onRun }: { test: Test; run: Run | null; waiting: boolean; running: boolean; onRun: () => void }) {
  const Icon = running ? LoaderCircle : !run ? CircleDashed : run.status === 'passed' ? CircleCheck : CircleX
  const color = running ? 'text-cyan' : !run ? 'text-faint' : run.status === 'passed' ? 'text-signal' : 'text-critical'
  return (
    <Card className={cn('transition-colors', !running && run && run.status !== 'passed' && 'border-critical/50')}>
      <div className="flex items-start gap-3.5"><Icon size={24} className={cn('mt-0.5 shrink-0', color, running && 'animate-spin')} aria-hidden />
        <div className="min-w-0 flex-1"><h2 className="font-semibold">{test.name}</h2><p className="text-sm text-muted">{test.description}</p></div>
        <Button size="sm" icon={Play} disabled={waiting} onClick={onRun} aria-label={`Run ${test.name}`}>Run</Button></div>
      <dl className="mt-5 grid gap-3 text-sm">{([['Status', <span key="s" className={color}>{running ? 'Running' : !run ? 'Not run yet' : `${run.status === 'passed' ? 'Passed' : run.status === 'failed' ? 'Failed' : 'Stopped with an error'} in ${run.duration_ms} ms`}</span>], ['Input', test.input], ['Expected', test.expected], ['Actual', running ? '…' : (run?.actual ?? '—')]] as const).map(([label, value]) => <div key={label} className="grid gap-x-4 sm:grid-cols-[84px_1fr]"><dt className="text-[13px] text-faint">{label}</dt><dd className="min-w-0 break-words">{value}</dd></div>)}</dl>
      {run && !running && <div className="mt-4 border-t border-line pt-3"><details className="group"><summary className="flex list-none items-center gap-1.5 text-[13px] text-cyan"><ChevronRight size={14} className="transition-transform group-open:rotate-90" aria-hidden />Detailed log ({run.logs.length} lines)<When at={run.created_at} className="ml-auto" /></summary>
        <ol className="mt-3 max-h-72 overflow-y-auto rounded-lg border border-line bg-bg p-3 font-mono text-[11.5px] leading-relaxed">{run.logs.map((l, i) => <li key={i} className="flex gap-3"><span className="w-14 shrink-0 text-right text-faint">{l.ms} ms</span><span className={cn('min-w-0 break-all', l.level === 'pass' ? 'text-signal' : l.level === 'fail' ? 'text-critical' : 'text-muted')}>{l.text}</span></li>)}</ol></details>
        {run.graph_focus && <LinkButton size="sm" className="mt-3" icon={Network} to={`/app/graph?focus=${run.graph_focus}`}>See the connection in the graph</LinkButton>}</div>}
    </Card>
  )
}

export function DemoCentre() {
  const toast = useToast()
  const { signOut } = useAuth()
  const request = useApi<Data>('/demo/tests')
  const [results, setResults] = useState<Record<string, Run>>({})
  const [running, setRunning] = useState<string>()
  const [resetting, setResetting] = useState(false)
  const { busy, error, run } = useAction()
  const execute = async (key: string) => { setRunning(key); try { const result = await change<Run>('POST', `/demo/tests/${key}`); setResults((old) => ({ ...old, [key]: result })); return result } finally { setRunning(undefined) } }
  const all = (tests: Test[]) => void run(async () => {
    let passed = 0
    for (const test of tests) if ((await execute(test.key)).status === 'passed') passed++
    toast(`${passed} of ${tests.length} tests passed`, passed === tests.length ? 'signal' : 'critical')
  })
  return (
    <Loaded request={request} rows={6}>{(data) => {
      const records = data.user_records
      const own = [records.incidents && count(records.incidents, 'incident'), records.investigations && count(records.investigations, 'investigation'), records.evidence && count(records.evidence, 'evidence file')].filter(Boolean).join(', ')
      const done = data.tests.map((t) => results[t.key] ?? t.last).filter((r) => r?.status === 'passed').length
      return (
        <>
          <PageHeader title="Demo & Testing Centre" crumbs={[['Demo & Testing Centre']]} description="Six tests that run the platform's real code on synthetic records. Test records stay separate from cases and are cleaned up later."
            badges={<Badge tone={done === data.tests.length ? 'signal' : 'neutral'}>{done} of {data.tests.length} passed</Badge>} actions={<>{data.can_reset && <Button variant="danger" icon={RotateCcw} disabled={busy} onClick={() => setResetting(true)}>Reset demo data</Button>}<Button variant="primary" icon={ListChecks} busy={busy} onClick={() => all(data.tests)}>Run all tests</Button></>} />
          <ErrorNote error={error} className="mb-4" />
          <div className="grid gap-4 lg:grid-cols-2">{data.tests.map((test) => <TestCard key={test.key} test={test} run={results[test.key] ?? test.last} running={running === test.key} waiting={busy} onRun={() => void run(() => execute(test.key))} />)}</div>
          <Note className="mt-5">These checks show that features work together. The automated test suite in the project covers permissions, failures and security in more depth.</Note>
          <FormDialog open={resetting} onClose={() => setResetting(false)} danger title="Reset the demo data?" submit="Delete and reload" description="Every incident, investigation, evidence file, room, log entry and Data Lab dataset is deleted, and the fictional scenario is loaded again. This cannot be undone." onSubmit={async (form) => { await change('POST', '/demo/reset', { confirm: form.get('confirm') }); toast('The demo scenario was loaded again. Sign in to continue.'); await signOut() }}>
            {own && <Note tone="critical">This also deletes records that people created here: {own}.</Note>}<Input label="Type RESET to confirm" name="confirm" required pattern="RESET" autoComplete="off" />
          </FormDialog>
        </>
      )
    }}</Loaded>
  )
}
