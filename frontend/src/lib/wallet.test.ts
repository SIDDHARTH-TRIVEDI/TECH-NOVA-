import { describe, expect, it } from 'vitest'
import { ApiError } from './api'
import { addChain, declined, formatEther, hexChain, sameAddress, walletError } from './wallet'

const network = { name: 'Test', currency: 'ETH', chain_id: 1337, genesis: '0x1', rpc_url: 'http://localhost:8555', ws_url: '', explorer_url: null, height: 1, block_time: 1 }

describe('wallet', () => {
  it('shows a balance without rounding it up', () => {
    expect(formatEther(10n ** 18n)).toBe('1')
    expect(formatEther(1_500_000_000_000_000_000n)).toBe('1.5')
    expect(formatEther(1_999_999_999_999_999_999n)).toBe('1.9999')
    expect(formatEther(0n)).toBe('0')
    expect(formatEther(1n)).toBe('<0.0001')
  })
  it('takes the network from what the server read', () => {
    expect(addChain(network)).toEqual({ chainId: '0x539', chainName: 'Test', nativeCurrency: { name: 'ETH', symbol: 'ETH', decimals: 18 }, rpcUrls: ['http://localhost:8555'] })
    expect(addChain({ ...network, explorer_url: 'http://localhost:8083' }).blockExplorerUrls).toEqual(['http://localhost:8083'])
    expect(hexChain(31337)).toBe('0x7a69')
  })
  it('compares addresses without their checksum', () => {
    expect(sameAddress('0xAb', '0xaB')).toBe(true)
    expect(sameAddress(null, null)).toBe(false)
  })
  it('explains what went wrong', () => {
    expect(declined({ code: 4001 })).toBe(true)
    expect(declined({ code: 'ACTION_REJECTED' })).toBe(true)
    expect(walletError({ code: 4001, message: 'User denied' }).message).toContain('declined')
    expect(walletError({ code: 'INSUFFICIENT_FUNDS' }).message).toContain('enough ETH')
    expect(walletError({ code: 'UNKNOWN_ERROR', info: { error: { code: -32603, message: 'Failed to fetch' } } }).message).toContain('cannot reach')
    // Refused for the account, not a network problem
    expect(walletError({ code: 'UNKNOWN_ERROR', shortMessage: 'could not coalesce error', error: { code: 4100, message: 'Not authorized' } }).message).toContain('does not let this site')
    expect(walletError({ code: 'UNKNOWN_ERROR', shortMessage: 'could not coalesce error', error: { code: -32603, message: 'nonce too low' } }).message).toContain('nonce too low')
    expect(walletError({ code: -32002 }).message).toContain('already waiting')
    const own = new ApiError(409, 'Already registered')
    expect(walletError(own)).toBe(own)
  })
})
