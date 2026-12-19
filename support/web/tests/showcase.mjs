import { chromium } from 'playwright'
import assert from 'node:assert/strict'
const base = process.env.DEMO_URL || new URL('../../../docs/index.html', import.meta.url).href
const errors = []
const browser = await chromium.launch({ channel: 'chrome', headless: true })
try {
  const page = await browser.newPage({ locale: 'zh-CN', reducedMotion: 'reduce' })
  page.setDefaultTimeout(12000)
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.url() + ' ' + r.status())
  })
  const at = (selector) => page.locator(selector)
  const click = (selector) => at(selector).click()
  const read = (selector) => at(selector).innerText()
  const navigate = async (name) => {
    await page.goto(base + '#' + name, { waitUntil: 'domcontentloaded' })
    await at('main > section:not([hidden]) h1').waitFor()
  }
  const fits = async () => {
    const result = await page.evaluate(() => {
      const rows = [document.documentElement, ...document.querySelectorAll('dialog[open]')]
      return rows
        .filter((el) => el.scrollWidth > el.clientWidth + 1)
        .map((el) => [el.tagName, el.scrollWidth, el.clientWidth])
    })
    assert.deepEqual(result, [], page.url() + ' @ ' + page.viewportSize().width)
  }
  const movie = async () => {
    await at('dialog[open] video').waitFor()
    await page.waitForFunction(
      () => {
        const v = document.querySelector('video')
        return v?.readyState >= 2 && v.duration > 20 && v.videoWidth === 1920 && v.videoHeight === 1080
      },
      null,
      { timeout: 45000 },
    )
    await at('video').evaluate((v) => {
      v.pause()
      v.currentTime = v.duration - 1
    })
    await page.waitForFunction(
      () => {
        const v = document.querySelector('video')
        return v.readyState >= 2 && !v.seeking && v.currentTime > v.duration - 2
      },
      null,
      { timeout: 45000 },
    )
    await fits()
    await page.keyboard.press('Escape')
    await at('video').waitFor({ state: 'detached' })
    assert(!page.url().endsWith('#video'))
  }
  await navigate('main')
  await at('#flow').waitFor()
  await click('.restart')
  for (const [id, proof] of [
    ['report', 'Android 14'],
    ['link', 'DEV-3'],
    ['followup', '已退回'],
    ['reopen', '暂停引用'],
  ]) {
    await at('.steps a[aria-current][href="#' + id + '"]').waitFor()
    assert((await read('#scene')).includes(proof))
    await click('#screen')
    await at('#viewer img').evaluate((img) => img.decode())
    assert.equal(await at('#viewer img').evaluate((img) => img.naturalWidth), 1440)
    await click('#close')
    await at('#viewer img').waitFor({ state: 'detached' })
    await click('#next')
  }
  await at('#triage-view').waitFor()
  for (const [v, hits, calls, fix, miss] of [
    [2, 176, 0, 0, 0],
    [4, 204, 157, 43, 15],
    [5, 206, 233, 47, 17],
    [3, 194, 68, 25, 7],
  ]) {
    await click('[data-policy="' + v + '"]')
    assert.equal(await at('#plot span').count(), 233)
    assert.equal(await at('#plot .fixed').count(), fix)
    assert.equal(await at('#plot .lost').count(), miss)
    assert((await read('#rate')).includes(hits + ' / 233'))
    assert.equal(parseInt(await read('#calls')), calls)
    for (const [type, n] of Object.entries({
      fix,
      miss,
      same: calls - fix - miss,
      skip: 233 - calls,
      all: 233,
    })) {
      await at('#filter').selectOption(type)
      assert((await read('#count')).startsWith('共 ' + n + ' 条'))
    }
  }
  const seen = new Set()
  for (;;) {
    for (const n of await at('#cases .row:not(.row-heading)>span:first-child').allTextContents())
      seen.add(n)
    if (await at('#more').isDisabled()) break
    await click('#more')
  }
  assert.equal(seen.size, 233)
  await click('#prev')
  assert((await read('#count')).includes('29 / 30'))
  await at('#query').fill('nonexistent-title-123456')
  assert((await read('#cases')).includes('没有符合'))
  await at('#query').fill('#219')
  assert.equal(
    await at('#cases a').first().getAttribute('href'),
    'https://github.com/rikkahub/rikkahub/issues/219',
  )
  await click('.vote')
  assert.equal(await at('.neighbors li').count(), 5)
  assert.equal(await at('.neighbors li .bug').count(), 2)
  assert((await read('.neighbors strong')).includes('判断为缺陷'))
  await page.keyboard.press('Escape')
  await at('#query').fill('')
  await click('nav a[href="#speed"]')
  for (const [i, values] of [
    [0, [144, 75]],
    [1, [3791, 2184]],
  ]) {
    await click('[data-metric="' + i + '"]')
    assert.equal(await at('.bars div').count(), 128)
    assert.deepEqual(
      (await at('.timing strong').allTextContents()).map((t) => Number(t.replace(/\D/g, '').slice(2))),
      values,
    )
  }
  for (const width of [1440, 1024, 800, 721, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    for (const name of ['report', 'link', 'followup', 'reopen', 'speed', 'triage']) {
      await navigate(name)
      await at('a[aria-current][href="#' + name + '"]')
        .first()
        .waitFor()
      await fits()
    }
    await at('.vote').first().click()
    await at('.neighbors').waitFor()
    await fits()
    await click('#close')
    await at('.neighbors').waitFor({ state: 'detached' })
    await navigate('followup')
    await click('.probe summary')
    assert.equal(await at('.probe code:visible').count(), 4)
    await fits()
    await click('.probe summary')
  }
  if (!process.argv.includes('--skip-video')) {
    await click('.film')
    await movie()
    await page.goto('about:blank')
    await navigate('video')
    await movie()
  }
  assert.deepEqual(errors, [])
  console.log('Passed', base)
} finally {
  await browser.close()
}
