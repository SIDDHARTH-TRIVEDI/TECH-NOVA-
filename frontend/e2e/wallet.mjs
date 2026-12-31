// The wallet functions with the real MetaMask extension and a wallet made for this run. Needs demo mode.
//   npm run e2e:wallet -- investigator    connect, network, link, evidence, verification, custody, explorer
//   npm run e2e:wallet -- officer         incidents, threat reports, wallets without rights
//   npm run e2e:wallet -- outage          the node goes away and comes back. Needs NODE_CONTAINER
// METAMASK is the folder of the unpacked extension (github.com/MetaMask/metamask-extension/releases). It adds records, so use a test installation.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { chromium } from 'playwright-core'
import { Contract, Interface, JsonRpcProvider, Wallet } from 'ethers'
import { startMetaMask } from './metamask.mjs'

const base = process.env.BASE_URL ?? 'http://localhost:8080'
const password = process.env.DEMO_PASSWORD ?? 'Sentinel@Demo2026'
const part = process.argv[2] ?? 'investigator'
const abi = (name) => JSON.parse(readFileSync(new URL(`../../backend/app/contracts/${name}.json`, import.meta.url))).abi
const started = Date.now()
let current = 'start'
const pass = (text) => console.log(`PASS  ${((Date.now() - started) / 1000).toFixed(0).padStart(3)} s  ${text}`)
const step = async (text, work) => { current = text; const result = await work(); pass(text); return result }
const until = async (what, check, seconds = 30) => {
  for (const end = Date.now() + seconds * 1000; Date.now() < end; await new Promise((r) => setTimeout(r, 500))) { const found = await check(); if (found) return found }
  throw new Error(`Timed out: ${what}`)
}

async function signIn(context, role) {
  const api = async (method, path, data, expected = 200) => {
    const reply = await context.request.fetch(`${base}/api${path}`, { method, data, headers: { Origin: base } })
    if (expected) assert.equal(Math.floor(reply.status() / 100), Math.floor(expected / 100), `${method} ${path}: ${reply.status()} ${(await reply.text()).slice(0, 300)}`)
    return { status: reply.status(), data: await reply.json().catch(() => null) }
  }
  await api('POST', '/auth/login', { email: `${role}@sentinel.demo`, password })
  await api('POST', '/auth/onboarded', undefined, 0)
  return api
}

const phrase = Wallet.createRandom().mnemonic.phrase
const own = Wallet.fromPhrase(phrase).address
const role = { investigator: 'police', officer: 'officer', outage: 'hospital' }[part]
const metamask = await startMetaMask(process.env.METAMASK, phrase, { headless: !process.env.HEADED })
const office = await chromium.launch({ channel: 'chromium' })
const problems = []
let page, failed = false
try {
  const adminContext = await office.newContext({ viewport: { width: 1366, height: 900 } })
  const [api, admin] = await Promise.all([signIn(metamask.context, role), signIn(adminContext, 'admin')])
  page = await metamask.context.newPage()
  page.setDefaultTimeout(15_000)
  page.on('pageerror', (e) => problems.push(`page error: ${e.message}`))
  const old = (await api('GET', '/chain')).data.wallet
  if (old) await api('POST', `/wallets/${old.id}/revoke`)
  const { network } = (await api('GET', '/chain')).data
  const node = new JsonRpcProvider(network.rpc_url, network.chain_id, { staticNetwork: true })
  const contracts = Object.fromEntries((await api('GET', '/chain/contracts')).data.contracts.map((c) => [c.name, c.address]))
  const setup = page.getByTestId('wallet-setup')
  const shows = (text, where = page) => where.getByText(text).first().waitFor()

  await step('opening the page asks MetaMask for nothing', async () => {
    await page.goto(`${base}/app/blockchain`)
    await shows('Not connected')
    assert.equal(await metamask.question(1), null)
  })
  await step('MetaMask connects after a click', async () => {
    await setup.getByRole('button', { name: 'Connect MetaMask' }).click()
    await metamask.answer(true)
    await shows(own.toLowerCase(), setup)
  })
  await step('the wrong network is recognized', () => shows(/This platform uses/, setup))
  await step('MetaMask adds the Besu network and switches to it', async () => {
    await setup.getByRole('button', { name: 'Switch network' }).click()
    assert.match((await metamask.answer(true)).join(), /Sentinel Core Besu Testnet/)
    await shows(/Both have the same first block/, setup)
  })

  const link = async () => {
    await setup.getByRole('button', { name: 'Link this wallet' }).click()
    const asked = (await metamask.answer(true)).join('\n')
    assert.match(asked, /Link this wallet to your SENTINEL CORE account|Sign-in request|Signature request/)
    return until('the wallet is linked', async () => (await api('GET', '/chain')).data.wallet)
  }

  if (part === 'investigator') {
    await step('a signature links the wallet, which then waits for approval', async () => assert.equal((await link()).status, 'pending'))
    await step('an administrator approves it on the same page', async () => {
      const desk = await adminContext.newPage()
      await desk.goto(`${base}/app/blockchain`)
      await desk.getByTestId('wallet-approvals').locator('li', { hasText: own.toLowerCase() }).getByRole('button', { name: 'Approve' }).click()
      await until('the contract knows the wallet', async () => (await api('GET', '/chain')).data.wallet.ready, 45)
      await desk.close()
    })
    await step('the balance equals the one on the node', async () => {
      const wei = await until('test ETH arrives', () => node.getBalance(own))
      await page.reload()
      await shows(`${Number(wei) / 1e18} ETH`)
    })

    const bytes = Buffer.from(`Synthetic evidence for a wallet test, ${randomBytes(12).toString('hex')}\n`)
    const sha256 = createHash('sha256').update(bytes).digest('hex')
    const id = await step('an upload is hashed and registered through MetaMask', async () => {
      await page.goto(`${base}/app/evidence`)
      await page.getByRole('button', { name: 'Add evidence' }).first().click()
      const form = page.getByRole('dialog')
      await form.locator('input[type=file]').setInputFiles({ name: 'synthetic-wallet-test.txt', mimeType: 'text/plain', buffer: bytes })
      await form.getByLabel('Description').fill('Synthetic file, wallet test')
      assert.ok(await form.getByLabel(/Also register it/).isChecked())
      await form.getByRole('button', { name: 'Encrypt and register' }).click()
      await page.waitForURL(/evidence\/[0-9a-f-]{36}/)
      await metamask.answer(true)
      await page.getByTestId('wallet-registration').getByText('Registered', { exact: true }).waitFor({ timeout: 30_000 })
      return page.url().match(/[0-9a-f-]{36}/)[0]
    })
    const state = (await api('GET', `/chain/evidence/${id}`)).data
    const hash = state.transaction.tx_hash
    await step('the smart contract itself holds this hash and this wallet', async () => {
      const registry = new Contract(contracts.EvidenceRegistryV2, abi('EvidenceRegistryV2'), node)
      const receipt = await node.getTransactionReceipt(hash)
      assert.equal(receipt.status, 1)
      assert.equal(receipt.from, own)
      assert.equal(receipt.blockNumber, state.transaction.block)
      const event = receipt.logs.map((l) => registry.interface.parseLog(l)).find(Boolean)
      assert.ok(JSON.stringify(event.args, (_, v) => (typeof v === 'bigint' ? `${v}` : v)).includes(sha256))
    })
    await step('the same evidence cannot be registered twice', async () => assert.equal((await api('POST', `/chain/evidence/${id}/prepare`, undefined, 0)).status, 409))
    await step('the original is VERIFIED, a changed copy is TAMPERED', async () => {
      await page.getByRole('button', { name: 'Verify the original' }).click()
      await page.getByText('VERIFIED', { exact: true }).first().waitFor()
      await page.locator('label', { hasText: 'Check a file you have' }).locator('input').setInputFiles({ name: 'copy.txt', mimeType: 'text/plain', buffer: Buffer.concat([bytes, Buffer.from('x')]) })
      await page.getByText('TAMPERED', { exact: true }).first().waitFor()
    })
    const sign = page.getByRole('button', { name: /^Sign my .* with MetaMask$/ })
    await step('a declined request changes nothing on the blockchain', async () => {
      const count = await node.getTransactionCount(own)
      await sign.click()
      await metamask.answer(false)
      await shows(/The request was declined in MetaMask/)
      assert.equal(await node.getTransactionCount(own), count)
      assert.equal((await api('GET', '/chain/transactions?size=1')).data.items[0].status, 'rejected')
      assert.ok(!Object.values((await api('GET', `/chain/evidence/${id}`)).data.events).some((e) => e.recorded))
    })
    await step('custody events are signed afterwards', async () => {
      await sign.click()
      await metamask.answer(true)
      await until('the events are on the blockchain', async () => Object.values((await api('GET', `/chain/evidence/${id}`)).data.events).some((e) => e.recorded))
      await page.getByText('Wallet signed').first().waitFor()
    })
    await step('the page shows the transaction with its block and gas', async () => {
      await page.goto(`${base}/app/blockchain/transactions`)
      await page.getByTestId('transactions').getByRole('button', { name: hash.slice(0, 8) }).first().click()
      await page.getByRole('dialog').getByText(hash).first().waitFor()
      await page.getByRole('dialog').getByText('Success').first().waitFor()
    })
    if (network.explorer_url) await step('the block explorer shows the same transaction', async () => {
      const found = await until('the explorer has it', async () => { const r = await fetch(`${network.explorer_url}/api/v2/transactions/${hash}`); return r.ok && r.json() }, 40)
      assert.equal(found.from.hash.toLowerCase(), own.toLowerCase())
      assert.equal(found.status, 'ok')
    })
    else console.log('SKIP         the block explorer is not running')
    await step('disconnecting forgets the wallet', async () => {
      await page.goto(`${base}/app/blockchain`)
      await setup.getByRole('button', { name: 'Disconnect' }).click()
      await shows('Not connected')
      await page.reload()
      await shows('Not connected')
    })
  }

  if (part === 'officer') {
    await step('a signature by another wallet is refused', async () => {
      const { data } = await api('POST', '/wallets/challenge', { address: own })
      const reply = await api('POST', '/wallets', { challenge_id: data.id, signature: await Wallet.createRandom().signMessage(data.message) }, 0)
      assert.equal(Math.floor(reply.status / 100), 4)
    })
    await step('a signature links the wallet, an administrator approves it', async () => {
      const { id } = await link()
      await admin('POST', `/wallets/${id}/approve`)
      await until('the contract knows the wallet', async () => (await api('GET', '/chain')).data.wallet.ready, 45)
    })
    await step('a wallet without rights is refused by the contract', async () => {
      const registry = new Interface(abi('EvidenceRegistryV2'))
      const data = registry.encodeFunctionData('registerEvidence', [randomBytes(32), randomBytes(32)])
      for (const from of [Wallet.createRandom().address, own]) { // an officer may not register evidence either
        const refusal = await node.call({ from, to: contracts.EvidenceRegistryV2, data }).then(() => null, (e) => registry.parseError(e.data)?.name)
        assert.equal(refusal, 'NotAuthorized')
      }
    })
    const synthetic = { title: 'Synthetic wallet test', category: 'phishing', severity: 'medium' }
    const record = page.getByTestId('incident-registration')
    const incident = await step('an incident is registered', async () => {
      const { data } = await api('POST', '/incidents', { ...synthetic, description: 'Invented for a wallet test. Nothing happened.', state: 'Gujarat', occurred_at: new Date().toISOString() })
      await page.goto(`${base}/app/incidents/${data.id}`)
      await record.getByRole('button', { name: 'Register with MetaMask' }).click()
      await metamask.answer(true)
      await record.getByText('VERIFIED', { exact: true }).waitFor({ timeout: 30_000 })
      return data
    })
    await step('a change becomes a second version and the first one stays', async () => {
      await api('PATCH', `/incidents/${incident.id}`, { severity: 'high' })
      await page.reload()
      await record.getByRole('button', { name: 'Record version 2' }).click()
      await metamask.answer(true)
      const versions = await until('both versions are on the blockchain', async () => { const v = (await api('GET', `/chain/incidents/${incident.id}`)).data.versions; return v.length === 2 && v })
      assert.deepEqual(versions.map((v) => [v.severity, v.intact]), [['medium', true], ['high', true]])
      assert.notEqual(versions[0].hash, versions[1].hash)
    })
    const report = page.getByTestId('intel-registration')
    const intel = await step('a threat report is registered', async () => {
      const { data } = await api('POST', '/intel', { ...synthetic, text: 'Invented for a wallet test. Block secure-login.example.', scope: 'all', tlp: 'green' })
      await page.goto(`${base}/app/sharing?open=${data.id}`)
      await page.getByRole('dialog').getByRole('button', { name: 'Open' }).click()
      await report.getByRole('button', { name: 'Register with MetaMask' }).click()
      await metamask.answer(true)
      await report.getByText('VERIFIED', { exact: true }).waitFor({ timeout: 30_000 })
      return data
    })
    await step('sharing it is recorded without naming anybody', async () => {
      await report.getByRole('button', { name: /^Record / }).first().click()
      await metamask.answer(true)
      const [event] = await until('the event is on the blockchain', async () => { const { sharing } = (await api('GET', `/chain/intel/${intel.id}`)).data; return sharing.length && sharing })
      assert.deepEqual(Object.keys(event).sort(), ['at', 'detail_hash', 'type'])
    })
  }

  if (part === 'outage') {
    const docker = (command) => execFileSync('docker', [command, process.env.NODE_CONTAINER], { stdio: 'pipe' })
    const { id } = await link()
    await admin('POST', `/wallets/${id}/approve`)
    await until('the contract knows the wallet', async () => (await api('GET', '/chain')).data.wallet.ready, 45)
    const { data } = await api('POST', '/incidents', { title: 'Synthetic outage test', description: 'Invented for a wallet test. Nothing happened.', category: 'phishing', severity: 'low', state: 'Gujarat', occurred_at: new Date().toISOString() })
    await page.goto(`${base}/app/incidents/${data.id}`)
    const record = page.getByTestId('incident-registration')
    const sign = record.getByRole('button', { name: 'Register with MetaMask' })
    await until('the wallet is ready', () => sign.isEnabled())
    try {
      docker('stop')
      await step('without the node, the page says so and nobody can sign', async () => {
        await record.getByText(/MetaMask cannot reach the blockchain node/).waitFor({ timeout: 60_000 })
        assert.ok(await sign.isDisabled())
      })
      await step('nothing was recorded', async () => {
        assert.equal((await api('GET', `/chain/incidents/${data.id}`)).data.status, 'not_registered')
        assert.equal((await api('GET', '/chain/transactions?size=50')).data.items.filter((t) => t.link.includes(data.id)).length, 0)
      })
    } finally { docker('start') }
    await step('after the node is back, the same record is signed', async () => {
      await until('the page recovers', () => sign.isEnabled(), 60)
      await sign.click()
      await metamask.answer(true)
      await record.getByText('VERIFIED', { exact: true }).waitFor({ timeout: 40_000 })
    })
  }
  assert.deepEqual(problems, [])
} catch (error) {
  failed = true
  console.log(`FAIL  ${current}\n      ${String(error.message).split('\n').slice(0, 8).join('\n      ')}`)
  if (process.env.SHOTS) for (const [i, p] of metamask.context.pages().entries()) await p.screenshot({ path: `${process.env.SHOTS}/${part}-${i}.png` }).catch(() => undefined)
}
await Promise.all([metamask.stop(), office.close()])
console.log(failed ? `${part}: failed` : `${part}: everything passed`)
process.exit(failed ? 1 : 0)
