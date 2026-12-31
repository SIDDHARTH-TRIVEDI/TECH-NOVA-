// MetaMask, through ethers.js. Nothing asks the wallet for anything until a person clicks. Keys and seed phrases never leave MetaMask.
import type { BrowserProvider } from 'ethers'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, change, get, refresh, useApi } from './api'
import { useMe } from './auth'
import type { ChainNetwork, ChainOverview, ChainTx, LinkedWallet, WalletRequest } from './types'

export interface Eip1193 {
  request: (call: { method: string; params?: unknown }) => Promise<unknown>
  on?: (event: string, listener: (...values: never[]) => void) => void
  removeListener?: (event: string, listener: (...values: never[]) => void) => void
  isMetaMask?: boolean
}
interface Announced { info: { rdns: string; name: string; icon: string }; provider: Eip1193 }

/** wrong: another chain ID.   other: the same chain ID, but not this network.   down: the wallet cannot reach its node. */
export type NetworkState = 'unknown' | 'right' | 'wrong' | 'other' | 'down'

const text = (reason: unknown): string => {
  const { shortMessage, message, info, error } = (reason ?? {}) as { shortMessage?: string; message?: string; info?: { error?: { message?: string } }; error?: { message?: string } }
  const cause = info?.error?.message ?? error?.message
  return (cause ? [cause] : [shortMessage, message]).filter(Boolean).join(' ')
}
const code = (reason: unknown): unknown => {
  const found = reason as { code?: unknown; info?: { error?: { code?: unknown } }; error?: { code?: unknown } } | null
  return found?.info?.error?.code ?? found?.error?.code ?? found?.code
}
export const declined = (reason: unknown) => [4001, 'ACTION_REJECTED'].includes(code(reason) as string) || (reason as { code?: unknown })?.code === 'ACTION_REJECTED'

/** MetaMask keeps the allowed accounts per network, and starts with none on a network that was just added. */
export const unauthorized = (reason: unknown) => code(reason) === 4100

/** What went wrong in the wallet, in words a person can act on. */
export function walletError(reason: unknown): ApiError {
  if (reason instanceof ApiError) return reason
  const words = text(reason)
  if (declined(reason)) return new ApiError(0, 'The request was declined in MetaMask. Nothing was sent.')
  if (unauthorized(reason)) return new ApiError(0, 'MetaMask does not let this site use your account on this network. Connect the wallet again.')
  if (code(reason) === -32002) return new ApiError(0, 'MetaMask is already waiting for your answer. Open it and finish or decline that request first.')
  if (code(reason) === 'INSUFFICIENT_FUNDS' || /insufficient funds/i.test(words)) return new ApiError(0, 'This wallet does not have enough ETH for the transaction. On this network the gas price is zero, so set the fee in MetaMask to 0.')
  if (/failed to fetch|network ?error|ECONNREFUSED|could not connect|RPC endpoint|disconnected|timeout|-32002/i.test(words)) return new ApiError(0, 'MetaMask cannot reach the blockchain node. Check that the network is running and that MetaMask uses its RPC address.')
  return new ApiError(0, `MetaMask reported a problem: ${words.slice(0, 200) || 'no details'}`)
}

export const hexChain = (id: number) => `0x${id.toString(16)}`
export const sameAddress = (a?: string | null, b?: string | null) => !!a && !!b && a.toLowerCase() === b.toLowerCase()
export const shortAddress = (address: string) => `${address.slice(0, 6)}…${address.slice(-4)}`
/** 1.5 from "1500000000000000000". Whole numbers stay exact. */
export function formatEther(wei: bigint, digits = 4): string {
  const whole = wei / 10n ** 18n
  const part = (wei % 10n ** 18n).toString().padStart(18, '0').slice(0, digits).replace(/0+$/, '')
  return part ? `${whole}.${part}` : wei > 0n && whole === 0n ? `<0.${'0'.repeat(digits - 1)}1` : `${whole}`
}
export function addChain(network: ChainNetwork) {
  return {
    chainId: hexChain(network.chain_id), chainName: network.name, nativeCurrency: { name: network.currency, symbol: network.currency, decimals: 18 },
    rpcUrls: [network.rpc_url], ...(network.explorer_url ? { blockExplorerUrls: [network.explorer_url] } : {}),
  }
}

/** MetaMask announces itself (EIP-6963), so another wallet in the same browser is never used by mistake. */
export function findMetaMask(found: (item: Announced) => void): () => void {
  const listen = (event: Event) => {
    const { detail } = event as CustomEvent<Announced>
    if (detail?.info?.rdns?.startsWith('io.metamask')) found(detail)
  }
  window.addEventListener('eip6963:announceProvider', listen)
  window.dispatchEvent(new Event('eip6963:requestProvider'))
  const old = (window as unknown as { ethereum?: Eip1193 }).ethereum
  if (old?.isMetaMask) found({ info: { rdns: 'io.metamask', name: 'MetaMask', icon: '/metamask-fox.svg' }, provider: old })
  return () => window.removeEventListener('eip6963:announceProvider', listen)
}

interface Wallet {
  overview?: ChainOverview; reload: () => void
  installed: boolean; icon: string; address: string | null; chainId: number | null; balance: bigint | null; network: NetworkState
  linked: LinkedWallet | null; matches: boolean; ready: boolean; problem: string | null
  connect: () => Promise<string>; disconnect: () => Promise<void>; switchNetwork: () => Promise<void>; addNetwork: () => Promise<void>
  link: () => Promise<void>; send: (request: WalletRequest) => Promise<string>
}
const Context = createContext<Wallet | null>(null)

export function WalletProvider({ children }: { children: ReactNode }) {
  const me = useMe()
  const remembered = `sentinel.wallet.${me.id}` // only that this person connected before, never an address or a key
  const { data: overview, reload } = useApi<ChainOverview>('/chain', 20_000)
  const [found, setFound] = useState<Announced>()
  const [address, setAddress] = useState<string | null>(null)
  const [chain, setChain] = useState<{ id: number; genesis: string | null } | null>(null)
  const [balance, setBalance] = useState<bigint | null>(null)
  const provider = found?.provider
  const target = overview?.network
  const targetId = target?.chain_id
  const height = target?.height

  useEffect(() => findMetaMask((item) => setFound((old) => (old?.provider === item.provider || old?.info.icon.startsWith('data:') ? old : item))), [])

  const readChain = useCallback(async (from: Eip1193) => {
    const id = Number(await from.request({ method: 'eth_chainId' }))
    // The first block tells networks with the same chain ID apart.
    const first = await from.request({ method: 'eth_getBlockByNumber', params: ['0x0', false] }).catch(() => null) as { hash?: string } | null
    setChain({ id, genesis: first?.hash ?? null })
    return { id, genesis: first?.hash ?? null }
  }, [])

  // Restores the last visit without a question: eth_accounts only answers when the site is already allowed.
  useEffect(() => {
    if (!provider) return
    const accounts = (list: string[]) => setAddress(localStorage.getItem(remembered) ? list[0] ?? null : null)
    const moved = () => { void readChain(provider).catch(() => setChain(null)) }
    if (localStorage.getItem(remembered)) {
      void provider.request({ method: 'eth_accounts' }).then((list) => accounts(list as string[]), () => undefined)
      moved()
    }
    provider.on?.('accountsChanged', accounts as never)
    provider.on?.('chainChanged', moved as never)
    return () => {
      provider.removeListener?.('accountsChanged', accounts as never)
      provider.removeListener?.('chainChanged', moved as never)
    }
  }, [provider, remembered, readChain])

  const network: NetworkState = !address || !chain || !target ? 'unknown' : chain.id !== target.chain_id ? 'wrong' : chain.genesis === null ? 'down' : chain.genesis === target.genesis ? 'right' : 'other'

  // The balance comes from the wallet's own node, again after every new block the platform reports.
  useEffect(() => {
    if (!provider || !address || network !== 'right') return
    let current = true
    const ask = (block: string) => provider.request({ method: 'eth_getBalance', params: [address, block] })
    // MetaMask keeps its answer for "latest" for up to 20 seconds. A block number is always asked anew.
    ask(height ? hexChain(height) : 'latest').catch(() => ask('latest')).then((value) => current && setBalance(BigInt(value as string)), () => current && setChain((old) => old && { ...old, genesis: null }))
    return () => { current = false }
  }, [provider, address, network, height])
  // A node that was away is asked again.
  useEffect(() => {
    if (!provider || network !== 'down') return
    const timer = setInterval(() => void readChain(provider).catch(() => undefined), 10_000)
    return () => clearInterval(timer)
  }, [provider, network, readChain])

  const ethers = useCallback(async (): Promise<BrowserProvider> => {
    if (!provider) throw new ApiError(0, 'MetaMask is not installed in this browser. Install it from metamask.io, then reload this page.')
    const { BrowserProvider } = await import('ethers')
    // Without a fixed network, ethers would wait forever for a node that does not answer.
    return targetId ? new BrowserProvider(provider as never, targetId, { staticNetwork: true }) : new BrowserProvider(provider as never)
  }, [provider, targetId])

  const connect = useCallback(async () => {
    try {
      const accounts = await (await ethers()).send('eth_requestAccounts', []) as string[]
      if (!accounts[0]) throw new ApiError(0, 'MetaMask did not share an account')
      localStorage.setItem(remembered, '1')
      setAddress(accounts[0])
      await readChain(provider!).catch(() => setChain(null))
      return accounts[0]
    } catch (reason) { throw walletError(reason) }
  }, [ethers, provider, readChain, remembered])

  const disconnect = useCallback(async () => {
    localStorage.removeItem(remembered)
    setAddress(null)
    setBalance(null)
    // Older versions cannot take the permission back. The site forgets the wallet either way.
    await provider?.request({ method: 'wallet_revokePermissions', params: [{ eth_accounts: {} }] }).catch(() => undefined)
  }, [provider, remembered])

  const addNetwork = useCallback(async () => {
    if (!target) throw new ApiError(0, 'The blockchain network is not running, so there is nothing to add')
    try {
      await (await ethers()).send('wallet_addEthereumChain', [addChain(target)])
      await readChain(provider!)
    } catch (reason) { throw walletError(reason) }
  }, [ethers, provider, readChain, target])

  const switchNetwork = useCallback(async () => {
    if (!target) throw new ApiError(0, 'The blockchain network is not running')
    if (chain?.id !== target.chain_id) {
      try {
        await (await ethers()).send('wallet_switchEthereumChain', [{ chainId: hexChain(target.chain_id) }])
        const now = await readChain(provider!)
        if (now.id === target.chain_id && now.genesis === target.genesis) return
      } catch (reason) {
        if (declined(reason)) throw walletError(reason)
        // 4902: MetaMask does not know this network yet
      }
    }
    await addNetwork()
  }, [addNetwork, chain, ethers, provider, readChain, target])

  // Asks for the account on this network once, if MetaMask refuses it there, and then repeats the request.
  const allowed = useCallback(async <T,>(action: () => Promise<T>): Promise<T> => {
    try { return await action() } catch (reason) {
      if (!unauthorized(reason)) throw reason
      await provider!.request({ method: 'wallet_requestPermissions', params: [{ eth_accounts: {} }] })
      return await action()
    }
  }, [provider])

  const linked = overview?.wallet ?? null
  const matches = sameAddress(address, linked?.address)

  const link = useCallback(async () => {
    const account = address ?? await connect()
    const challenge = await change<{ id: string; message: string }>('POST', '/wallets/challenge', { address: account }, true)
    let signature: string
    try { const signer = await (await ethers()).getSigner(account); signature = await allowed(() => signer.signMessage(challenge.message)) } catch (reason) { throw walletError(reason) }
    await change('POST', '/wallets', { challenge_id: challenge.id, signature })
  }, [address, allowed, connect, ethers])

  const send = useCallback(async (request: WalletRequest) => {
    try {
      const signer = await (await ethers()).getSigner(request.from)
      return await allowed(() => signer.sendUncheckedTransaction({ to: request.to, data: request.data, value: 0n, gasLimit: BigInt(request.gas), gasPrice: 0n, chainId: targetId }))
    } catch (reason) { throw walletError(reason) }
  }, [allowed, ethers, targetId])

  const problem = !overview ? 'Loading' : !overview.available ? overview.problem : !linked ? 'Link your wallet first' : linked.status === 'pending' ? 'An administrator still has to approve your wallet'
    : !linked.ready ? 'The smart contract is being told about your wallet' : !provider ? 'MetaMask is not installed in this browser' : !address ? 'Connect MetaMask first'
      : !matches ? `MetaMask shows ${shortAddress(address)}, but your linked wallet is ${shortAddress(linked.address)}. Choose that account in MetaMask`
        : network === 'right' ? null : network === 'down' ? 'MetaMask cannot reach the blockchain node' : 'MetaMask is on another network'

  const value = useMemo<Wallet>(() => ({
    overview, reload, installed: !!provider, icon: found?.info.icon ?? '/metamask-fox.svg', address, chainId: chain?.id ?? null, balance: address && network === 'right' ? balance : null, network,
    linked, matches, ready: !problem, problem, connect, disconnect, switchNetwork, addNetwork, link, send,
  }), [overview, reload, provider, found, address, chain, balance, network, linked, matches, problem, connect, disconnect, switchNetwork, addNetwork, link, send])
  return <Context value={value}>{children}</Context>
}

export function useWallet(): Wallet {
  const value = useContext(Context)
  if (!value) throw new Error('useWallet needs a WalletProvider')
  return value
}

export type Stage = 'preparing' | 'wallet' | 'waiting' | 'confirmed' | 'failed'
export interface Signing { stage: Stage; tx?: ChainTx; error?: string }
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Prepare on the server, approve in MetaMask, wait for the block. The last word always comes from the server. */
export function useSigning() {
  const { send } = useWallet()
  const [signing, setSigning] = useState<Signing | null>(null)
  const running = useRef(false)
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const show = useCallback((next: Signing | null) => { if (alive.current) setSigning(next) }, [])

  const sign = useCallback(async (path: string, body?: object): Promise<ChainTx | null> => {
    if (running.current) return null
    running.current = true
    show({ stage: 'preparing' })
    let tx: ChainTx | undefined
    try {
      tx = await change<ChainTx>('POST', path, body, true)
      if (tx.request) {
        show({ stage: 'wallet', tx })
        let hash: string
        try { hash = await send(tx.request) } catch (reason) {
          const { message } = walletError(reason)
          await change('POST', `/chain/transactions/${tx.id}/not-sent`, { reason: message.slice(0, 200) }).catch(() => undefined)
          throw reason
        }
        show({ stage: 'waiting', tx: { ...tx, tx_hash: hash } })
        // The transaction is on its way now. If this report gets lost, the server finds it on the blockchain by itself.
        for (let attempt = 0; attempt < 4; attempt++) {
          try { tx = await change<ChainTx>('POST', `/chain/transactions/${tx.id}/submitted`, { tx_hash: hash }, true); break } catch (reason) {
            if (reason instanceof ApiError && reason.status) throw reason
            await pause(1500)
          }
        }
      }
      for (let turn = 0; turn < 120 && ['prepared', 'submitted'].includes(tx.status); turn++) {
        await pause(turn < 30 ? 700 : 2000)
        tx = await get<ChainTx>(`/chain/transactions/${tx.id}`).catch(() => tx!)
      }
      if (tx.status === 'confirmed') show({ stage: 'confirmed', tx })
      else show({ stage: tx.status === 'submitted' ? 'waiting' : 'failed', tx, error: tx.error ?? (tx.status === 'submitted' ? 'The network is slow. The transaction stays in your list and is checked again automatically.' : undefined) })
      return tx
    } catch (reason) {
      show({ stage: 'failed', tx, error: walletError(reason).message })
      return null
    } finally {
      running.current = false
      refresh()
    }
  }, [send, show])
  return { signing, sign, busy: !!signing && ['preparing', 'wallet', 'waiting'].includes(signing.stage) && !signing.error, clear: useCallback(() => setSigning(null), []) }
}
