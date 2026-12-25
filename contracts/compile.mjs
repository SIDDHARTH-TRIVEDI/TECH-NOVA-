// Compiles EvidenceRegistry.sol into the JSON file the backend loads.
import { readFileSync, writeFileSync } from 'node:fs'
import solc from 'solc'

const name = 'EvidenceRegistry'
const source = readFileSync(new URL(`${name}.sol`, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
const output = JSON.parse(
  solc.compile(
    JSON.stringify({
      language: 'Solidity',
      sources: { [`${name}.sol`]: { content: source } },
      settings: {
        evmVersion: 'london', // must match the forks enabled in infra/besu/network-config.json
        optimizer: { enabled: true, runs: 200 },
        outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object'] } },
      },
    }),
  ),
)

const errors = output.errors ?? []
errors.forEach((error) => console.error(error.formattedMessage))
if (errors.some((error) => error.severity === 'error')) process.exit(1)

const { abi, evm } = output.contracts[`${name}.sol`][name]
const target = new URL(`../backend/app/contracts/${name}.json`, import.meta.url)
writeFileSync(target, JSON.stringify({ compiler: solc.version(), abi, bytecode: evm.bytecode.object }, null, 2) + '\n')
console.log(`Compiled ${name} with ${solc.version()}`)
