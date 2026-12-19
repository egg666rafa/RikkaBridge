'use strict'

const $ = (selector) => document.querySelector(selector)
const all = (selector) => [...document.querySelectorAll(selector)]
const repo = 'https://github.com/egg666rafa/RikkaBridge/blob/main/support/'
const paths = {
  ticket: 'M3 4h18v5a3 3 0 0 0 0 6v5H3v-5a3 3 0 0 0 0-6zM15 5v2m0 4v2m0 4v2',
  code: 'm7 6-6 6 6 6m10-12 6 6-6 6M14 3l-4 18',
  play: 'M5 4a1 1 0 0 1 1.5-.8L21 12 6.5 20.8A1 1 0 0 1 5 20Z',
  rewind: 'M3 11a9 9 0 1 1 2 7M3 4v7h7M12 7v5l3 2',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  arrowUp: 'M5 19 19 5M6 5h13v13',
  eye: 'M2 12q10-16 20 0-10 16-20 0m13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  image: 'M3 3h18v18H3zM3 17l5-5 4 4 4-5 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
  plus: 'M5 12h14M12 5v14',
  x: 'M5 5l14 14M19 5 5 19',
  split:
    'M6 2v12a4 4 0 0 0 4 4h4M18 14V8M6 22v-8m0-1a5 5 0 0 1 5-5h3M21 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  check: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3 3 7-7',
  back: 'M4 10h10a6 6 0 0 1 0 12M10 4l-6 6 6 6',
  book: 'M12 6q-5-3-10-1v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  message: 'M3 3h18v15H9l-6 4zM7 8h10m-10 5h7',
}
const icon = (name) => '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[name] + '"/></svg>'
all('[data-icon]').forEach((el) => {
  el.innerHTML = icon(el.dataset.icon)
})

const scenes = {
  report: {
    title: '报障记录',
    tag: 'ticket',
    heading: '第二次调用就卡住了',
    note: '“第一次能返回，第二次调用卡住，需要新建会话。”',
    detail: '客户工单 #1010',
    cards: [
      [
        '#1010',
        '坐席追问',
        '待补充',
        'wait',
        '用的是什么设备和版本？',
        '请再说说，怎么操作可以重现这个问题？',
      ],
      [
        '#1010',
        '客户补充',
        '已补齐',
        '',
        'Android 14 · 应用 2.2.1',
        '“在同一会话连续两次使用工具即可复现。”',
      ],
    ],
    next: 'link',
    label: '查看另一张工单',
    why: '先补齐环境和步骤，再把问题交给研发',
    explain: '客户补充的信息会带进研发单。坐席写给同事的内部备注只留在工单里。',
    image: 'supplemented',
    file: 'desk/diagnosis.py',
  },
  link: {
    title: 'DEV-3　研发单',
    tag: 'split',
    heading: 'MCP 工具第二次调用失败',
    note: '设备、版本和复现步骤都一致。坐席把后一张工单也关联到 DEV-3。',
    detail: '修复版本 2.2.2-demo',
    cards: [
      ['#1010', '客户工单', '待验证', 'wait', '同一对话中第二次调用卡住', 'Android 14 · 应用 2.2.1'],
      ['#1011', '客户工单', '待验证', 'wait', '相同版本再次调用没有响应', 'Android 14 · 应用 2.2.1'],
    ],
    next: 'followup',
    label: '查看两位客户的答复',
    why: '一张研发单，发出两份验证请求',
    explain: '登记修复时，系统逐张更新关联工单。两位客户各自收到验证方法，等待他们分别回复。',
    image: 'followup',
    file: 'desk/workflow.py',
  },
  followup: {
    title: 'DEV-3　已登记修复',
    tag: 'split',
    heading: 'MCP 工具第二次调用失败',
    note: '请在同一对话里连续调用两次，看看两次结果能否正常显示。',
    detail: '修复版本 2.2.2-demo',
    cards: [
      ['#1010', '客户回访', '已解决', '', '客户确认问题已解决', '这张工单结案，处理方法可以送审。'],
      [
        '#1011',
        '客户回访',
        '已退回',
        'warm',
        '“更新后第二次调用仍然失败。”',
        '工单回到支持队列，保留这次验证记录。',
      ],
    ],
    next: 'reopen',
    label: '重开 #1010',
    why: '研发登记修复后，谁来决定结案？',
    explain: '两位客户分别确认。#1011 仍能复现，退回支持队列，DEV-3 上保留这次回访记录。',
    image: 'outcomes',
    file: 'desk/workflow.py',
  },
  reopen: {
    title: '工单 #1010　再次报障',
    tag: 'message',
    heading: '“更换网络后再次失败。”',
    note: '客户重开了已经解决的工单。这张单的处理方法此前已经过审核，收入知识库。',
    detail: '工单状态 · 处理中',
    cards: [
      ['v5', '来源 #1010', '暂停引用', 'warm', '旧方案已停用', '知识库保留了历史版本和这次重开的原因。'],
      ['#1011', '客户工单', '处理中', 'wait', '另一张工单继续跟进', '坐席仍能查看原来的退回记录。'],
    ],
    next: 'triage',
    label: '试试工单分流',
    why: '工单重新打开，知识跟着更新',
    explain: '来源有了新情况，系统暂停引用相关条目。即使坐席已打开旧草稿，发送前仍会核对版本。',
    image: 'reopened',
    file: 'tests/test_workflow.py',
  },
}

function showScene(id) {
  const s = scenes[id]
  const card = ([number, role, state, tone, heading, note]) =>
    '<section class="ticket"><div class="card-top"><b>' +
    number +
    '</b>' +
    role +
    '<span class="badge ' +
    tone +
    '">' +
    icon(tone === 'warm' ? 'back' : tone === 'wait' ? 'clock' : 'check') +
    state +
    '</span></div><h3>' +
    heading +
    '</h3><p>' +
    note +
    '</p></section>'
  $('#scene').innerHTML =
    '<div class="diagram"><div class="memo"><div class="meta">' +
    icon(s.tag) +
    s.title +
    '</div><h2>' +
    s.heading +
    '</h2><p>' +
    s.note +
    '</p><div class="tag">' +
    icon(id === 'reopen' ? 'rewind' : id === 'report' ? 'message' : 'ticket') +
    s.detail +
    '</div></div><svg class="branch" aria-hidden="true" viewBox="0 0 100 158" preserveAspectRatio="none">' +
    '<path d="M0 79H34Q50 79 50 63V18Q50 2 66 2H100M34 79Q50 79 50 95V140Q50 156 66 156H100"/>' +
    '<circle cx="50" cy="79" r="6"/></svg><div class="tickets">' +
    s.cards.map(card).join('') +
    '</div></div>'
  $('#why').textContent = s.why
  $('#explain').textContent = s.explain
  $('#screen').onclick = () => openMedia(s.image)
  $('#src').href = repo + s.file
  $('#next').href = '#' + s.next
  $('#next').innerHTML = s.label + icon('arrow')
  for (const step of all('.steps a')) {
    if (step.hash === '#' + id) step.setAttribute('aria-current', 'step')
    else step.removeAttribute('aria-current')
  }
}

let policy = 3,
  page = 0,
  currentRows = []
const names = ['不复核', '只复核 3∶2', '再加上 4∶1', '全部复核']
const label = (x) => (x === 'bug' ? '缺陷' : '需求')
const verdict = { fix: '纠正', miss: '改错', same: '维持', skip: '未复核' }
function recompute() {
  currentRows = receipts.cases.map((c) => {
    const picked = c.votes <= policy
    const final = picked ? c.model : c.local
    const code = !picked ? 'skip' : c.local === c.model ? 'same' : final === c.expected ? 'fix' : 'miss'
    return { ...c, final, code, picked }
  })
  const total = currentRows.length
  const n = currentRows.filter((c) => c.picked).length
  const counts = ['fix', 'miss'].map((code) => currentRows.filter((c) => c.code === code).length)
  const [fixed, lost] = counts
  const hits = currentRows.filter((c) => c.final === c.expected).length
  const colors = [
    ['base', '维持正确', hits - fixed],
    ['fixed', '纠正', fixed],
    ['lost', '改错', lost],
    ['wrong', '仍未命中', total - hits - lost],
  ]
  $('#rate').innerHTML = ((hits / total) * 100).toFixed(1) + '%<small>' + hits + ' / ' + total + '</small>'
  $('#calls').innerHTML = n + '<small>次</small>'
  $('#plot').innerHTML = colors
    .map(([cls, , count]) => ('<span class="' + cls + '"></span>').repeat(count))
    .join('')
  $('#legend').innerHTML = colors
    .map(([cls, key, value]) => '<span><i class="' + cls + '"></i>' + key + ' ' + value + '</span>')
    .join('')
  $('#delta').textContent = n
    ? '比只用 BGE 多命中 ' +
      (fixed - lost) +
      ' 条。' +
      (n === total
        ? '全部复核时，每条标题都要发一次请求。'
        : '比全部复核少发 ' +
          (total - n) +
          ' 次请求（' +
          (((total - n) / total) * 100).toFixed(1) +
          '%），少命中 ' +
          (currentRows.filter((c) => c.model === c.expected).length - hits) +
          ' 条。')
    : '只看相似标题的多数票。票数最接近的 68 条里，有 26 条和历史标签不一致。'
  all('[data-policy]').forEach((b) => b.setAttribute('aria-pressed', String(+b.dataset.policy === policy)))
  page = 0
  renderCases()
}

function issueLink(id, title) {
  const issue = document.createElement('a')
  issue.href = 'https://github.com/rikkahub/rikkahub/issues/' + id
  issue.textContent = title + ' ↗'
  issue.target = '_blank'
  issue.rel = 'noopener noreferrer'
  return issue
}
function showVotes(c) {
  const time = (iso) => iso.slice(0, 16).replace('T', ' ')
  $('#caption').textContent = '#' + c.id + '　BGE 找到的 5 条旧帖'
  const sheet = document.createElement('section')
  sheet.className = 'neighbors'
  const heading = document.createElement('h2')
  heading.append(issueLink(c.id, c.title))
  const date = document.createElement('p')
  date.textContent =
    time(c.opened) +
    ' 发帖，' +
    time(c.labeled) +
    ' 首次标为「' +
    label(c.expected) +
    '」。以下时间均为 UTC。'
  const list = document.createElement('ol')
  for (const id of c.neighbors) {
    const [title, category, at] = receipts.prior[id]
    const row = document.createElement('li')
    const tag = document.createElement('b')
    tag.textContent = label(category)
    tag.className = category
    const stamp = document.createElement('time')
    stamp.dateTime = at
    stamp.textContent = time(at) + ' 已标注'
    row.append(tag, issueLink(id, '#' + id + '　' + title), stamp)
    list.append(row)
  }
  const summary = document.createElement('strong')
  summary.textContent =
    c.votes +
    ' 票选' +
    label(c.local) +
    '，' +
    (5 - c.votes) +
    ' 票选' +
    label(c.local === 'bug' ? 'enhancement' : 'bug') +
    '。' +
    (c.picked ? '模型只收到新标题，判断为' + label(c.model) + '。' : '按当前策略，这条标题不送模型复核。') +
    '最终判断与历史标签' +
    (c.final === c.expected ? '一致。' : '不一致。')
  sheet.append(heading, date, list, summary)
  $('#viewer').replaceChildren(sheet)
  modal.showModal()
}

function renderCases() {
  const q = $('#query').value.trim().toLowerCase().replace(/^#/, '')
  const type = $('#filter').value
  const rows = currentRows
    .filter(
      (c) =>
        (type === 'all' || c.code === type) &&
        (!q || String(c.id).includes(q) || c.title.toLowerCase().includes(q)),
    )
    .sort((a, b) => Number(['skip', 'same'].includes(a.code)) - Number(['skip', 'same'].includes(b.code)))
  const last = Math.max(0, Math.ceil(rows.length / 8) - 1)
  page = Math.min(last, Math.max(page, 0))
  $('#cases').innerHTML =
    '<div class="row row-heading"><span>编号</span><span>原始标题</span><span>BGE → 最终判断</span><span>历史标签</span><span>复核</span></div>'
  for (const c of rows.slice(page * 8, page * 8 + 8)) {
    const el = document.createElement('div')
    el.className = 'row'
    const issue = issueLink(c.id, c.title)
    const span = (txt, cls = '') => {
      const node = document.createElement('span')
      node.className = cls
      node.textContent = txt
      return node
    }
    const vote = document.createElement('button')
    vote.type = 'button'
    vote.className = 'vote'
    vote.setAttribute('aria-haspopup', 'dialog')
    vote.setAttribute('aria-label', '#' + c.id + ' 查看五条投票记录')
    vote.textContent = c.votes + '∶' + (5 - c.votes) + '　' + label(c.local) + ' → ' + label(c.final)
    vote.onclick = () => showVotes(c)
    el.append(
      span('#' + c.id),
      issue,
      vote,
      span('标签 · ' + label(c.expected)),
      span(verdict[c.code], c.code),
    )
    $('#cases').append(el)
  }
  if (!rows.length) $('#cases').textContent = '没有符合条件的标题。试试其他筛选条件。'
  $('#count').textContent = '共 ' + rows.length + ' 条 · ' + (page + 1) + ' / ' + (last + 1) + ' 页'
  $('#prev').disabled = page === 0
  $('#more').disabled = page === last
}
names.forEach((name, i) => {
  const b = document.createElement('button')
  b.type = 'button'
  b.dataset.policy = i + 2
  b.innerHTML = name + '<span>' + receipts.cases.filter((c) => c.votes <= i + 2).length + ' 条</span>'
  b.onclick = () => {
    policy = i + 2
    recompute()
  }
  $('#policies').append(b)
})
$('#filter').onchange = $('#query').oninput = () => {
  page = 0
  renderCases()
}
for (const button of [$('#prev'), $('#more')])
  button.onclick = () => {
    page += button.id === 'prev' ? -1 : 1
    renderCases()
    $('.evidence').scrollIntoView({ block: 'start' })
  }

function timings(metric = 0) {
  all('[data-metric]').forEach((b) => b.setAttribute('aria-pressed', String(+b.dataset.metric === metric)))
  const groups = Object.values(receipts.timings).map((g) => g.map((x) => x[metric]).sort((a, b) => a - b))
  const limit = Math.max(...groups.flat())
  $('#batches').innerHTML = groups
    .map((rows, i) => {
      const v = rows[Math.ceil(rows.length * 0.95) - 1]
      return (
        '<div class="timing"><div><b>' +
        (i ? '复用索引' : '逐单重建') +
        '</b><small>中位数 ' +
        rows[31] +
        ' ms</small></div>' +
        '<div class="bars" aria-hidden="true">' +
        rows
          .map((x) => '<div style="height:' + (x / limit) * 100 + '%" title="' + x + ' ms"></div>')
          .join('') +
        '</div><strong><small>P95　</small>' +
        v +
        '<small> ms</small></strong></div>'
      )
    })
    .join('')
}
const count = Object.values(receipts.timings).flat().length
$('#counters').innerHTML = [
  [receipts.posted, '次提交'],
  [count, '张工单'],
  [count, '次诊断'],
]
  .map(([n, key]) => '<div><strong>' + n + '</strong>' + key + '</div>')
  .join('')
all('[data-metric]').forEach((b) => (b.onclick = () => timings(+b.dataset.metric)))
const modal = $('#media')
let locationBeforeVideo = 'followup'
function openMedia(name) {
  const movie = name === 'video'
  $('#caption').textContent = movie ? 'RikkaBridge Support · 工单处理回放' : '工作台实测画面 · 模拟数据'
  const el = document.createElement(movie ? 'video' : 'img')
  el.src = movie ? 'support.mp4' : 'screens/' + name + '.png'
  if (movie) {
    el.controls = true
    el.autoplay = true
    el.playsInline = true
    el.muted = true
    el.setAttribute('aria-label', '带中文字幕的操作回放')
  } else el.alt = 'Chrome 测试中的' + $('#why').textContent
  const link = document.createElement('a')
  link.href = el.src
  link.textContent = movie ? '单独打开视频 ↗' : '查看原图 ↗'
  link.target = '_blank'
  link.rel = 'noopener'
  $('#viewer').replaceChildren(el, link)
  if (!modal.open) modal.showModal()
}
$('#close').onclick = () => modal.close()
modal.onclick = (e) => {
  if (e.target === modal) modal.close()
}
modal.onclose = () => {
  $('#viewer').replaceChildren()
  if (location.hash === '#video') history.replaceState(null, '', '#' + locationBeforeVideo)
}
function route() {
  const hash = location.hash.slice(1)
  if (hash === 'main' && $('main > section:not([hidden])')) return
  if (hash === 'video') {
    if ($('#flow').hidden && $('#speed-view').hidden && $('#triage-view').hidden) render('followup')
    openMedia('video')
    return
  }
  if (modal.open) modal.close()
  const id = Object.hasOwn(scenes, hash) || ['speed', 'triage'].includes(hash) ? hash : 'followup'
  render(id)
}
function render(id) {
  const flow = Object.hasOwn(scenes, id)
  const view = flow ? 'flow' : id
  const oldView = Object.hasOwn(scenes, locationBeforeVideo) ? 'flow' : locationBeforeVideo
  locationBeforeVideo = id
  for (const section of all('main > section'))
    section.hidden = section.id !== (flow ? 'flow' : view + '-view')
  for (const item of all('[data-nav]')) {
    if (item.dataset.nav === view) item.setAttribute('aria-current', 'page')
    else item.removeAttribute('aria-current')
  }
  if (flow) showScene(id)
  if (id === 'triage') recompute()
  if (id === 'speed') timings()
  document.title = $('[aria-current="page"]').textContent + ' · RikkaBridge Support'
  if (view !== oldView) window.scrollTo(0, 0)
  else if (flow && scrollY > $('.board').offsetTop) $('.board').scrollIntoView({ block: 'start' })
}
window.addEventListener('hashchange', route)
route()
