// Drives the running app in a real browser, one person per flow. Needs demo mode and Google Chrome.
//   npm run e2e                                  the app on http://127.0.0.1:5173
//   BASE_URL=http://localhost:8080 npm run e2e   the Docker setup
// The last flow resets the demo data, so do not point this at records you want to keep.
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright-core'

const baseURL = process.env.BASE_URL ?? 'http://127.0.0.1:5173'
const password = process.env.DEMO_PASSWORD ?? 'Sentinel@Demo2026'
const only = process.argv[2]
const stamp = Date.now().toString(36)
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? 'chrome', headless: !process.env.HEADED })
const results = []

/** Opens a browser for one person and fails the flow when a page logs an error or a request fails unexpectedly. */
async function person(role, problems) {
  const context = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 }, acceptDownloads: true })
  if (role) {
    const reply = await context.request.post('/api/auth/login', { data: { email: `${role}@sentinel.demo`, password } })
    assert.equal(reply.status(), 200, `sign-in for ${role}: ${await reply.text()}`)
    await context.request.post('/api/auth/onboarded')
  }
  const page = await context.newPage()
  page.setDefaultTimeout(12_000)
  page.on('pageerror', (e) => problems.push(`page error: ${e.message}`))
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && problems.push(`console: ${m.text().slice(0, 200)}`))
  const button = (name, exact = true) => page.getByRole('button', { name, exact })
  const see = (text) => page.getByText(text).first().waitFor()
  const dialog = page.getByRole('dialog')
  return { page, context, button, see, dialog }
}

async function saved(page, action) {
  const [file] = await Promise.all([page.waitForEvent('download'), action()])
  return readFile(await file.path())
}

async function flow(name, work) {
  if (only && !name.includes(only)) return
  const started = Date.now()
  const problems = []
  const people = []
  try {
    await work(async (role) => { const p = await person(role, problems); people.push(p); return p })
    assert.deepEqual(problems, [])
    results.push(true)
    console.log(`PASS  ${name}  ${((Date.now() - started) / 1000).toFixed(1)} s`)
  } catch (error) {
    results.push(false)
    console.log(`FAIL  ${name}\n      ${String(error.message).split('\n').slice(0, 8).join('\n      ')}`)
    if (process.env.SHOTS) await Promise.all(people.map((p, i) => p.page.screenshot({ path: `${process.env.SHOTS}/fail-${name.replace(/\W+/g, '-')}-${i}.png` }).catch(() => {})))
  } finally {
    await Promise.all(people.map((p) => p.context.close()))
  }
}

const first = [
  ['sign-in, welcome tour, search and sign-out', async (as) => {
    const { page, button, see, dialog } = await as(null)
    await page.goto('/app/incidents')
    await page.waitForURL('**/login')
    await page.getByLabel('Email').fill('analyst@sentinel.demo')
    await page.getByLabel('Password').fill('wrong-password')
    await button('Sign in').click()
    await page.getByRole('alert').first().waitFor()
    await page.getByLabel('Password').fill(password)
    await button('Sign in').click()
    await page.waitForURL('**/app/incidents')
    await page.goto('/app')
    await page.getByRole('heading', { name: /Overview|Welcome/ }).first().waitFor()
    if (await dialog.isVisible()) {
      await dialog.getByRole('button', { name: 'Next' }).click()
      await dialog.getByRole('button', { name: 'Next' }).click()
      await dialog.getByRole('button', { name: 'Start working' }).click()
    }
    await page.keyboard.press('Control+k')
    await page.keyboard.type('kyc')
    await page.getByLabel('Results').getByText('Customers sent to a fake KYC page').first().click()
    await page.waitForURL(/\/app\/incidents\/.+/)
    await page.goto('/app/evidence')
    await see('Your role cannot open this page')
    await button(/Kabir Nair/, false).click()
    await page.getByRole('menuitem', { name: 'Sign out' }).click()
    await page.waitForURL((url) => !url.pathname.startsWith('/app'))
  }],
  ['report an incident, see why it is linked, and finish a task', async (as) => {
    const { page, button, see, dialog } = await as('officer')
    await page.goto('/app/incidents')
    await button('Report incident').click()
    await dialog.getByRole('button', { name: 'Report incident' }).click()
    assert.ok(await dialog.isVisible(), 'an empty form must not be sent')
    await dialog.getByLabel('Title').fill(`Suspicious KYC email ${stamp}`)
    await dialog.getByLabel('What happened?').fill('A customer forwarded an email that links to https://secure-kyc-update.example/login and asks for a password.')
    await dialog.getByLabel('Attack type').selectOption('phishing')
    await dialog.getByLabel('Severity').selectOption('high')
    await dialog.getByLabel('State or union territory').selectOption('Gujarat')
    await dialog.getByRole('button', { name: 'Report incident' }).click()
    await page.waitForURL(/\/app\/incidents\/.+/)
    await see(`Suspicious KYC email ${stamp}`)
    await page.getByRole('tab', { name: /Related incidents/ }).click()
    await page.locator('summary', { hasText: /INC-\d+: / }).first().click()
    await page.getByText('Domain: secure-kyc-update.example').filter({ visible: true }).first().waitFor()
    await page.getByRole('tab', { name: /Response plan/ }).click()
    const task = page.getByRole('checkbox').first().or(page.getByRole('button', { name: /: not done$/ }).first()).first()
    await task.click()
    await see(/Done by Rahul Shah/)
    await page.getByText(/^1 of \d+ tasks$/).first().waitFor()
  }],
  ['analyse an email, download the report and warn about AI honestly', async (as) => {
    const { page, button, see } = await as('officer')
    await page.goto('/app/copilot')
    await button('Use a sample').click()
    await button('Analyse').click()
    await page.getByText('risk out of 100').waitFor({ timeout: 100_000 }) // a local AI model needs time to load
    await see(/Seen in \d+ incidents/)
    const engine = await (await page.request.get('/api/copilot/engine')).json()
    if (!engine.uses_ai) await see(/no AI model/i)
    const pdf = await saved(page, () => button('Download PDF').click())
    assert.equal(pdf.subarray(0, 5).toString(), '%PDF-')
  }],
  ['analyse a genuine bank SMS without calling it a scam', async (as) => {
    const { page, button } = await as('officer')
    await page.goto('/app/copilot')
    await page.getByRole('radio', { name: 'SMS' }).click()
    await page.getByLabel('Text to analyse').fill('Dear UPI user A/C X1234 debited by 30.00 on date 24Dec26 trf to NAME Refno 123456789012 If not u? call-1800111109 for other services-18001234-SBI')
    await button('Analyse').click()
    const score = page.getByText('risk out of 100').locator('..').locator('p').first()
    await score.waitFor({ timeout: 100_000 })
    assert.ok(Number(await score.textContent()) < 28, `a genuine SMS scored ${await score.textContent()}`)
  }],
  ['register evidence, verify it, hand it over and accept it', async (as) => {
    const police = await as('police')
    const { page, button, see, dialog } = police
    await page.goto('/app/evidence')
    await button('Add evidence').click()
    await dialog.getByLabel('Investigation').selectOption({ label: await dialog.getByLabel('Investigation').locator('option', { hasText: 'KYC' }).first().textContent() })
    await dialog.getByLabel('File').setInputFiles({ name: `server-${stamp}.log`, mimeType: 'text/plain', buffer: Buffer.from(`DEMO DATA ${stamp}\n203.0.113.45 GET /login\n`) })
    await dialog.getByLabel('Description').fill('Web server log for the end-to-end check')
    await dialog.getByRole('button', { name: 'Encrypt and register' }).click()
    await page.waitForURL(/\/app\/evidence\/.+/)
    await button('Verify the original').click()
    await see(/Verified|matches/)
    const wrong = { name: 'changed.log', mimeType: 'text/plain', buffer: Buffer.from('something else') }
    await page.locator('input[type=file]').setInputFiles(wrong)
    await see(/does not match|Integrity check failed|Mismatch/i)
    const file = await saved(page, () => button('Download').click())
    assert.ok(file.toString().includes(stamp), 'the download is the original')
    await button('Transfer').click()
    await dialog.getByLabel('New custodian').selectOption({ label: await dialog.getByLabel('New custodian').locator('option', { hasText: 'Meera' }).first().textContent() })
    await dialog.getByLabel('Reason').fill('Log examination')
    await dialog.getByRole('button', { name: 'Request transfer' }).click()
    await button('Cancel the transfer').waitFor()
    const forensic = await as('forensic')
    await forensic.page.goto(new URL(page.url()).pathname)
    await forensic.button('Accept custody').click()
    await forensic.see('You now hold this evidence')
    await forensic.see(/History intact/)
  }],
  ['detect a changed copy in the tamper lab', async (as) => {
    const { page, button, see } = await as('legal')
    await page.goto('/app/integrity-lab')
    await button('Use the sample file').click()
    await button('Verify the original').click()
    await see(/Integrity verified|matches the record/i)
    await button(/Change one byte/, false).click()
    await button('Verify').first().click()
    await see('What just happened')
    await button(/Exact copy/, false).click()
    await see(/Copy created: exact copy/i)
    await button('Verify').first().click()
    await page.getByText('What just happened').waitFor({ state: 'detached' })
    await button('Verify the original').click()
    await see(/Integrity verified|matches the record/i)
  }],
  ['play, pause, step and reset the digital twin', async (as) => {
    const { page, button, see } = await as('police')
    await page.goto('/app/twin')
    await button('Play').click()
    await button('Pause').click()
    await button('Next step').click()
    await button('Reset').click()
    await see('Ready to start')
    const result = page.getByRole('heading', { name: 'Result' })
    for (let i = 1; !(await result.isVisible()); i++) {
      await button('Next step').click()
      await see(new RegExp(`Step ${i} of`))
    }
    await page.getByLabel(/Multi-factor authentication/).check()
    await see('Ready to start')
  }],
  ['share intelligence with details removed, then end access', async (as) => {
    const { page, button, see, dialog } = await as('officer')
    await page.goto('/app/sharing')
    await button('Share intelligence').click()
    await dialog.getByLabel('Title').fill(`Block this sender ${stamp}`)
    await dialog.getByLabel('What should they know?').fill('Block the domain secure-kyc-update.example. Call +91 98765 43210 for details.')
    await dialog.getByRole('button', { name: 'Preview what they will see' }).click()
    await dialog.getByText(/removed/i).first().waitFor()
    assert.ok(!(await dialog.getByText('98765 43210').count()) || (await dialog.getByLabel('What should they know?').isVisible()))
    await dialog.getByLabel(/National Cyber Coordination Centre/).check()
    await dialog.getByRole('button', { name: 'Share', exact: true }).click()
    await see(/Shared\. \d+ sensitive detail/)
    const analyst = await as('analyst')
    await analyst.page.goto('/app/sharing')
    await analyst.see(`Block this sender ${stamp}`)
    await page.getByRole('tab', { name: /From your organization/ }).click()
    await page.getByRole('button', { name: new RegExp(`Block this sender ${stamp}`) }).click()
    await dialog.getByRole('button', { name: 'Open', exact: true }).click()
    await dialog.getByRole('button', { name: 'End access for everyone' }).click()
    await dialog.getByText(/Copies they already made/).waitFor()
    await dialog.getByRole('button', { name: 'End access for everyone' }).click()
    await see('Access ended for everyone')
    await analyst.page.reload()
    await analyst.page.getByRole('heading', { name: 'Secure Intelligence Sharing' }).waitFor()
    await analyst.see('Attachment hash from a compromised mailbox')
    assert.equal(await analyst.page.getByText(`Block this sender ${stamp}`).count(), 0, 'access has ended')
  }],
  ['coordinate in an emergency room', async (as) => {
    const { page, button, see, dialog } = await as('police')
    await page.goto('/app/emergency')
    await page.getByRole('link', { name: /Paper Lantern/ }).first().click()
    await page.getByLabel('Tell the room').fill(`Status update ${stamp}`)
    await button('Post update').click()
    await see(`Status update ${stamp}`)
    const room = new URL(page.url()).pathname
    const bank = await as('officer')
    await bank.page.goto(new URL(page.url()).pathname)
    await bank.see(`Status update ${stamp}`)
    await page.goto('/app/emergency')
    await button('Open a room').click()
    await dialog.getByLabel('Room name').fill(`Second room ${stamp}`)
    await dialog.getByLabel('Objective').fill('Check that a new room opens and closes.')
    await dialog.getByLabel('Incident').selectOption({ index: 1 })
    await dialog.getByRole('checkbox').first().check()
    await dialog.getByRole('button', { name: 'Open the room' }).click()
    await page.waitForURL((url) => /\/app\/emergency\/.+/.test(url.pathname) && url.pathname !== room)
    await button('Close the room').click()
    await dialog.getByRole('button', { name: 'Close the room' }).click()
    await see('The room is closed')
  }],
  ['explore the graph and the threat map', async (as) => {
    const { page, see } = await as('analyst')
    await page.goto('/app/graph')
    await page.getByRole('button', { name: /INC-\d+ and INC-\d+/ }).first().click()
    await see(/same|share|both/i)
    await page.locator('.react-flow__node', { hasText: 'INC-' }).first().click()
    await page.goto('/app/radar')
    await page.getByLabel('Attack type').selectOption('ransomware')
    await see('Point-of-sale server locked')
    await page.getByText('Fake medicine supplier invoice').waitFor({ state: 'detached' })
    await page.locator('.leaflet-marker-icon').first().click()
  }],
  ['write and sign a forensic report', async (as) => {
    const { page, button, see, dialog } = await as('forensic')
    await page.goto('/app/investigations')
    await page.getByRole('link', { name: /KYC/ }).first().click()
    await page.getByRole('tab', { name: /Forensic reports/ }).click()
    await button('Write a report').click()
    await dialog.getByLabel('Title').fill(`Log review ${stamp}`)
    await dialog.getByLabel('Method').fill('Compared the log with the recorded hash and read each entry.')
    await dialog.getByLabel('Findings').fill('One address appears twice in the delivery window.')
    await dialog.getByLabel('Conclusion').fill('The log supports the timeline. It does not identify a person.')
    await dialog.getByRole('button', { name: 'Save draft' }).click()
    await see(`Log review ${stamp}`)
    await button('Sign').click()
    await button('Sign the report').click()
    await see('The report is signed')
    const pdf = await saved(page, () => button('Download report').click())
    assert.equal(pdf.subarray(0, 5).toString(), '%PDF-')
  }],
]
// One after another: the Data Lab does one job at a time.
const last = [
  ['data lab: walk through judge mode, test the platform, then delete only that dataset', async (as) => {
    const { page, button, see, dialog } = await as('admin')
    await page.goto('/app/data-lab/judge')
    await page.getByRole('button', { name: /^(Prepare and start|Make a fresh copy)$/ }).click()
    await page.getByRole('heading', { name: 'Three organizations report' }).waitFor({ timeout: 30_000 })
    const id = new URL(page.url()).searchParams.get('dataset')
    const { reference } = await (await page.request.get(`/api/data-lab/datasets/${id}`)).json()
    const next = () => page.getByRole('button', { name: /^Next/ }).click()
    await next()
    await button('Analyse now').click()
    await page.getByText('What it noticed').waitFor({ timeout: 180_000 })
    assert.match(await page.locator('main').innerText(), /AI_MODEL|RULE_BASED_DEMO/)
    await next()
    await see('benefit-claim-orchid[.]example')
    await next()
    await see('Containment')
    await next()
    await page.getByText('History intact.').waitFor({ timeout: 90_000 })
    await next()
    await button('Change a copy and compare').click()
    await see('The change was detected.')
    await see('The stored original is unchanged.')
    await see('Hash mismatch')
    await next()
    await button('Run all tests').click()
    await button('Report as PDF').waitFor({ timeout: 120_000 })
    assert.match(await page.locator('main').innerText(), /30 of 30 tests/)
    assert.doesNotMatch(await page.locator('main').innerText(), /\d+ failed/)
    assert.equal((await saved(page, () => button('Report as PDF').click())).subarray(0, 4).toString(), '%PDF')
    const before = (await (await page.request.get('/api/incidents?limit=500')).json()).length
    await button('Reset demo data').click()
    await dialog.getByLabel(/Type RESET/).fill('RESET')
    await dialog.getByRole('button', { name: 'Delete 1 dataset' }).click()
    await see('Prepare the demonstration')
    const left = await (await page.request.get('/api/data-lab')).json()
    assert.ok(!left.datasets.some((d) => d.reference === reference), 'the chosen dataset is gone')
    assert.equal((await (await page.request.get('/api/incidents?limit=500')).json()).length, before - 5, 'nothing else was deleted')
  }],
  ['data lab: generate a dataset, find it in the normal pages and export it', async (as) => {
    const { page, button, see, dialog } = await as('analyst')
    await page.goto('/app/data-lab/generate')
    await page.getByLabel('Name').fill(`Practice ${stamp}`)
    await page.getByLabel('Incidents').fill('6')
    await page.getByLabel('Evidence files').fill('2')
    await button('Generate dataset').click()
    await page.waitForURL('**/data-lab/datasets/*', { timeout: 30_000 })
    await see('11 of 11 rules')
    assert.equal(await button('Delete').count(), 0, 'an analyst cannot delete a dataset')
    await button('Export').click()
    const data = JSON.parse((await saved(page, () => dialog.getByRole('button', { name: 'Download' }).click())).toString())
    assert.equal(data.label, 'SYNTHETIC')
    assert.equal(data.incidents.length, 6)
    await page.locator('tbody a').first().click()
    await page.waitForURL('**/app/incidents/*')
    await see('SYNTHETIC')
    await page.getByRole('link', { name: 'Open in the Data Lab' }).click()
    await see(`Practice ${stamp}`)
    await page.goto('/app/data-lab/generate?tab=evidence')
    await button(/^Create 6 files$/, false).click()
    await page.waitForURL('**/data-lab/datasets/*', { timeout: 30_000 })
    await see('11 of 11 rules')
  }],
  ['data lab: check a faulty file, import what is valid, and keep other roles out', async (as) => {
    const { page, button, see } = await as('police')
    await page.goto('/app/data-lab/import')
    await page.getByRole('button', { name: /incidents-with-errors/ }).click()
    await button('Check every row').click()
    await see('“31-31-2026” is not a date this adapter knows')
    await button('Import 2 valid rows').click()
    await page.waitForURL('**/data-lab/datasets/*', { timeout: 30_000 })
    await see('The same as row 2')
    await page.goto('/app/data-lab/scenarios')
    await page.getByRole('button', { name: /Create (this scenario|another copy)/ }).nth(2).click()
    await page.waitForURL('**/data-lab/datasets/*', { timeout: 30_000 })
    await see('Six computers show a ransom note.')
    const officer = await as('officer')
    await officer.page.goto('/app')
    assert.equal(await officer.page.getByRole('link', { name: 'Judge Mode' }).count(), 0)
    assert.equal((await officer.context.request.get('/api/data-lab')).status(), 403)
    assert.equal((await officer.context.request.post('/api/data-lab/datasets', { data: {} })).status(), 403)
  }],
  ['run all demo tests, then reset the demo data', async (as) => {
    const { page, button, see, dialog } = await as('admin')
    await page.goto('/app/demo')
    await button('Run all tests').click()
    await page.getByText('6 of 6 tests passed').first().waitFor({ timeout: 60_000 })
    await button('Reset demo data').click()
    const submit = dialog.getByRole('button', { name: 'Delete and reload' })
    await dialog.getByLabel(/Type RESET/).fill('reset please')
    await submit.click()
    assert.ok(await dialog.isVisible(), 'a wrong confirmation must not reset')
    await dialog.getByLabel(/Type RESET/).fill('RESET')
    await submit.click()
    await page.waitForURL('**/login', { timeout: 60_000 })
    const again = await as('admin')
    await again.page.goto('/app/incidents')
    await again.see('22 incidents')
  }],
]

try {
  // Three at a time keeps an ordinary laptop responsive.
  const queue = [...first]
  await Promise.all(Array.from({ length: 3 }, async () => { while (queue.length) await flow(...queue.shift()) }))
  for (const item of last) await flow(...item)
} finally {
  await browser.close()
}
console.log(`${results.filter(Boolean).length} of ${results.length} flows passed`)
process.exitCode = results.length && results.every(Boolean) ? 0 : 1
