import { Building2, Pencil, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useToast } from '../components/bits'
import { Badge, Button, Card, Check, Empty, FormDialog, Input, Loaded, Note, PageHeader, Select, Tabs } from '../components/ui'
import { change, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { formatDate, ORG_KINDS, words } from '../lib/format'
import { useSite } from '../lib/site'
import type { Account, Org, Role } from '../lib/types'

interface RoleInfo { key: Role; label: string; description: string; permissions: string[] }

function OrgForm({ org, onClose }: { org?: Org; onClose: () => void }) {
  const toast = useToast()
  const { data: options } = useApi<{ states: string[] }>('/incidents/options')
  if (!options) return null
  return (
    <FormDialog open onClose={onClose} title={org ? 'Edit organization' : 'Add an organization'} submit={org ? 'Save changes' : 'Add organization'} onSubmit={async (data) => {
      const body: Record<string, unknown> = Object.fromEntries([...data].filter(([key, value]) => key !== 'active' && value !== ''))
      if (org) body.active = data.get('active') === 'on'
      await change(org ? 'PATCH' : 'POST', org ? `/organizations/${org.id}` : '/organizations', body)
      toast(org ? 'Organization saved' : 'Organization added')
    }}>
      <Input label="Name" name="name" required minLength={2} maxLength={100} defaultValue={org?.name} />{!org && <Select label="Type" name="kind" options={ORG_KINDS} />}
      <div className="grid gap-4 sm:grid-cols-2"><Select label="State or union territory" name="state" defaultValue={org?.state} options={Object.fromEntries(options.states.map((s) => [s, s]))} /><Input label="City" name="city" maxLength={60} defaultValue={org?.city} /></div>
      <Input label="Contact email" name="contact_email" type="email" maxLength={160} defaultValue={org?.contact_email} />{org && <Check name="active" label="Active" hint="People of an inactive organization cannot sign in" defaultChecked={org.active} />}
    </FormDialog>
  )
}

function UserForm({ account, orgs, roles, onClose }: { account?: Account; orgs: Org[]; roles: RoleInfo[]; onClose: () => void }) {
  const toast = useToast()
  const google = !!useSite()?.google
  return (
    <FormDialog open onClose={onClose} title={account ? `Edit ${account.name}` : 'Add a person'} submit={account ? 'Save changes' : 'Create account'} description={account ? undefined : google ? 'With a Google address and no password, they sign in with Google. With a password, they choose their own at the first sign-in.' : 'They choose their own password at the first sign-in.'} onSubmit={async (data) => {
      const body: Record<string, unknown> = Object.fromEntries([...data].filter(([key, value]) => key !== 'active' && value !== ''))
      if (account) { body.active = data.get('active') === 'on'; if (body.role === account.role) delete body.role; if (body.active === account.active) delete body.active }
      await change(account ? 'PATCH' : 'POST', account ? `/users/${account.id}` : '/users', body)
      toast(account ? 'Account saved' : 'Account created')
    }}>
      {account?.is_demo && <Note tone="medium">The role, password and status of demo accounts are fixed while demo mode is on.</Note>}
      <Input label="Full name" name="full_name" required minLength={2} maxLength={100} defaultValue={account?.name} />{!account && <Input label="Email" name="email" type="email" required maxLength={160} autoComplete="off" />}
      <Input label="Job title" name="title" maxLength={100} defaultValue={account?.title} />
      {!account && <Select label="Organization" name="org_id" options={Object.fromEntries(orgs.filter((o) => o.active && !o.generated).map((o) => [o.id, `${o.name} (${ORG_KINDS[o.kind]})`]))} />}
      <Select label="Role" name="role" defaultValue={account?.role ?? 'org_officer'} options={Object.fromEntries(roles.map((r) => [r.key, r.label]))} hint="National roles need a matching type of organization" />
      <Input label={account ? 'New password (optional)' : google ? 'First password (optional with Google)' : 'First password'} name="password" type="password" minLength={12} maxLength={128} required={!account && !google} autoComplete="new-password" hint="At least 12 characters. It must be changed at the next sign-in." />
      {account && <Check name="active" label="Active" hint="Inactive people are signed out and cannot sign in" defaultChecked={account.active} />}
    </FormDialog>
  )
}

export function Organizations() {
  const me = useMe()
  const orgs = useApi<Org[]>('/organizations')
  const users = useApi<Account[]>('/users')
  const { data: roles } = useApi<RoleInfo[]>('/roles')
  const [dialog, setDialog] = useState<{ org?: Org; user?: Account; kind: 'org' | 'user' }>()
  const [text, setText] = useState('')
  const head = (labels: string[]) => <thead><tr className="border-b border-line text-[13px] text-faint">{labels.map((l) => <th key={l} scope="col" className="py-2.5 pr-4 font-medium">{l || <span className="sr-only">Actions</span>}</th>)}</tr></thead>
  const edit = (label: string, onClick: () => void) => <button type="button" aria-label={`Edit ${label}`} onClick={onClick} className="grid size-8 place-items-center rounded-lg text-faint hover:bg-raised hover:text-ink"><Pencil size={15} aria-hidden /></button>
  return (
    <>
      <PageHeader title="Organizations and people" crumbs={[['Organizations']]} description="Members of the platform, their accounts and what each role may do." actions={<><Button icon={Building2} onClick={() => setDialog({ kind: 'org' })}>Add organization</Button><Button variant="primary" icon={UserPlus} onClick={() => setDialog({ kind: 'user' })}>Add person</Button></>} />
      <Tabs tabs={[
        { key: 'orgs', label: 'Organizations', count: orgs.data?.length, content: <Loaded request={orgs}>{(items) => <Card><div className="relative overflow-x-auto"><table className="w-full text-left text-sm">{head(['Name', 'Type', 'Place', 'People', 'Incidents', 'Status', ''])}<tbody>{items.map((o) => <tr key={o.id} className="border-b border-line last:border-0"><td className="py-3 pr-4 font-medium">{o.name}{(o.is_demo || o.generated) && <Badge tone="medium" className="ml-2 py-0 font-mono text-[10px]">{o.generated ? 'DATA LAB' : 'DEMO DATA'}</Badge>}</td><td className="pr-4 whitespace-nowrap text-muted">{ORG_KINDS[o.kind]}</td><td className="pr-4 text-muted">{[o.city, o.state].filter(Boolean).join(', ')}</td><td className="pr-4 font-mono">{o.users}</td><td className="pr-4 font-mono">{o.incidents}</td><td className="pr-4"><Badge tone={o.active ? 'signal' : 'neutral'}>{o.active ? 'Active' : 'Inactive'}</Badge></td><td>{!o.generated && edit(o.name, () => setDialog({ kind: 'org', org: o }))}</td></tr>)}</tbody></table></div></Card>}</Loaded> },
        { key: 'users', label: 'People', count: users.data?.length, content: <Loaded request={users}>{(items) => { const needle = text.toLowerCase(); const shown = items.filter((u) => `${u.name} ${u.email} ${u.org} ${u.role_label}`.toLowerCase().includes(needle)); return <Card><Input label="Search" type="search" value={text} onChange={(e) => setText(e.target.value)} className="mb-3 max-w-sm" />{shown.length ? <div className="relative overflow-x-auto"><table className="w-full text-left text-sm">{head(['Name', 'Role', 'Organization', 'Since', 'Status', ''])}<tbody>{shown.map((u) => <tr key={u.id} className="border-b border-line last:border-0"><td className="py-3 pr-4"><span className="font-medium">{u.name}</span>{u.is_demo && <Badge tone="medium" className="ml-2 py-0 font-mono text-[10px]">DEMO</Badge>}{u.google && <Badge className="ml-2 py-0 text-[10px]">Google</Badge>}<span className="block text-[13px] text-faint">{u.email}</span></td><td className="pr-4 text-muted">{u.role_label}</td><td className="pr-4 text-muted">{u.org}</td><td className="pr-4 whitespace-nowrap text-muted">{formatDate(u.created_at)}</td><td className="pr-4"><Badge tone={u.active ? 'signal' : 'neutral'}>{u.active ? 'Active' : 'Inactive'}</Badge></td><td>{u.id !== me.id && edit(u.name, () => setDialog({ kind: 'user', user: u }))}</td></tr>)}</tbody></table></div> : <Empty title="Nobody matches" />}</Card> }}</Loaded> },
        { key: 'roles', label: 'Roles', content: <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{roles?.map((r) => <Card key={r.key} title={r.label} description={r.description}><div className="flex flex-wrap gap-1.5">{r.permissions.map((p) => <Badge key={p}>{words(p.replace('.', ': '))}</Badge>)}</div></Card>)}</div> },
      ]} />
      {dialog?.kind === 'org' && <OrgForm org={dialog.org} onClose={() => setDialog(undefined)} />}
      {dialog?.kind === 'user' && orgs.data && roles && <UserForm account={dialog.user} orgs={orgs.data} roles={roles} onClose={() => setDialog(undefined)} />}
    </>
  )
}
