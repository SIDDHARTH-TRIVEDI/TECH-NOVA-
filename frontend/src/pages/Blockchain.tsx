import { Activity, ArrowRight, BadgeCheck, Blocks, CircleX, ExternalLink, FileCode2, Link2, Plus, RefreshCw, Search, ShieldCheck, Unlink, Unplug, UserCheck } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { CopyText, useToast, When } from '../components/bits'
import { Address, ConnectButton, Fox, InstallLink, seconds, TxBadge, TxDialog, TxLink } from '../components/chain'
import { Badge, Button, buttonStyle, Card, cn, Empty, ErrorNote, Facts, FormDialog, Input, LinkButton, Loaded, Note, PageHeader, Select, type Tone } from '../components/ui'
import { change, query, useAction, useApi } from '../lib/api'
import { useMe } from '../lib/auth'
import { count, formatTime, shortHash } from '../lib/format'
import type { ChainContract, ChainNetwork, ChainOverview, ChainTx, LinkedWallet } from '../lib/types'
import { formatEther, shortAddress, useWallet } from '../lib/wallet'

const CRUMB: [string, string] = ['Blockchain & Wallet', '/app/blockchain']
const SIGNS: Record<string, string> = { evidence: 'Evidence registrations', custody: 'Custody events', incident: 'Incident records', intel: 'Threat reports' }
const Explorer = ({ network, path, children }: { network: ChainNetwork | null; path: string; children: ReactNode }) => network?.explorer_url
  ? <a href={`${network.explorer_url}${path}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-[13px] text-cyan hover:underline"><ExternalLink size={13} aria-hidden />{children}</a> : null

function Tile({ label, value, tone, detail }: { label: string; value: ReactNode; tone?: string; detail?: ReactNode }) {
  return <div className="card p-4"><p className="text-[13px] text-muted">{label}</p><p className={cn('mt-1 text-2xl font-semibold tabular-nums', tone)}>{value}</p>{detail && <p className="mt-0.5 text-[13px] text-faint">{detail}</p>}</div>
}

/** Three steps from a new wallet to one that may sign. */
function Setup({ overview }: { overview: ChainOverview }) {
  const wallet = useWallet()
  const toast = useToast()
  const { busy, error, run } = useAction()
  const [removing, setRemoving] = useState(false)
  const { linked, address, network, matches, installed } = wallet
  if (!overview.may_link) return <Card title="Your wallet"><p className="text-sm leading-relaxed text-muted">Your role reads and verifies, but signs nothing on the blockchain. You can still open every transaction and contract here.</p></Card>
  const wrong = !!address && network !== 'right' && network !== 'unknown'
  const steps: { done: boolean; title: string; body: ReactNode }[] = [
    { done: !!address, title: 'Connect MetaMask', body: address ? <span className="flex flex-wrap items-center gap-3"><CopyText value={address} label="address" className="text-[13px]" /><Button size="sm" variant="ghost" icon={Unplug} onClick={() => void wallet.disconnect()}>Disconnect</Button></span>
      : installed ? <ConnectButton variant="primary" /> : <div className="grid gap-3"><p className="text-sm text-muted">MetaMask is a browser extension that keeps your key. This browser does not have it. Reload this page after you installed it.</p><InstallLink /></div> },
    { done: network === 'right', title: `Use the network ${overview.network?.name ?? ''}`, body: network === 'right' ? <span className="text-sm text-muted">MetaMask uses the same blockchain as this platform. Both have the same first block.</span> : (
      <div className="grid gap-3">{wrong && <Note tone="medium">{network === 'wrong' ? <>MetaMask is on the network with chain ID {wallet.chainId}. This platform uses {overview.network?.chain_id}.</> : network === 'other' ? 'MetaMask is on another blockchain that has the same chain ID. Choose the RPC address of this platform.' : `MetaMask cannot reach a node. Its RPC address must be ${overview.network?.rpc_url}.`}</Note>}
        <div className="flex flex-wrap gap-2"><Button variant={wrong ? 'primary' : 'secondary'} icon={RefreshCw} disabled={!address || !overview.network} busy={busy} onClick={() => void run(wallet.switchNetwork)}>Switch network</Button><Button icon={Plus} disabled={!address || !overview.network || busy} onClick={() => void run(async () => { await wallet.addNetwork(); toast('MetaMask knows the network now') })}>Add network to MetaMask</Button></div></div>) },
    { done: !!linked, title: 'Link it to your account', body: linked ? (
      <div className="grid gap-2 text-sm text-muted"><Address value={linked.address} />{address && !matches && <Note tone="medium">MetaMask shows another account, {shortAddress(address)}. Choose the linked one there, or remove this link.</Note>}<Button size="sm" variant="ghost" icon={Unlink} className="-ml-2 justify-self-start" onClick={() => setRemoving(true)}>Remove this wallet</Button></div>
    ) : <div className="grid gap-3"><p className="text-sm text-muted">You sign a short text. That proves you control the wallet. It sends no transaction.</p><Button variant="primary" icon={Link2} busy={busy} disabled={!address || !overview.available} onClick={() => void run(async () => { await wallet.link(); toast('The wallet is linked. An administrator has to approve it') })} className="justify-self-start">Link this wallet</Button></div> },
    { done: !!linked?.ready, title: 'Approval by an administrator', body: linked?.ready ? <span className="text-sm text-muted">Approved{linked.decided_by && ` by ${linked.decided_by.name}`}. The smart contract accepts: {linked.roles.map((r) => SIGNS[r].toLowerCase()).join(', ')}.</span>
      : linked?.status === 'approved' ? <span className="text-sm text-muted">Approved. The smart contract is being told, which takes a few seconds.</span> : <span className="text-sm text-muted">A wallet proves control of a key, not who you are. An administrator confirms that this wallet belongs to you.</span> },
  ]
  return (
    <Card title="Your wallet" description="Four steps, once. After that you only approve in MetaMask" action={<Fox size={26} />} data-testid="wallet-setup">
      <ol className="grid gap-5">{steps.map((s, i) => <li key={s.title} className="flex gap-4"><span className={cn('grid size-7 shrink-0 place-items-center rounded-full border font-mono text-xs', s.done ? 'border-signal/50 bg-signal/10 text-signal' : 'border-line-strong text-faint')}>{s.done ? <BadgeCheck size={15} aria-label="Done" /> : i + 1}</span><div className="min-w-0 flex-1"><p className="mb-1.5 text-sm font-medium">{s.title}</p>{s.body}</div></li>)}</ol>
      <ErrorNote error={error} className="mt-4" />
      <FormDialog open={removing} onClose={() => setRemoving(false)} title="Remove this wallet?" submit="Remove" danger description="The smart contract stops accepting it. Records it already signed stay on the blockchain. You can link a wallet again, and an administrator has to approve it again." onSubmit={async () => { await change('POST', `/wallets/${linked!.id}/revoke`); toast('The wallet was removed') }} />
    </Card>
  )
}

const WALLET_TONES: Record<string, Tone> = { pending: 'medium', approved: 'signal', revoked: 'neutral' }
function Approvals() {
  const toast = useToast()
  const request = useApi<LinkedWallet[]>('/wallets', 15_000)
  const { busy, error, run } = useAction()
  const act = (w: LinkedWallet, decision: string, text: string) => void run(async () => { await change('POST', `/wallets/${w.id}/${decision}`); toast(text) })
  return (
    <Card title="Wallets of all people" description="Approve a wallet only when you know that it belongs to this person" data-testid="wallet-approvals">
      <ErrorNote error={error} className="mb-3" />
      <Loaded request={request} rows={2}>{(items) => items.length ? <ul className="grid gap-3">{items.map((w) => (
        <li key={w.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-line px-3.5 py-3 text-sm"><div className="min-w-0 flex-1 basis-56"><p className="font-medium">{w.user.name}</p><p className="text-[13px] text-muted">{w.user.role_label}, {w.user.org}</p><CopyText value={w.address} label="address" className="mt-0.5 text-xs text-faint" /></div>
          <Badge tone={WALLET_TONES[w.status]}>{w.status === 'pending' ? 'Waiting' : w.status === 'approved' ? (w.ready ? w.roles.length ? 'Approved' : 'No rights left' : 'Being set up') : 'Removed'}</Badge>
          <div className="flex gap-2">{w.status === 'pending' && <><Button size="sm" variant="primary" icon={UserCheck} disabled={busy} onClick={() => act(w, 'approve', 'Approved. The smart contract is being told')}>Approve</Button><Button size="sm" variant="ghost" icon={CircleX} disabled={busy} onClick={() => act(w, 'reject', 'The wallet was rejected')}>Reject</Button></>}{w.status === 'approved' && <Button size="sm" variant="ghost" icon={Unlink} disabled={busy} onClick={() => act(w, 'revoke', 'The wallet was removed')}>Remove</Button>}{w.access_tx && <TxLink hash={w.access_tx} className="self-center">Rights</TxLink>}</div></li>
      ))}</ul> : <Empty title="Nobody linked a wallet yet">People link their wallets on this page.</Empty>}</Loaded>
    </Card>
  )
}

function TxTable({ items, network, compact }: { items: ChainTx[]; network: ChainNetwork | null; compact?: boolean }) {
  const [shown, setShown] = useState<string>()
  const heads = compact ? ['Record and type', 'Status', 'Transaction', 'Time'] : ['Record and type', 'Status', 'Transaction', 'From', 'Contract', 'Block', 'Gas used', 'Time', 'Network']
  return (
    <>
      <div className="relative overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line text-[13px] text-faint">{heads.map((h) => <th key={h} scope="col" className="py-2.5 pr-4 font-medium whitespace-nowrap">{h}</th>)}</tr></thead>
        <tbody>{items.map((t) => (
          <tr key={t.id} className="border-b border-line align-top last:border-0">
            <td className="min-w-40 py-2.5 pr-4">{t.link ? <Link to={t.link} className="font-medium hover:text-signal">{t.label}</Link> : <span className="font-medium">{t.label}</span>}<span className="block text-[13px] text-muted">{t.kind_label}</span>{!compact && <span className="block text-[13px] text-faint">{t.user.name}</span>}{t.error && <span className="mt-0.5 block max-w-72 text-[13px] text-[#ffc2c8]">{t.error}</span>}</td>
            <td className="py-2.5 pr-4"><TxBadge status={t.status} /></td>
            <td className="py-2.5 pr-4 whitespace-nowrap">{t.tx_hash ? <button type="button" onClick={() => setShown(t.tx_hash!)} className="font-mono text-[13px] text-cyan hover:underline">{shortHash(t.tx_hash, 8)}</button> : <span className="text-faint">None</span>}</td>
            {!compact && <><td className="py-2.5 pr-4 whitespace-nowrap"><CopyText value={t.from} label="sender" className="text-[13px]">{shortAddress(t.from)}</CopyText></td><td className="py-2.5 pr-4 whitespace-nowrap"><span className="block">{t.contract_name}</span><CopyText value={t.to} label="contract" className="text-xs text-faint">{shortAddress(t.to)}</CopyText></td><td className="py-2.5 pr-4 tabular-nums">{t.block?.toLocaleString('en-IN') ?? '—'}</td><td className="py-2.5 pr-4 tabular-nums">{t.gas_used?.toLocaleString('en-IN') ?? '—'}</td></>}
            <td className={cn('py-2.5 pr-4 text-muted', compact && 'whitespace-nowrap')}>{compact ? <When at={t.time ?? t.created_at} /> : formatTime(t.time ?? t.created_at)}</td>
            {!compact && <td className="min-w-28 py-2.5 text-muted">{network?.chain_id === t.chain_id ? network.name : `Chain ${t.chain_id}`}{t.tx_hash && <span className="block"><Explorer network={network} path={`/tx/${t.tx_hash}`}>Explorer</Explorer></span>}</td>}
          </tr>))}</tbody></table></div>
      {shown && <TxDialog hash={shown} onClose={() => setShown(undefined)} />}
    </>
  )
}
interface TxPage { total: number; page: number; pages: number; items: ChainTx[] }

export function Blockchain() {
  const me = useMe()
  const { overview, address, balance, network } = useWallet()
  const recent = useApi<TxPage>('/chain/transactions?size=6', 10_000)
  const manage = me.can('wallet.manage')
  if (!overview) return <Loaded request={{ reload: () => undefined }}>{() => null}</Loaded>
  const net = overview.network
  const status = !address ? 'Not connected' : network === 'right' ? 'Connected' : network === 'unknown' ? 'Connecting' : network === 'down' ? 'Node not reachable' : 'Wrong network'
  return (
    <>
      <PageHeader title="Blockchain & Wallet" crumbs={[['Blockchain & Wallet']]} description="Sign evidence, custody events, incidents and threat reports with your own MetaMask wallet. The records go into smart contracts on a private Hyperledger Besu network."
        help="The platform already records every evidence hash by itself. Your signature adds a second, personal record that the platform could not make in your name." actions={<><LinkButton to="/app/blockchain/transactions" icon={Activity}>Transactions</LinkButton><LinkButton to="/app/blockchain/contracts" icon={FileCode2}>Smart contracts</LinkButton></>} />
      {!overview.available && <Note tone="medium" className="mb-4"><strong className="text-ink">The blockchain functions are not available.</strong> {overview.problem}. The rest of the platform works as usual.</Note>}
      <div className="mb-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Tile label="Wallet" value={status} tone={status === 'Connected' ? 'text-signal' : address ? 'text-medium' : ''} detail={address ? shortAddress(address) : overview.may_link ? 'MetaMask' : 'Your role does not need one'} />
        <Tile label="Balance" value={balance === null ? '—' : `${formatEther(balance)} ${net?.currency ?? 'ETH'}`} detail="Test currency of this network, worth nothing outside" />
        <Tile label={manage ? 'Evidence registered by all' : 'Evidence you registered'} value={overview.totals.evidence} detail={`${count(overview.totals.custody, 'custody event')} signed`} />
        <Tile label="Verified evidence" value={overview.totals.verified_evidence} detail="Last check matched the blockchain" />
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="grid content-start gap-4"><Setup overview={overview} />{manage && <Approvals />}</div>
        <div className="grid content-start gap-4">
          <Card title="Network" description="Read from the node, not from a setting" action={<Badge tone={net ? 'signal' : 'critical'}>{net ? 'Online' : 'Offline'}</Badge>} data-testid="network-card">
            {net ? <><Facts items={[['Name', net.name], ['Chain ID', <span key="c" className="font-mono">{net.chain_id}</span>], ['Currency', net.currency], ['Newest block', `${net.height.toLocaleString('en-IN')}, ${formatTime(seconds(net.block_time))}`], ['RPC address for MetaMask', <CopyText key="r" value={net.rpc_url} label="RPC address" />], ['WebSocket', <CopyText key="w" value={net.ws_url} label="WebSocket address" />], ['First block', <CopyText key="g" value={net.genesis} label="first block" className="text-xs">{shortHash(net.genesis, 12)}</CopyText>], ['Block explorer', net.explorer_url ? <Explorer key="e" network={net} path="">Open Blockscout</Explorer> : 'Not running']]} /></> : <p className="text-sm text-muted">No node answered. The page tries again by itself.</p>}
          </Card>
          <Card title="Recent transactions" description={manage ? 'Of all people' : 'Yours'} action={<Link to="/app/blockchain/transactions" className="inline-flex items-center gap-1 text-[13px] text-cyan hover:underline">All<ArrowRight size={13} aria-hidden /></Link>} bodyClass="pt-2">
            <Loaded request={recent} rows={3}>{(page) => page.items.length ? <TxTable items={page.items} network={net} compact /> : <Empty icon={Blocks} title="No transactions yet">Open a piece of evidence and choose Register with MetaMask.</Empty>}</Loaded>
          </Card>
          <Note icon={ShieldCheck}>A wallet signature proves control of a wallet. It does not prove by itself who the person is. Only hashes and wallet addresses are on the blockchain, never files, names or case text.</Note>
        </div>
      </div>
    </>
  )
}

const KINDS = { '': 'All', evidence: 'Evidence registration', custody: 'Custody events', incident: 'Incident records', intel: 'Threat reports', intel_sharing: 'Report sharing' }
const STATES = { '': 'All', confirmed: 'Confirmed', submitted: 'Pending', prepared: 'Waiting for signature', rejected: 'Not sent', failed: 'Failed' }
export function Transactions() {
  const me = useMe()
  const { overview } = useWallet()
  const [filters, setFilters] = useState({ q: '', kind: '', status: '', mine: false })
  const [text, setText] = useState('')
  const [page, setPage] = useState(1)
  const set = (next: Partial<typeof filters>) => { setPage(1); setFilters((old) => ({ ...old, ...next })) }
  useEffect(() => {
    const timer = setTimeout(() => setFilters((old) => { if (old.q === text) return old; setPage(1); return { ...old, q: text } }), 250)
    return () => clearTimeout(timer)
  }, [text])
  const request = useApi<TxPage>(`/chain/transactions${query({ ...filters, mine: filters.mine || undefined, page })}`, 10_000)
  const manage = me.can('wallet.manage')
  return (
    <>
      <PageHeader title="Blockchain Transactions" crumbs={[CRUMB, ['Transactions']]} description={manage ? 'Every transaction that people signed with their wallets, with its result.' : 'Every transaction that you signed with your wallet, with its result.'} help="Select a transaction hash to read it directly from the blockchain." />
      <div className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]"><Input label={<span className="flex items-center gap-1.5"><Search size={13} aria-hidden />Search</span>} type="search" maxLength={100} value={text} onChange={(e) => setText(e.target.value)} placeholder="Reference, transaction hash or address" /><Select label="Type" value={filters.kind} onChange={(e) => set({ kind: e.target.value })} options={KINDS} /><Select label="Status" value={filters.status} onChange={(e) => set({ status: e.target.value })} options={STATES} />{manage && <Select label="Signed by" value={filters.mine ? '1' : ''} onChange={(e) => set({ mine: !!e.target.value })} options={{ '': 'Everybody', 1: 'Me' }} />}</div>
      <Loaded request={request} rows={6}>{(data) => (
        <Card bodyClass="pt-2" data-testid="transactions">{data.items.length ? <TxTable items={data.items} network={overview?.network ?? null} /> : <Empty icon={Blocks} title={text || filters.kind || filters.status ? 'No transaction matches' : 'No transactions yet'}>Automatic records of the platform are not listed here. You find them with each piece of evidence, and in the block explorer.</Empty>}
          <div className="mt-4 flex items-center justify-between text-[13px] text-muted"><span>{count(data.total, 'transaction')}</span><span className="flex items-center gap-3"><Button size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>Page {data.page} of {data.pages}<Button size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Next</Button></span></div></Card>
      )}</Loaded>
    </>
  )
}

interface ContractsPage { available: boolean; problem: string | null; network: ChainNetwork | null; contracts: ChainContract[]; administrator?: string }
export function Contracts() {
  const request = useApi<ContractsPage>('/chain/contracts', 30_000)
  return (
    <>
      <PageHeader title="Smart Contracts" crumbs={[CRUMB, ['Smart contracts']]} description="The programs on the blockchain that hold the records. Nobody can change a record in them, not even the platform." help="The status is checked now: the node is asked whether there is code at the address." />
      <Loaded request={request} rows={6}>{(data) => !data.available ? <Note tone="medium">{data.problem}.</Note> : (
        <div className="grid gap-4 lg:grid-cols-2">{data.contracts.map((c) => (
          <Card key={c.name} title={<span className="flex flex-wrap items-center gap-2.5">{c.name}<Badge tone={c.status === 'deployed' ? 'signal' : 'medium'}>{c.status === 'deployed' ? 'Deployed' : 'Not deployed yet'}</Badge></span>} description={c.purpose} data-contract={c.name}>
            <Facts items={[['Address', c.address ? <CopyText key="a" value={c.address} label="contract address" className="text-xs" /> : '—'], ['Network', data.network?.name], ['Version', `${c.version}${c.compiler ? `, Solidity ${c.compiler.split('+')[0]}` : ''}`], ['Deployed', c.block !== null && c.deployed_at ? `Block ${c.block.toLocaleString('en-IN')}, ${formatTime(c.deployed_at)}` : 'With the first record'], ...(c.tx ? [['Deployment', <TxLink key="t" hash={c.tx} />] as [string, ReactNode]] : []), ...(c.transactions !== null ? [['Confirmed transactions', c.transactions] as [string, ReactNode]] : [])]} />
            <details className="mt-4 rounded-lg border border-line px-3.5 py-2.5 text-sm"><summary className="cursor-pointer text-muted hover:text-ink">{count(c.operations.length, 'operation')}</summary><ul className="mt-3 grid gap-2">{c.operations.map((o) => <li key={o.name} className="flex items-start gap-3"><Badge tone={o.writes ? 'medium' : 'cyan'} className="w-14 shrink-0 justify-center">{o.writes ? 'Write' : 'Read'}</Badge><code className="min-w-0 font-mono text-[12.5px] break-words">{o.name}<span className="text-faint">({o.inputs.map((i) => `${i.type} ${i.name}`).join(', ')})</span></code></li>)}</ul></details>
            {c.address && data.network?.explorer_url && <a href={`${data.network.explorer_url}/address/${c.address}`} target="_blank" rel="noreferrer" className={cn(buttonStyle({ size: 'sm' }), 'mt-4')}><ExternalLink size={14} aria-hidden />Open in the explorer</a>}
          </Card>))}</div>
      )}</Loaded>
    </>
  )
}
