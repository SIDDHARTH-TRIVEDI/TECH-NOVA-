// Drives the real MetaMask extension in a browser profile of its own, with a wallet made only for this run.
// MetaMask blocks scripts inside its pages, so this only looks and clicks, like a person.
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium } from 'playwright-core'

const FORWARD = ['passkey-maybe-later-button', 'metametrics-i-agree', 'onboarding-complete-done', 'pin-extension-next', 'pin-extension-done', 'download-app-continue', 'popover-close', 'not-now-button']
const CONFIRM = ['confirm-btn', 'confirm-footer-button', 'confirmation-submit-button', 'confirm-sign-message-confirm-snap', 'page-container-footer-next', 'connect-more-accounts-button']
const CANCEL = ['cancel-btn', 'confirm-footer-cancel-button', 'confirmation-cancel-button', 'page-container-footer-cancel']

export async function startMetaMask(extension, phrase, { headless = true } = {}) {
  const folder = mkdtempSync(join(tmpdir(), 'sentinel-metamask-'))
  const context = await chromium.launchPersistentContext(folder, {
    channel: 'chromium', headless, viewport: { width: 1366, height: 900 }, args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
  })
  const worker = context.serviceWorkers()[0] ?? await context.waitForEvent('serviceworker', { timeout: 20_000 })
  const root = `chrome-extension://${worker.url().split('/')[2]}`
  const page = await context.newPage()
  const present = async (view, ids) => { for (const id of ids) { const found = view.getByTestId(id).first(); if (await found.isVisible().catch(() => false) && await found.isEnabled().catch(() => false)) return found } }

  const testIds = async (view) => (await Promise.all((await view.locator('[data-testid]').all()).map((e) => e.getAttribute('data-testid', { timeout: 300 }).catch(() => '')))).filter(Boolean)

  await page.goto(`${root}/home.html`)
  await page.getByTestId('onboarding-import-wallet').click()
  await page.getByTestId('onboarding-import-with-srp-button').click()
  await page.getByTestId('srp-input-import__srp-note').click()
  await page.keyboard.type(phrase, { delay: 3 })
  await page.getByTestId('import-srp-confirm').click()
  for (const id of ['create-password-new-input', 'create-password-confirm-input']) await page.getByTestId(id).fill('only-for-this-test-1')
  await page.getByTestId('create-password-terms').click()
  await page.getByTestId('create-password-submit').click()
  for (let turn = 0; turn < 40 && !(await present(page, ['account-menu-icon'])); turn++) {
    const next = await present(page, FORWARD)
    const last = page.url().endsWith('/completion')
    if (next) await next.click().catch(() => undefined)
    await page.waitForTimeout(400)
    if (last && next) { await page.waitForTimeout(800); await page.goto(`${root}/home.html`); await page.waitForTimeout(1200) } // it would open its side panel instead
  }
  if (!(await present(page, ['account-menu-icon']))) throw new Error(`MetaMask setup stopped at ${page.url()}: ${(await testIds(page)).join(' ')}`)
  await page.close()

  // MetaMask shows its questions in a side panel, which no test can reach. The same questions are on this page.
  const panel = await context.newPage()
  async function question(seconds = 15) {
    const end = Date.now() + seconds * 1000
    while (Date.now() < end) {
      await panel.goto(`${root}/notification.html`).catch(() => undefined)
      for (let turn = 0; turn < 8; turn++) {
        if (await present(panel, [...CONFIRM, ...CANCEL])) return panel
        await panel.waitForTimeout(250)
      }
    }
    return null
  }
  /** Answers every open question of one request. Returns what MetaMask showed. */
  async function answer(yes, { picture } = {}) {
    const seen = []
    for (let turn = 0; turn < 6; turn++) {
      const view = await question(turn ? 1 : 15)
      if (!view) break
      await view.waitForTimeout(500)
      seen.push(await view.locator('body').innerText({ timeout: 3000 }).catch(() => ''))
      if (picture) await view.screenshot({ path: picture.replace('.png', `-${turn + 1}.png`) }).catch(() => undefined)
      for (const scroll of ['confirm-scroll-to-bottom']) { const found = await present(view, [scroll]); if (found) await found.click().catch(() => undefined) }
      const button = await present(view, yes ? CONFIRM : CANCEL)
      if (!button) throw new Error(`No button to ${yes ? 'confirm' : 'cancel'}: ${(await testIds(view)).join(' ')}`)
      await button.click({ timeout: 5000 }).catch(() => undefined)
      await new Promise((r) => setTimeout(r, 700))
      if (!yes) break
    }
    if (!seen.length) throw new Error('MetaMask did not ask anything')
    return seen
  }
  return { context, root, answer, question, testIds, stop: async () => { await context.close(); rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 }) } }
}
