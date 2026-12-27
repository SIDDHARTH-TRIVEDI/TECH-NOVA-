// Lets the block explorer check EvidenceRegistry.sol against the contract on the blockchain. Needed once per network.
// Start the explorer first (docker compose --profile explorer up -d --wait explorer), then: node contracts/verify.mjs
// Blockscout compiles the source itself, with the compiler from infra/explorer/Dockerfile.
import { readFileSync } from 'node:fs'

const explorer = process.env.EXPLORER_URL ?? 'http://localhost:8083'
const name = 'EvidenceRegistry'
const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
const pause = () => new Promise((done) => setTimeout(done, 2000))
const get = async (path) => {
  const response = await fetch(`${explorer}/api/v2/${path}`)
  if (!response.ok && response.status !== 404) throw new Error(`${path}: ${response.status}`)
  return response.json()
}

// The same settings as in compile.mjs, otherwise the result differs from the deployed contract.
const input = {
  language: 'Solidity',
  sources: { [`${name}.sol`]: { content: read(`${name}.sol`) } },
  settings: {
    evmVersion: 'london',
    optimizer: { enabled: true, runs: 200 },
    outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object', 'evm.deployedBytecode.object', 'metadata'] } },
  },
}
const compiler = 'v' + JSON.parse(read(`../backend/app/contracts/${name}.json`)).compiler.replace(/\.Emscripten.*/, '')

const { items } = await get('transactions?type=contract_creation')
const addresses = items.map((item) => item.created_contract?.hash).filter(Boolean)
if (!addresses.length) {
  console.error('The explorer knows no contract yet. Record evidence first, or wait until it has read all blocks.')
  process.exit(1)
}

let failed = false
for (const address of addresses) {
  // Opening the address makes Blockscout load the contract code, which it cannot do for old blocks by itself.
  for (let i = 0; i < 15 && !(await get(`addresses/${address}`)).is_contract; i++) await pause()
  const isVerified = async () => (await get(`smart-contracts/${address}`)).is_verified === true
  if (!(await isVerified())) {
    const form = new FormData()
    form.set('compiler_version', compiler)
    form.set('contract_name', name)
    form.set('autodetect_constructor_args', 'true')
    form.set('license_type', 'none')
    form.set('files[0]', new Blob([JSON.stringify(input)], { type: 'application/json' }), 'input.json')
    const response = await fetch(`${explorer}/api/v2/smart-contracts/${address}/verification/via/standard-input`, {
      method: 'POST',
      body: form,
    })
    console.log(`${address}: ${(await response.json()).message ?? response.status}`)
    for (let i = 0; i < 20 && !(await isVerified()); i++) await pause()
  }
  const verified = await isVerified()
  failed ||= !verified
  console.log(`${address}: ${verified ? 'the source matches the contract on the blockchain' : 'NOT verified'}`)
}
process.exit(failed ? 1 : 0)
