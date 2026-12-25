// Checks live mode from the very first visit. It creates accounts and records, so use an empty throwaway installation:
//   BASE_URL=http://localhost:8090 npm run e2e:live
// It stops at once when the platform is already set up or runs in demo mode.
import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const baseURL = process.env.BASE_URL
assert.ok(baseURL, 'Set BASE_URL to an empty throwaway installation')
const site = await (await fetch(`${baseURL}/api/auth/site`)).json()
assert.ok(!site.demo_mode && site.setup_needed, 'This installation is already in use. Nothing was changed.')

const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? 'chrome', headless: !process.env.HEADED })
const problems = []
const FAKE = /secure-kyc|fictional|DEMO DATA|sentinel\.demo|Explore the demo|Use a sample|Use the sample file/i
const PASSWORD = 'live check password 1'

async function open() {
  const page = await (await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 } })).newPage()
  page.setDefaultTimeout(12_000)
  page.on('pageerror', (e) => problems.push(`page error: ${e.message}`))
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && problems.push(`console: ${m.text().slice(0, 200)}`))
  return page
}
const button = (scope, name) => scope.getByRole('button', { name, exact: true })
const step = async (name, work) => { await work(); console.log(`PASS  ${name}`) }
async function clean(page, name) {
  const text = await page.locator('body').innerText()
  assert.ok(!FAKE.test(text), `${name} shows demo content: ${text.match(FAKE)?.[0]}`)
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/live-${name}.png` })
}
async function finishTour(page) {
  const next = page.getByRole('dialog').getByRole('button', { name: /Next|Start working/ })
  await next.first().waitFor()
  while (await page.getByRole('dialog').isVisible()) await next.first().click()
}
async function signIn(page, email, password) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await button(page, 'Sign in').click()
}

try {
  const admin = await open()
  await step('the start page shows real vulnerabilities and no invented events', async () => {
    await admin.goto('/')
    await admin.getByRole('link', { name: 'Set up your platform' }).waitFor()
    await admin.getByRole('link', { name: /^CVE-\d{4}-\d+/ }).first().waitFor({ timeout: 45_000 })
    await clean(admin, 'landing')
  })
  await step('the first administrator is created once', async () => {
    await admin.goto('/login')
    await admin.getByLabel('Your name').fill('Live Check')
    await admin.getByLabel('Email').fill('admin@example.org')
    await admin.getByLabel('Password', { exact: true }).fill(PASSWORD)
    await admin.getByLabel('Password again').fill('something else 123')
    await admin.getByLabel('Your organization').fill('Check Centre')
    await button(admin, 'Create administrator').click()
    await admin.getByText('The passwords do not match').waitFor()
    await clean(admin, 'setup')
    await admin.getByLabel('Password again').fill(PASSWORD)
    await button(admin, 'Create administrator').click()
    await admin.waitForURL('**/app')
    await finishTour(admin)
    const other = await open()
    await other.goto('/login')
    await button(other, 'Sign in').waitFor()
    assert.equal(await other.getByLabel('Your organization').count(), 0)
  })
  await step('every page opens on an empty platform', async () => {
    await admin.locator('nav a[href="/app/vulnerabilities"]').first().waitFor()
    const links = await admin.locator('nav a[href^="/app"]').evaluateAll((all) => [...new Set(all.map((a) => a.getAttribute('href')))])
    assert.ok(links.length > 14 && !links.includes('/app/demo'), links.join(' '))
    for (const link of links) {
      await admin.goto(link)
      await admin.getByRole('heading', { level: 1 }).waitFor()
      await admin.waitForLoadState('networkidle')
      await clean(admin, link.slice(1).replaceAll('/', '-'))
    }
  })
  await step('the vulnerability feed can be searched', async () => {
    await admin.goto('/app/vulnerabilities')
    await admin.getByLabel('Search', { exact: true }).fill('citrix')
    await admin.getByText(/^\d{2} vulnerabilities$/).waitFor()
    await admin.locator('summary').first().click()
    await clean(admin, 'search')
  })
  const officer = await open()
  await step('an organization and a person are added, who choose their own password', async () => {
    const dialog = admin.getByRole('dialog')
    await admin.goto('/app/organizations')
    await button(admin, 'Add organization').click()
    await dialog.getByLabel('Name', { exact: true }).fill('Check Bank')
    await dialog.getByLabel('Type').selectOption('bank')
    await dialog.getByLabel('State or union territory').selectOption('Gujarat')
    await button(dialog, 'Add organization').click()
    await dialog.waitFor({ state: 'detached' })
    await button(admin, 'Add person').click()
    await dialog.getByLabel('Full name').fill('Bank Officer')
    await dialog.getByLabel('Email').fill('officer@example.org')
    await dialog.getByLabel('Organization').selectOption({ label: 'Check Bank (Bank)' })
    await dialog.getByLabel('Role').selectOption('org_officer')
    await dialog.getByLabel('First password').fill('first password 12345')
    await button(dialog, 'Create account').click()
    await dialog.waitFor({ state: 'detached' })
    await signIn(officer, 'officer@example.org', 'first password 12345')
    await officer.getByLabel('Current password').fill('first password 12345')
    await officer.getByLabel('New password', { exact: true }).fill(PASSWORD)
    await officer.getByLabel('New password again').fill(PASSWORD)
    await button(officer, 'Change password').click()
    await finishTour(officer)
    await officer.waitForLoadState('networkidle')
    await clean(officer, 'officer')
  })
  await step('a real report appears for the administrator without a reload', async () => {
    const dialog = officer.getByRole('dialog')
    await admin.goto('/app')
    await admin.getByText('Total incidents').waitFor()
    await officer.goto('/app/incidents')
    await button(officer, 'Report incident').click()
    await dialog.getByLabel('Title').fill('Phishing message to customers')
    await dialog.getByLabel('What happened?').fill('A customer received a link to login.example.net that asked for a password.')
    await dialog.getByLabel('Attack type').selectOption('phishing')
    await dialog.getByLabel('Severity').selectOption('high')
    await dialog.getByLabel('State or union territory').selectOption('Gujarat')
    await button(dialog, 'Report incident').click()
    await officer.waitForURL(/\/app\/incidents\/.+/)
    await clean(officer, 'incident')
    await admin.getByRole('link', { name: /1\s*Total incidents/ }).waitFor({ timeout: 35_000 })
    await clean(admin, 'overview-after')
  })
  assert.deepEqual(problems, [])
  console.log('Live mode works')
} catch (error) {
  console.log(`FAIL  ${String(error.message).slice(0, 900)}\n${problems.join('\n')}`)
  if (process.env.SHOTS) for (const [i, c] of browser.contexts().entries()) await c.pages()[0]?.screenshot({ path: `${process.env.SHOTS}/live-fail-${i}.png` })
  process.exitCode = 1
} finally {
  await browser.close()
}
