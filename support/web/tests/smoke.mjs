import { chromium } from 'playwright'
import { strict as assert } from 'node:assert'
import { mkdir, writeFile } from 'node:fs/promises'

const url = process.env.DESK_BROWSER_FIXTURE
assert(
  url && url.startsWith('http://127.0.0.1:') && !url.endsWith(':18940'),
  'Run python -m research.browser from support.',
)
const out = '../.local/browser'
await mkdir(out, { recursive: true })
const browser = await chromium.launch({ channel: 'chrome', headless: true })
const errors = [],
  passed = []
const context = async (width = 1440, height = 900) => {
  const c = await browser.newContext({
    viewport: { width, height },
    locale: 'zh-CN',
    timezoneId: 'America/Los_Angeles',
  })
  c.setDefaultTimeout(12000)
  c.on('page', (page) => {
    page.on('pageerror', (e) => errors.push(e.name + ' ' + e.message))
    page.on('response', (r) => {
      if (r.status() >= 400) errors.push(r.status() + ' ' + new URL(r.url()).pathname)
    })
  })
  return c
}
const ctx = await context()
const staff = await ctx.newPage()
const visitor = await context(980, 830)
const customer = await visitor.newPage()
const shot = async (page, name) =>
  await page.screenshot({
    path: out + '/' + name + '.png',
    animations: 'disabled',
    style: '.toast{visibility:hidden}',
  })
const see = async (page, txt) =>
  page
    .getByText(txt, { exact: !txt.startsWith('建议') })
    .filter({ visible: true })
    .first()
    .waitFor({ state: 'visible' })
const button = (page, name) => page.getByRole('button', { name, exact: true })
const click = (page, name) => button(page, name).click()
const field = (page, name, value) => page.locator('[name="' + name + '"]').fill(value)
const submit = async (page, btn) => {
  const response = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes('/api/'))
  const modal = (await page.locator('dialog[open]').count()) > 0
  const form = modal ? page.locator('dialog') : page.locator('form')
  await form.getByRole('button', { name: btn, exact: true }).click()
  const r = await response
  assert.equal(
    r.status(),
    200,
    new URL(r.url()).pathname + ' · ' + (await r.text().then((x) => (r.ok() ? 'ok' : x.slice(0, 160)))),
  )
  if (modal) await page.locator('dialog').waitFor({ state: 'hidden' })
  return r.json()
}
const mark = (txt) => {
  passed.push(txt)
  console.log('ok', txt)
}
const ticket = async (id) => {
  await staff.locator('.queue-tabs button').filter({ hasText: '全部' }).click()
  await staff
    .locator('.queue-item')
    .filter({ hasText: '#' + id })
    .click()
  await staff
    .locator('.ticket-head .number')
    .filter({ hasText: '#' + id })
    .waitFor()
}
const checkFrame = async (page, selector) => {
  const box = await page.locator(selector).boundingBox()
  const size = page.viewportSize()
  assert(
    box &&
      box.y >= 0 &&
      box.x >= 0 &&
      box.y + box.height <= size.height + 1 &&
      box.x + box.width <= size.width + 1,
    JSON.stringify(box),
  )
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
}
const patchKnowledge = async (label, reason) => {
  await staff.locator('.record').getByRole('button', { name: label, exact: true }).click()
  await field(staff, 'note', reason)
  await submit(staff, label === '恢复 v2' ? '恢复版本' : label)
}
try {
  await staff.goto(url)
  await see(staff, '实时同步')
  await see(staff, '建议转给研发')
  assert.equal(
    await staff.locator('.evidence .issue-link').first().getAttribute('href'),
    'https://github.com/rikkahub/rikkahub/issues/730',
  )
  await checkFrame(staff, '.action-bar')
  await shot(staff, 'desk')
  await click(staff, '4 次工具调用')
  await see(staff, '检查工单信息')
  await click(staff, '查看回执')
  await staff.getByText('输入摘要 SHA-256', { exact: false }).waitFor()
  await shot(staff, 'trace')
  await click(staff, '处理详情')
  mark('Public issue #730 and tool receipts')
  await staff.locator('.queue-item').first().click()
  for (const width of [1280, 820, 390, 360]) {
    await staff.setViewportSize({ width, height: width >= 800 ? 780 : 812 })
    await checkFrame(staff, '.action-bar')
    await checkFrame(staff, '.action-bar .primary')
    if (width === 390) await shot(staff, 'mobile')
  }
  await click(staff, '返回工单列表')
  await staff.locator('.queue-item').nth(1).click()
  await see(staff, '检查并关联')
  await staff.setViewportSize({ width: 1440, height: 900 })
  mark('Responsive layout and visible actions at 5 widths')
  await customer.goto(url + '/#portal=demo')
  await field(customer, 'topic', 'MCP 工具第二次调用失败')
  await field(customer, 'body', '第一次能返回，第二次调用卡住，需要新建会话。')
  await shot(customer, 'submit')
  let delivered
  await customer.route(
    '**/api/demo/portal',
    async (route) => {
      const res = await route.fetch()
      assert.equal(res.status(), 200)
      delivered = await res.json()
      await route.abort('connectionreset')
    },
    { times: 1 },
  )
  await click(customer, '提交反馈')
  await see(customer, '连接工作台失败，请检查本机服务。')
  const first = await submit(customer, '提交反馈')
  assert.equal(first.id, delivered.id)
  assert.equal(first.receipt, delivered.receipt)
  mark('Lost response after committed submission and retry return the same ticket and receipt')
  await see(customer, '反馈 #' + first.id)
  await staff
    .locator('.queue-item')
    .filter({ hasText: '#' + first.id })
    .waitFor()
  await ticket(first.id)
  await see(staff, '建议追问客户')
  await shot(staff, 'ask')
  await click(staff, '备注')
  await field(staff, 'message', '内部复核标记 B-103')
  await submit(staff, '保存备注')
  await see(staff, '内部复核标记 B-103')
  await click(staff, '追问客户')
  await submit(staff, '发送追问')
  await staff.locator('.ticket-head').getByText('待补充', { exact: true }).waitFor()
  await see(customer, '追问客户')
  assert.equal(await customer.getByText('内部复核标记 B-103').count(), 0)
  await click(customer, '补充信息')
  await field(customer, 'message', '在同一会话连续两次使用工具即可复现。')
  await field(customer, 'device', 'Android 14')
  await field(customer, 'product_version', '2.2.1')
  await submit(customer, '补充信息')
  await see(customer, '处理中')
  await see(staff, '建议转给研发')
  await shot(staff, 'supplemented')
  await click(staff, '转给研发')
  const reproduction = '最新补充：在同一会话连续两次使用工具即可复现。'
  assert((await staff.locator('dialog textarea').inputValue()).includes(reproduction))
  await shot(staff, 'draft')
  const raised = await submit(staff, '创建并关联')
  assert(raised.defect_id)
  await staff.locator('.ticket-head').getByText('研发中', { exact: true }).waitFor()
  mark('Submit, internal note, clarification, rediagnosis and escalation')
  await click(staff, '新建工单')
  await field(staff, 'topic', '相同版本第二次使用 MCP 无响应')
  await field(staff, 'body', '同一设备同一复现步骤，第二次工具调用没有完成。')
  await field(staff, 'device', 'Android 14')
  await field(staff, 'product_version', '2.2.1')
  const second = await submit(staff, '提交工单')
  await staff
    .locator('.ticket-head .number')
    .filter({ hasText: '#' + second.id })
    .waitFor()
  await see(staff, '建议转给研发')
  const secondUrl = await staff.locator('.external-portal').getAttribute('href')
  await click(staff, '关联已有研发单')
  await staff.locator('dialog select').selectOption(String(raised.defect_id))
  await field(staff, 'message', '相同设备、版本与复现步骤')
  await submit(staff, '确认关联')
  await click(staff, '查看研发单')
  await staff.locator('.record .list-row').nth(1).waitFor()
  await staff.locator('.record').getByText(reproduction, { exact: false }).waitFor()
  assert(!(await staff.locator('.record').innerText()).includes('内部复核标记'))
  await shot(staff, 'engineering')
  await click(staff, '登记修复并回访')
  await field(staff, 'release', '2.2.2-demo')
  await field(staff, 'outcome', '连续调用两次，检查结果是否都能显示。')
  const fix = await submit(staff, '登记并发起回访')
  assert.equal(fix.followups.length, 2)
  await staff.locator('.record').getByText('待验证', { exact: true }).nth(1).waitFor()
  await shot(staff, 'followup')
  await see(customer, '待验证')
  await shot(customer, 'portal')
  await click(customer, '确认已解决')
  await submit(customer, '确认结单')
  await see(customer, '已解决')
  const other = await visitor.newPage()
  await other.goto(secondUrl)
  await click(other, '仍未解决')
  await field(other, 'message', '更新后第二次调用仍然失败。')
  await submit(other, '仍未解决')
  await see(other, '处理中')
  await staff.locator('.record').getByText('已解决', { exact: true }).waitFor()
  await staff.locator('.record .list-row').nth(1).waitFor({ state: 'detached' })
  assert.equal(await staff.locator('.record .list-row').count(), 1)
  await staff.locator('.followup').filter({ hasText: '更新后第二次调用仍然失败。' }).waitFor()
  assert.deepEqual(await staff.locator('.release-counts strong').allTextContents(), ['1','0','1'])
  await staff.locator('.original-report summary').click()
  await staff.locator('.original-report').getByText(reproduction, {exact:false}).waitFor()
  await staff.locator('.original-report summary').click()
  await shot(staff, 'outcomes')
  await staff.setViewportSize({ width: 375, height: 812 })
  await staff.locator('.release-counts').scrollIntoViewIfNeeded()
  await checkFrame(staff, '.release-counts')
  await shot(staff, 'outcomes-mobile')
  await staff.setViewportSize({ width: 1440, height: 900 })
  mark('Two linked reports, one fix, independent confirm and reject')
  await staff.locator('.record .list-row').first().click()
  await click(staff, '提取知识')
  await field(staff, 'applies', '>=2.2,<2.3')
  await submit(staff, '提交审核')
  await staff.locator('.record .pill.draft').waitFor()
  await patchKnowledge('审核发布', '核对了复现路径和版本')
  await staff.locator('.record .published').waitFor()
  await patchKnowledge('暂停引用', '反馈人提出异议')
  await staff.locator('.record .disputed').waitFor()
  await patchKnowledge('恢复 v2', '复核源工单')
  await staff.locator('.record .published').waitFor()
  await shot(staff, 'knowledge')
  await see(customer, '重新打开')
  await click(customer, '重新打开')
  await field(customer, 'message', '更换网络后再次失败。')
  await submit(customer, '重新打开')
  await staff.locator('.record .disputed').waitFor()
  await staff.locator('.version').first().getByText('来源工单已重开', { exact: false }).waitFor()
  await shot(staff, 'reopened')
  mark('Review, publish, dispute, restore, invalidate after reopening')
  await staff.locator('.record .text-btn').first().click()
  await staff.locator('.ticket-head').getByText('处理中', { exact: true }).waitFor()
  await click(staff, '追问客户')
  await field(staff, 'message', '不应发送的旧草稿')
  await click(customer, '补充信息')
  await field(customer, 'message', '补充最新网络下的复现记录。')
  await submit(customer, '补充信息')
  await staff.locator('dialog').getByText('工单已更新', { exact: false }).waitFor()
  assert(await button(staff, '发送追问').isDisabled())
  await staff.locator('dialog').getByRole('button', { name: '取消' }).click()
  assert.equal(await customer.getByText('不应发送的旧草稿').count(), 0)
  mark('Cross-session updates and stale draft warning')
  await staff.getByRole('button', { name: /公开案例库/ }).click()
  await click(staff, 'SSE MCP 连接首次成功，第二次无法调用')
  await staff.locator('.case-grid .issue-link').first().waitFor()
  assert((await staff.locator('.case-grid .issue-link').first().getAttribute('href')).endsWith('/730'))
  await staff.getByRole('button', { name: /效果与评测/ }).click()
  await see(staff, '历史工单回放')
  await see(staff, '194/233')
  await staff
    .locator('.metric-title')
    .nth(1)
    .evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await shot(staff, 'triage')
  await staff.getByText('比较复核范围与同次数随机抽取').click()
  await see(staff, '184.8')
  await see(staff, '196.2')
  await staff.locator('.triage').evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await shot(staff, 'comparison')
  await staff.getByText('比较复核范围与同次数随机抽取').click()
  await staff.getByText('查看模型改错的标题').click()
  await see(staff, '206/233')
  assert.equal(await staff.locator('.triage .failure').count(), 7)
  await click(staff, '提交者标注 · 最近 60')
  await see(staff, '53/60')
  assert.equal(await staff.locator('.triage .failure').count(), 1)
  await click(staff, '其他账号标注 · 233')
  await staff.getByText('查看模型改错的标题').click()
  await staff.getByText('查看混合检索未命中的样本').click()
  await staff.locator('.metrics-block > details[open] .failure a').first().waitFor()
  await shot(staff, 'metrics')
  await staff.getByText('查看混合检索未命中的样本').click()
  const agent = staff.locator('.experiment').filter({ hasText: '当前版' }).first()
  await agent.getByText('逐题查看结果').click()
  const sse = agent.locator('.failure').filter({ hasText: 'SSE MCP 同一对话第二次调用失败' })
  await sse.getByText('查看工具与草稿').click()
  await sse.getByText('检索公开案例').first().waitFor()
  await sse.locator('a[href$="/730"]').first().waitFor()
  await agent.evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await shot(staff, 'agent')
  await see(staff, '并发与重试')
  await staff.getByText('并发与重试').evaluate((el) => el.scrollIntoView({ block: 'center' }))
  await shot(staff, 'latency')
  await staff.setViewportSize({ width: 390, height: 844 })
  await checkFrame(staff, '.topbar')
  assert(await staff.locator('.content').evaluate((e) => e.scrollWidth <= e.clientWidth))
  mark('Case library, failure drilldown and clean browser console')
  await other.close()
  await customer.close()
  const roles = JSON.parse(process.env.DESK_FIXTURE_ROLES)
  async function login(role) {
    const page = await (await context()).newPage()
    await page.goto(url + '/#access=' + roles[role])
    await see(page, '实时同步')
    assert.equal(new URL(page.url()).hash, '')
    return page
  }
  const support = await login('support')
  await see(support, '暂无工单')
  await click(support, '新建工单')
  await field(support, 'topic', '历史对话中工具列表没刷新')
  await field(support, 'body', '模拟工单。旧对话没有工具，新对话正常。仅限测试标记 Z-007。')
  await field(support, 'device', 'Android 14')
  await field(support, 'product_version', '3.2.0')
  const fresh = await submit(support, '提交工单')
  await see(support, '建议转给研发')
  const proposal = await support.locator('.suggestion').textContent()
  await click(support, '仅复核标题分类')
  await see(support, '仅复核标题分类')
  await submit(support, '同意并复核标题')
  await support
    .locator('.evidence .route')
    .getByText('DeepSeek 复核', { exact: false })
    .waitFor({ timeout: 35000 })
  assert.equal(await support.locator('.suggestion').textContent(), proposal)
  await click(support, '标为故障反馈')
  await see(support, '改为功能建议')
  await click(support, '筛选工单')
  const filter = support.getByLabel('按状态、优先级或坐席分类筛选')
  await filter.selectOption('enhancement')
  await see(support, '没有匹配的工单')
  await filter.selectOption('bug')
  await support.locator('.queue-item').getByText('故障反馈', { exact: true }).waitFor()
  await click(support, '清空筛选')
  assert.equal(await support.locator('.suggestion').textContent(), proposal)
  await shot(support, 'review')
  await support.getByRole('button', { name: /时间线/ }).click()
  await see(support, '确认为故障反馈')
  await support.locator('.timeline').getByText('DeepSeek 建议为', { exact: false }).waitFor()
  await click(support, '处理详情')
  mark('Staff classification, queue filters and traceable model advice preserve the handling draft')
  const portal = await support.locator('.external-portal').getAttribute('href')
  await click(support, '转给研发')
  await submit(support, '创建并关联')
  await click(support, '查看研发单')
  await support.locator('.record .list-row').first().waitFor()
  assert.equal(await button(support, '登记修复并回访').count(), 0)
  const engineering = await login('engineer')
  await engineering.locator('.ticket-head').waitFor()
  assert.equal(await engineering.getByText('客户视角').count(), 0)
  assert.equal(await button(engineering, '新建工单').count(), 0)
  await engineering.getByRole('button', { name: /研发协作/ }).click()
  await click(engineering, '登记修复并回访')
  await field(engineering, 'release', '3.2.1-demo')
  await field(engineering, 'outcome', '请确认旧会话中工具可以显示。')
  await submit(engineering, '登记并发起回访')
  const client = await visitor.newPage()
  await client.goto(portal)
  await click(client, '确认已解决')
  await submit(client, '确认结单')
  await support.locator('.record').getByText('已解决', { exact: true }).waitFor()
  await support.locator('.record .list-row').first().click()
  await click(support, '提取知识')
  await submit(support, '提交审核')
  await support.locator('.record .pill.draft').waitFor()
  assert.equal(await button(support, '审核发布').count(), 0)
  const reviewer = await login('reviewer')
  await reviewer.getByRole('button', { name: /处理知识库/ }).click()
  await click(reviewer, '审核发布')
  await field(reviewer, 'note', '模拟审核通过')
  await submit(reviewer, '审核发布')
  await support.locator('.record .published').waitFor()
  await staff.setViewportSize({ width: 1440, height: 900 })
  await staff.getByRole('button', { name: /工单收件箱/ }).click()
  await staff.locator('.queue-tabs button').filter({ hasText: '全部' }).click()
  await staff.locator('.queue-item').first().waitFor()
  assert.equal(await staff.locator('.queue-item').count(), 11)
  assert.equal(
    await staff
      .locator('.queue-item')
      .filter({ hasText: '#' + fresh.id })
      .count(),
    0,
  )
  assert.deepEqual(errors, [])
  mark('Separate staff sessions, title-only review, engineering, independent publication and demo isolation')
  await writeFile(
    out + '/acceptance.json',
    JSON.stringify({ at: new Date().toISOString(), chrome: browser.version(), passed }, null, 2),
  )
} catch (e) {
  console.error('failed after', passed.length, 'groups')
  if (!staff.isClosed()) await shot(staff, 'failure')
  if (!customer.isClosed()) await shot(customer, 'customer-failure')
  console.error(errors)
  throw e
} finally {
  await browser.close()
}
