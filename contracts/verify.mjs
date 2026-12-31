// Lets the block explorer check the source of every contract against the blockchain. Needed once per network.
// Start the explorer first (docker compose --profile explorer up -d --wait explorer), then:
//   npm --prefix contracts ci   and   node contracts/verify.mjs
// Blockscout compiles the source itself, with the compiler from infra/explorer/Dockerfile.
import { readFileSync } from 'node:fs'
import { input } from './compile.mjs'
import { NAMES } from './settings.mjs'

const explorer = process.env.EXPLORER_URL ?? 'http://localhost:8083'
const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
const pause = () => new Promise((done) => setTimeout(done, 2000))
const get = async (path) => {
  const response = await fetch(`${explorer}/api/v2/${path}`)
  if (!response.ok && response.status !== 404) throw new Error(`${path}: ${response.status}`)
  return response.json()
}

// The same settings as in compile.mjs, otherwise the result differs from the deployed contract.
const known = NAMES.map((path) => {
  const name = path.split('/').pop()
  const { compiler, bytecode } = JSON.parse(read(`../backend/app/contracts/${name}.json`))
  return { path, name, bytecode, compiler: 'v' + compiler.replace(/\.Emscripten.*/, '') }
})

const { items } = await get('transactions?type=contract_creation')
// A creation transaction starts with the compiled contract, followed by its settings.
const created = items.flatMap((item) => {
  const contract = known.find((k) => item.raw_input?.replace(/^0x/, '').startsWith(k.bytecode.replace(/^0x/, '')))
  return item.created_contract && contract ? [{ ...contract, address: item.created_contract.hash }] : []
})
if (!created.length) {
  console.error('The explorer knows no contract yet. Record evidence first, or wait until it has read all blocks.')
  process.exit(1)
}

let failed = false
for (const { address, path, name, compiler } of created) {
  // Opening the address makes Blockscout load the contract code, which it cannot do for old blocks by itself.
  for (let i = 0; i < 15 && !(await get(`addresses/${address}`)).is_contract; i++) await pause()
  const isVerified = async () => (await get(`smart-contracts/${address}`)).is_verified === true
  if (!(await isVerified())) {
    const form = new FormData()
    form.set('compiler_version', compiler)
    form.set('contract_name', name)
    form.set('autodetect_constructor_args', 'true')
    form.set('license_type', 'none')
    form.set('files[0]', new Blob([JSON.stringify(input(path, ['abi', 'evm.bytecode.object', 'evm.deployedBytecode.object', 'metadata']))], { type: 'application/json' }), 'input.json')
    const response = await fetch(`${explorer}/api/v2/smart-contracts/${address}/verification/via/standard-input`, {
      method: 'POST',
      body: form,
    })
    console.log(`${address}: ${(await response.json()).message ?? response.status}`)
    for (let i = 0; i < 20 && !(await isVerified()); i++) await pause()
  }
  const verified = await isVerified()
  failed ||= !verified
  console.log(`${name} ${address}: ${verified ? 'the source matches the contract on the blockchain' : 'NOT verified'}`)
}
process.exit(failed ? 1 : 0)
