// Turns poster.html into the print PDF and the preview image, and stops when text is clipped.
//   node build.mjs        needs Google Chrome, and "npm ci" done once in ../frontend
import { createRequire } from 'node:module'
import { stat } from 'node:fs/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = (name) => fileURLToPath(new URL(name, import.meta.url))
const { chromium } = createRequire(here('../frontend/package.json'))('playwright-core')
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? 'chrome' })
try {
  const page = await browser.newPage({ viewport: { width: 2245, height: 3179 }, deviceScaleFactor: 1.5 })
  if (process.env.VERBOSE) await page.addInitScript(() => { window.VERBOSE = true })
  await page.goto(pathToFileURL(here('poster.html')).href, { waitUntil: 'load' })
  page.on('console', (m) => console.log(m.text()))
  const problems = await page.evaluate(async () => {
    await document.fonts.ready
    const found = []
    const pen = document.createElement('canvas').getContext('2d'), width = (font) => { pen.font = `40px ${font}`; return pen.measureText('Sentinel Core').width }
    if (width('"Times New Roman", monospace') === width('monospace')) found.push('the font Times New Roman is not installed on this computer')
    for (const image of document.images) if (!image.naturalWidth) found.push(`image ${image.src} is missing`)
    for (const box of document.querySelectorAll('header, main, .col, section')) {
      const inner = box.getBoundingClientRect(), pad = parseFloat(getComputedStyle(box).paddingBottom)
      const last = Math.max(...[...box.children].map((c) => c.getBoundingClientRect().bottom))
      if (last > inner.bottom - pad / 2 + 1) found.push(`${box.id || box.className || box.tagName}: content is ${((last - inner.bottom + pad) / 3.7795).toFixed(1)} mm too tall`)
      else if (window.VERBOSE) console.log(`${box.id || box.className || box.tagName}: ${((inner.bottom - pad - last) / 3.7795).toFixed(1)} mm free`)
    }
    for (const el of document.querySelectorAll('body *:not(svg *)')) if (!el.matches('.step, .hop, .flow') && el.scrollWidth > el.clientWidth + 2 && el.clientWidth && getComputedStyle(el).display !== 'inline') found.push(`${el.tagName}.${el.className} is too wide: ${el.textContent.trim().slice(0, 50)}`)
    return found
  })
  if (problems.length) { console.log('PROBLEMS\n' + problems.join('\n')); process.exitCode = 1 }
  await page.screenshot({ path: here('SENTINEL_CORE_Poster_Preview.png'), clip: { x: 0, y: 0, width: 2245, height: 3179 } })
  await page.pdf({ path: here('SENTINEL_CORE_A1_Poster.pdf'), preferCSSPageSize: true, printBackground: true, tagged: true })

  // The same poster as a 450 dpi picture, for print shops and forms that expect a large file.
  // Chrome leaves pictures of more than about 120 megapixels partly blank, so it is taken in two halves that overlap a little.
  const parts = []
  for (const [top, height] of [[0, 1616], [1600, 1579]]) {
    const part = await browser.newPage({ viewport: { width: 2245, height }, deviceScaleFactor: 4.6875 })
    await part.goto(pathToFileURL(here('poster.html')).href, { waitUntil: 'load' })
    await part.evaluate(async (top) => { await document.fonts.ready; document.body.style.marginTop = `-${top}px` }, top)
    parts.push(`<img style="top:${(top / 3179) * 841}mm;height:${(height / 3179) * 841}mm" src="data:image/jpeg;base64,${(await part.screenshot({ type: 'jpeg', quality: 100 })).toString('base64')}">`)
    await part.close()
  }
  const large = await browser.newPage()
  await large.setContent(`<title>SENTINEL CORE: A1 research poster</title><style>@page{size:594mm 841mm;margin:0}html{background:#fff}body{margin:0;position:relative;height:840mm}img{position:absolute;left:0;width:594mm}</style>${parts.join('')}`, { waitUntil: 'load' })
  await large.pdf({ path: here('SENTINEL_CORE_A1_Poster_HighRes.pdf'), preferCSSPageSize: true, printBackground: true })
  for (const name of ['SENTINEL_CORE_A1_Poster.pdf', 'SENTINEL_CORE_A1_Poster_HighRes.pdf']) console.log(name, `${((await stat(here(name))).size / 1048576).toFixed(1)} MB`)
} finally {
  await browser.close()
}
