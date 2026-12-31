// A small test blockchain inside the test process (EthereumJS, pure JavaScript), with the rules of our Besu network.
import { readFileSync } from 'node:fs'
import { Common, Hardfork, Mainnet } from '@ethereumjs/common'
import { createEVM } from '@ethereumjs/evm'
import { createAddressFromString, hexToBytes } from '@ethereumjs/util'
import { concat, getAddress, hexlify, Interface } from 'ethers'
import { evmVersion } from '../settings.mjs'

const common = new Common({ chain: Mainnet, hardfork: Hardfork[evmVersion[0].toUpperCase() + evmVersion.slice(1)] })
const evm = await createEVM({ common })
let time = 1_800_000_000n

async function execute(from, to, data, value = 0n) {
  time += 2n
  const header = { number: time / 2n, timestamp: time, coinbase: createAddressFromString(from), difficulty: 1n, prevRandao: new Uint8Array(32), gasLimit: 30_000_000n, baseFeePerGas: 0n, getBlobGasPrice: () => 0n }
  const { execResult, createdAddress } = await evm.runCall({ caller: createAddressFromString(from), to: to && createAddressFromString(to), data: hexToBytes(data), value, gasLimit: 30_000_000n, skipBalance: true, block: { header } })
  await evm.journal.cleanup()
  const returned = hexlify(execResult.returnValue)
  if (execResult.exceptionError) throw Object.assign(new Error(execResult.exceptionError.error), { data: returned })
  return { returned, logs: execResult.logs ?? [], createdAddress, gas: execResult.executionGasUsed }
}

// The engine handles one call at a time, like a block.
let last = Promise.resolve()
const run = (...call) => (last = last.catch(() => undefined).then(() => execute(...call)))

/** Puts a compiled contract on the chain. contract.connect(wallet).method(...) returns the value of a reading method, or the events of a changing one. */
export async function deploy(name, from, ...values) {
  const { abi, bytecode } = JSON.parse(readFileSync(new URL(`../../backend/app/contracts/${name}.json`, import.meta.url), 'utf8'))
  const api = new Interface(abi)
  const target = getAddress((await run(from, undefined, concat([`0x${bytecode}`, api.encodeDeploy(values)]))).createdAddress.toString())
  const connect = (wallet) => new Proxy({ target, interface: api, connect, pay: (value) => run(wallet, target, '0x', value) }, {
    get: (own, method) => own[method] ?? (method === 'then' ? undefined : async (...args) => {
      const { returned, logs } = await run(wallet, target, api.encodeFunctionData(method, args))
      if (api.getFunction(method).constant) { const result = api.decodeFunctionResult(method, returned); return result.length === 1 ? result[0] : result }
      return logs.filter(([address]) => getAddress(hexlify(address)) === target).map(([, topics, data]) => api.parseLog({ topics: topics.map((t) => hexlify(t)), data: hexlify(data) })).map((e) => ({ name: e.name, ...e.args.toObject() }))
    }),
  })
  return connect(from)
}
