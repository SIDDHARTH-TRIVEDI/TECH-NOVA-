import type { FormEvent } from 'react'
import { CopyText, EngineBadge, useToast } from '../components/bits'
import { Badge, Button, Card, Check, ErrorNote, Facts, Input, Loaded, Note, PageHeader, Select } from '../components/ui'
import { change, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { VISIBILITY, words } from '../lib/format'
import type { SystemInfo } from '../lib/types'
import { PasswordForm } from './ChangePassword'

function General({ system }: { system: SystemInfo }) {
  const toast = useToast()
  const { busy, error, run } = useAction()
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void run(async () => { await change('PATCH', '/settings', { max_upload_mb: Number(data.get('max')), default_visibility: data.get('visibility'), announcement: data.get('announcement'), auto_response_plan: data.get('plan') === 'on' }); toast('Settings saved') })
  }
  return (
    <Card title="Platform" description="These apply to everyone">
      <form onSubmit={save} className="grid gap-4"><Input label="Announcement" name="announcement" maxLength={200} defaultValue={system.general.announcement} hint="Shown at the top of every page. Leave empty for none." /><Input label="Largest evidence file (MB)" name="max" type="number" min={1} max={500} required defaultValue={system.general.max_upload_mb} /><Select label="Who can see new incidents by default" name="visibility" options={VISIBILITY} defaultValue={system.general.default_visibility} />
        <Check name="plan" label="Prepare a response plan for every new incident" defaultChecked={system.general.auto_response_plan} /><ErrorNote error={error} /><Button type="submit" variant="primary" busy={busy} className="justify-self-start">Save settings</Button></form>
    </Card>
  )
}

export function Settings() {
  const me = useMe()
  const request = useApi<SystemInfo>('/settings')
  return (
    <>
      <PageHeader title="Settings" crumbs={[['Settings']]} description="Your account, and how this installation is set up." />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="grid content-start gap-4">
          <Card title="Your account"><Facts items={[['Name', me.name], ['Email', me.email], ['Role', me.role_label], ['Organization', me.org]]} /><div className="mt-4 text-sm"><p className="text-[13px] text-faint">Public key for your signatures (Ed25519)</p><CopyText value={me.public_key} label="public key" className="mt-0.5 text-xs" /></div>
            <details className="mt-5 border-t border-line pt-4"><summary className="text-sm text-cyan">What your role may do</summary><div className="mt-3 flex flex-wrap gap-1.5">{me.permissions.map((p) => <Badge key={p}>{words(p.replace('.', ': '))}</Badge>)}</div></details></Card>
          <Card title="Password">{me.is_demo ? <Note tone="medium">Demo accounts keep the same password, so every evaluator can sign in.</Note> : <PasswordForm />}</Card>
        </div>
        <div className="grid content-start gap-4"><Loaded request={request}>{(system) => <>
          {me.can('settings.manage') && <General system={system} />}
          <Card title="System status"><div className="grid gap-5 text-sm">
            <div><p className="mb-1.5 text-[13px] text-faint">Analysis engine</p><EngineBadge label={system.ai.label} usesAi={system.ai.uses_ai} /><p className="mt-1.5 text-[13px] text-muted">{system.ai.notice}</p></div>
            <div><p className="mb-1.5 text-[13px] text-faint">Custody ledger</p><Badge tone={system.ledger.is_blockchain ? 'signal' : 'medium'}>{system.ledger.label}</Badge><p className="mt-1.5 text-[13px] text-muted">{system.ledger.online ? `Online, ${system.ledger.height} blocks` : 'Offline. New records wait until it returns.'}</p>{system.ledger.contract && <p className="mt-1 font-mono text-xs break-all text-faint">Contract {system.ledger.contract}</p>}</div>
            <Facts items={[['Database', system.database], ['Evidence storage', system.storage], ['Sessions end after', `${system.session_hours} hours`], ['Demo mode', system.demo_mode ? 'On: demo accounts are available' : 'Off']]} /></div></Card>
          {me.can('settings.manage') && <Note>The analysis engine, ledger and demo mode are set in the server configuration, so nobody can switch them from the website.</Note>}
        </>}</Loaded></div>
      </div>
    </>
  )
}
