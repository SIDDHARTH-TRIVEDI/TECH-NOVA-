// Compiles the contracts into the JSON files the backend loads.
import { readFileSync, writeFileSync } from 'node:fs'
import solc from 'solc'
import { evmVersion, NAMES, optimizer } from './settings.mjs'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
export const load = (path) => read(path.startsWith('@') ? `node_modules/${path}` : path)

/** The compiler input for one contract, with every file it imports. */
export function input(name, selection) {
  const sources = {}
  const add = (path) => {
    if (sources[path]) return
    const content = load(path)
    sources[path] = { content }
    for (const [, found] of content.matchAll(/^\s*import\s[^;]*?["']([^"']+)["'];/gm)) add(found.startsWith('.') ? new URL(found, `file:///${path}`).pathname.slice(1) : found)
  }
  add(`${name}.sol`)
  return { language: 'Solidity', sources, settings: { evmVersion, optimizer, outputSelection: { '*': { '*': selection } } } }
}

if (process.argv[1]?.endsWith('compile.mjs')) {
  for (const name of NAMES) {
    const short = name.split('/').pop()
    const output = JSON.parse(solc.compile(JSON.stringify(input(name, ['abi', 'evm.bytecode.object']))))
    const errors = output.errors ?? []
    errors.forEach((error) => console.error(error.formattedMessage))
    if (errors.some((error) => error.severity === 'error')) process.exit(1)
    const { abi, evm } = output.contracts[`${name}.sol`][short]
    const target = new URL(`../backend/app/contracts/${short}.json`, import.meta.url)
    writeFileSync(target, JSON.stringify({ compiler: solc.version(), abi, bytecode: evm.bytecode.object }, null, 2) + '\n')
    console.log(`Compiled ${short}: ${evm.bytecode.object.length / 2} bytes, ${solc.version()}`)
  }
}
