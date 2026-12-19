import { useEffect, useState } from 'react'
import {
  Activity,
  ArrowLeft,
  ArrowUpRight,
  BookOpen,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  FileText,
  GitFork,
  History,
  Link2,
  ListChecks,
  LoaderCircle,
  MessageCircleQuestion,
  MessageSquareText,
  Network,
  PanelRight,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Sparkles,
  StickyNote,
  UserRound,
  Unlink,
  X,
} from 'lucide-react'
import {
  actions,
  age,
  api,
  areas,
  categories,
  categoryName,
  date,
  errorText,
  events,
  issueUrl,
  live,
  modelName,
  pending,
  priorities,
  receiptUrl,
  runStates,
  states,
  toolNames,
  type Detail,
  type FormValues,
  type Page,
  type Perform,
  type Proposal,
  type Run,
  type State,
  type Ticket,
  type Workspace,
} from './api'
import {
  Dialog,
  Empty,
  ErrorBox,
  EventList,
  Form,
  GuideFields,
  IssueLink,
  Loading,
  Priority,
  SearchBox,
  Status,
} from './ui'

type Props = {
  data: Workspace
  item?: Detail
  selected?: number
  pick: (n: number) => void
  go: (page: Page, n?: number) => void
  perform: Perform
  busy: boolean
  error: string
  clear: () => void
  back: () => void
  showDetail: boolean
}
const filters = [
  ['todo', '待处理'],
  ['follow', '跟进中'],
  ['all', '全部'],
]
const modeNames: Record<string, string> = {
  ...actions,
  note: '内部备注',
  link: '关联已有研发单',
  unlink: '取消关联',
  draft: '提取知识草稿',
  deepseek: '调用 DeepSeek Flash',
  category: '仅复核标题分类',
}
const primaryIcon = { ask: MessageCircleQuestion, respond: Send, escalate: GitFork }

export default function Inbox(p: Props) {
  const [scope, setScope] = useState('todo')
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState('')
  const [expanded, expand] = useState(false)
  const all = p.data.tickets
  const groups: Record<string, Ticket[]> = {
    todo: all.filter((t) => ['new', 'active'].includes(t.state)),
    follow: all.filter((t) => ['engineering', 'waiting', 'verify'].includes(t.state)),
    all,
  }
  const visible = groups[scope].filter(
    (t) =>
      (!filter || t.priority === filter || t.state === filter || (t.category ?? 'unclassified') === filter) &&
      ('#' + t.id + ' ' + t.topic + ' ' + t.reporter + ' ' + t.body)
        .toLowerCase()
        .includes(q.toLowerCase().trim()),
  )
  useEffect(() => {
    if (p.selected && !groups[scope].some((t) => t.id === p.selected)) setScope('all')
  }, [p.selected, p.item?.state])
  function tab(key: string) {
    setScope(key)
    setFilter('')
    setQ('')
    const first = groups[key][0]
    if (first && window.innerWidth > 760) p.pick(first.id)
    if (!first) p.back()
  }
  return (
    <div className={'inbox' + (p.showDetail ? ' mobile-open' : '')}>
      <section className="queue">
        <div className="queue-head">
          <div className="queue-tabs">
            {filters.map(([key, label]) => (
              <button key={key} className={scope === key ? 'current' : ''} onClick={() => tab(key)}>
                {label}
                <span>{groups[key].length}</span>
              </button>
            ))}
          </div>
          <div className="search-row">
            <SearchBox value={q} set={setQ} placeholder="搜索编号、标题或反馈人" />
            <button
              className={'icon filter' + (filter || expanded ? ' lit' : '')}
              title="筛选工单"
              aria-label="筛选工单"
              onClick={() => expand((v) => !v)}
            >
              <SlidersHorizontal size={16} />
            </button>
          </div>
          {expanded && (
            <div className="filter-row">
              <select
                aria-label="按状态、优先级或坐席分类筛选"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              >
                <option value="">不限状态、优先级或分类</option>
                {Object.entries({ ...priorities, ...states, ...categories, unclassified: '待分类' }).map(
                  ([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ),
                )}
              </select>
              <button
                className="icon"
                aria-label="清空筛选"
                onClick={() => {
                  expand(false)
                  setFilter('')
                }}
              >
                <X />
              </button>
            </div>
          )}
        </div>
        <div className="queue-body">
          {visible.map((t) => (
            <button
              className={'queue-item' + (t.id === p.selected ? ' chosen' : '')}
              key={t.id}
              onClick={() => p.pick(t.id)}
            >
              <div className="meta">
                <span className="number">#{t.id}</span>
                <Status state={t.state} />
                <time>{age(t.updated_at)}</time>
              </div>
              <strong>{t.topic}</strong>
              <span className="snippet">{t.body}</span>
              <div className="meta">
                <span className="who">{t.reporter}</span>
                {(t.category || t.area) && (
                  <>
                    <i className="dot" />
                    <span>{t.category ? categoryName(t.category) : t.area}</span>
                  </>
                )}
                <span className="push" />
                {pending(t.run_state) ? (
                  <span className="row">
                    <LoaderCircle className="spin" size={12} />
                    诊断中
                  </span>
                ) : (
                  <Priority value={t.priority} />
                )}
              </div>
            </button>
          ))}
          {!visible.length && (
            <Empty title={all.length ? '没有匹配的工单' : '暂无工单'}>
              {all.length ? (
                <button onClick={() => tab('all')}>显示全部</button>
              ) : (
                <p>新建一张工单，或从客户入口提交反馈。</p>
              )}
            </Empty>
          )}
        </div>
      </section>
      {p.item && p.item.id === p.selected ? (
        <TicketView key={p.item.id} {...p} item={p.item} />
      ) : p.selected ? (
        <Loading text="读取工单" />
      ) : (
        <Empty title="从列表中选择一张工单" />
      )}
    </div>
  )
}

function TicketView({ data, item: t, perform, go, busy, error, clear, back }: Props & { item: Detail }) {
  const [tab, setTab] = useState('case')
  const [mode, setMode] = useState('')
  const [draft, setDraft] = useState<Detail>()
  const [showEvidence, toggle] = useState(true)
  const a = t.analysis
  const latest = t.runs[0]
  const working = pending(latest?.status)
  const canHandle = ['owner', 'support', 'demo'].includes(data.role)
  const open = data.defects.filter((d) => d.phase === 'open')
  function change(value: string) {
    clear()
    setDraft(value ? t : undefined)
    setMode(value)
  }
  const base = 'tickets/' + t.id + '/'
  function act(action: string, body: FormValues = {}) {
    const path =
      action === 'draft' ? 'draft' : ['deepseek', 'local', 'category'].includes(action) ? 'analyze' : 'act'
    const basis = mode && draft ? draft : t
    const source = basis.analysis
    const request: FormValues = { ...body, revision: basis.revision }
    if (path === 'act') {
      request.action = action
      if (
        source &&
        (action === source.action ||
          (action === 'link' && source.defects.some((d) => d.id === Number(body.defect_id))))
      )
        request.run_id = source.run_id
    }
    if (path === 'analyze') {
      request.engine = action === 'category' ? 'deepseek' : action
      request.kind = action === 'category' ? 'category' : 'diagnosis'
      request.allow_external = action !== 'local'
    }
    const result: Record<string, string> = {
      respond: '已发送方案，等待客户验证',
      ask: '已向客户追问',
      draft: '草稿已送审',
      claim: '已接手工单',
      classify: '坐席分类已记录',
      escalate: '已新建并关联研发单',
      link: '已关联研发单',
      unlink: '已取消关联',
      note: '内部备注已保存',
      local: '本地诊断已排队',
      deepseek: '模型诊断已排队',
      category: '标题分类复核已排队',
    }
    void perform(base + path, request, result[action], (res) => {
      setMode('')
      if (action === 'draft') go('knowledge', res.id)
    })
  }
  const main = a?.action || 'ask'
  const Icon = primaryIcon[main]
  const other = (Object.keys(actions) as (keyof typeof actions)[]).filter((k) => k !== main)
  const replay = t.history.filter((e) => !['claim', 'submit', 'draft', 'classify'].includes(e.action))
  const accessLink = t.receipt ? receiptUrl(t.receipt) : ''
  const evidence = (
    <Evidence
      a={a}
      go={go}
      link={() => change('link')}
      review={data.external && canHandle && !working && !busy ? () => change('category') : undefined}
      category={t.category}
      classify={
        !busy && !working
          ? (category) =>
              act('classify', {
                category,
                run_id: a?.run_id,
                review_id: a?.routing?.review?.run_id,
              })
          : undefined
      }
      canHandle={canHandle}
      available={open.map((d) => d.id)}
    />
  )
  return (
    <section className="detail">
      <header className="ticket-head">
        <div className="meta">
          <button className="icon mobile-only" aria-label="返回工单列表" onClick={back}>
            <ArrowLeft />
          </button>
          <span className="number">#{t.id}</span>
          <Status state={t.state} />
          <Priority value={t.priority} />
          <div className="push" />
          {accessLink && (
            <a href={accessLink} target="_blank" rel="noreferrer" className="outlink external-portal">
              客户视角
              <ArrowUpRight size={14} />
            </a>
          )}
          <button
            className="icon evidence-switch"
            aria-label="切换证据侧栏"
            title="切换证据侧栏"
            onClick={() => toggle(!showEvidence)}
          >
            <PanelRight />
          </button>
        </div>
        <h1>{t.topic}</h1>
        <div className="meta info">
          <span>
            <UserRound size={14} />
            {t.reporter}
          </span>
          <i className="dot" />
          <span>{t.device || '设备待补充'}</span>
          <i className="dot" />
          <span>{t.product_version ? 'v' + t.product_version : '版本待补充'}</span>
          <span className="push" />
          {t.assignee ? (
            <span>{t.assignee} 负责</span>
          ) : canHandle && live(t.state) ? (
            <button className="text-btn" disabled={busy} onClick={() => act('claim')}>
              接手工单
            </button>
          ) : null}
        </div>
      </header>
      <nav className="subtabs">
        <button className={tab === 'case' ? 'current' : ''} onClick={() => setTab('case')}>
          <MessageSquareText />
          处理详情
        </button>
        <button className={tab === 'timeline' ? 'current' : ''} onClick={() => setTab('timeline')}>
          <History />
          时间线 <span>{t.history.length}</span>
        </button>
        <button className={tab === 'runs' ? 'current' : ''} onClick={() => setTab('runs')}>
          <Activity />
          诊断记录 <span>{t.runs.length}</span>
        </button>
      </nav>
      <div className={'discussion' + (showEvidence ? ' split' : '')}>
        <div className="thread" key={tab}>
          {tab === 'case' ? (
            <>
              <article className="customer-message">
                <div className="row">
                  <div className="avatar">{t.reporter.slice(0, 1)}</div>
                  <b>客户反馈</b>
                  <time>{date(t.created_at)}</time>
                </div>
                <p>{t.body}</p>
              </article>
              {replay.map((e) => (
                <article key={e.revision} className={'reply ' + e.action}>
                  <header>
                    <strong>{events[e.action]}</strong>
                    <small>{e.actor}</small>
                    <time>{date(e.created_at)}</time>
                  </header>
                  <p>{e.message}</p>
                </article>
              ))}
              {t.defect_id && (
                <button className="relation" onClick={() => go('engineering', t.defect_id!)}>
                  <GitFork />
                  研发单 DEV-{t.defect_id} <ChevronRight />
                </button>
              )}
              {live(t.state) && (
                <>
                  {working && (
                    <div className="progress">
                      <LoaderCircle className="spin" size={16} />
                      {modelName(latest.engine, latest.kind)} ·{' '}
                      {latest.kind === 'category'
                        ? '复核中'
                        : (latest.details.trace?.length || 0) + ' 项检查完成'}
                    </div>
                  )}
                  {latest?.status === 'failed' && (
                    <ErrorBox
                      message={(latest.fault || '诊断失败') + (a ? ' 下方保留上一次有效建议。' : '')}
                    />
                  )}
                  {t.obsolete && <div className="notice">引用的知识已变更，旧建议已停用。</div>}
                  {a ? (
                    <Suggestion
                      a={a}
                      inspect={() => setTab('runs')}
                      use={() => change(main)}
                      canHandle={canHandle}
                    />
                  ) : (
                    !working && (
                      <div className="notice">
                        <ListChecks />
                        暂无有效建议，可发起诊断。
                      </div>
                    )
                  )}
                  {canHandle && (
                    <div className="diagnose-row">
                      <button className="text-btn" disabled={working || busy} onClick={() => act('local')}>
                        <RefreshCw />
                        {a ? '重新诊断' : '本地诊断'}
                      </button>
                      {data.external ? (
                        <button
                          className="text-btn"
                          disabled={working || busy}
                          onClick={() => change('deepseek')}
                        >
                          <Bot />
                          DeepSeek 复核
                        </button>
                      ) : (
                        <small>本地处理 · 不发送至外部模型</small>
                      )}
                    </div>
                  )}
                </>
              )}
              {!live(t.state) && (
                <div className="notice">
                  {
                    (
                      {
                        engineering: '等待研发登记修复版本。',
                        verify: '已发起回访，待客户确认后结单。',
                        closed: '客户已确认解决，可提取可复用的处理方法。',
                      } as Partial<Record<State, string>>
                    )[t.state]
                  }
                </div>
              )}
              <div className="inline-evidence">{evidence}</div>
            </>
          ) : tab === 'timeline' ? (
            <EventList internal items={t.history} />
          ) : (
            <Runs items={t.runs} data={data} id={t.id} />
          )}
        </div>
        {showEvidence && <aside className="evidence">{evidence}</aside>}
      </div>
      {canHandle && (
        <footer className="action-bar">
          <button title="内部备注" className="plain note-btn" onClick={() => change('note')}>
            <StickyNote />
            <span>备注</span>
          </button>
          <span className="push" />
          {live(t.state) ? (
            <>
              {open.length > 0 && (
                <button
                  className="plain"
                  title="关联已有研发单"
                  aria-label="关联已有研发单"
                  onClick={() => change('link')}
                >
                  <Link2 />
                  <span className="link-label">关联</span>
                </button>
              )}
              {other.map((k) => (
                <button key={k} onClick={() => change(k)}>
                  {actions[k]}
                </button>
              ))}
              <button className="primary" onClick={() => change(main)}>
                <Icon />
                {actions[main]}
              </button>
            </>
          ) : t.state === 'engineering' ? (
            <>
              <button onClick={() => change('unlink')}>
                <Unlink />
                取消关联
              </button>
              <button className="primary" onClick={() => go('engineering', t.defect_id!)}>
                <GitFork />
                查看研发单
              </button>
            </>
          ) : t.state === 'closed' ? (
            <button className="primary" onClick={() => change('draft')}>
              <BookOpen />
              提取知识
            </button>
          ) : accessLink ? (
            <a className="button primary" target="_blank" rel="noreferrer" href={accessLink}>
              查看回访
              <ExternalLink size={15} />
            </a>
          ) : (
            <small>等待客户通过专属回执验证</small>
          )}
        </footer>
      )}
      {mode && (
        <Dialog title={modeNames[mode]} close={() => change('')}>
          <Form
            key={mode}
            close={() => change('')}
            busy={busy}
            blocked={!!draft && draft.revision !== t.revision}
            error={error}
            submit={(body) => act(mode, body)}
            label={
              (
                {
                  ask: '发送追问',
                  respond: '发送并发起回访',
                  escalate: '创建并关联',
                  draft: '提交审核',
                  note: '保存备注',
                  link: '确认关联',
                  unlink: '确认取消',
                  deepseek: '同意并调用',
                  category: '同意并复核标题',
                } as Record<string, string>
              )[mode]
            }
          >
            <div className="form-context">
              #{t.id} · {t.topic}
            </div>
            {draft && draft.revision !== t.revision && (
              <ErrorBox message="工单已更新，请核对新内容后重新打开操作窗口。" />
            )}
            {mode === 'draft' ? (
              <GuideFields
                title={t.topic}
                content={t.resolution}
                area={data.defects.find((d) => d.id === t.defect_id)?.area || 'MCP'}
                applies={t.product_version ? '==' + t.product_version : ''}
              />
            ) : mode === 'category' ? (
              <div className="notice">
                本次只向 DeepSeek 官方 API
                发送清理后的问题标题，产生一次模型请求费用。分类仅供参考，不会改动处理草稿。
              </div>
            ) : mode === 'deepseek' ? (
              <div className="notice">
                本次会向 DeepSeek 官方 API
                发送脱敏后的问题、补充信息、设备版本和检索到的知识与案例，产生模型费用。请先核对材料，确认可发送。
              </div>
            ) : (
              <>
                {mode === 'escalate' && (
                  <>
                    <label>
                      研发单标题
                      <input required name="title" defaultValue={t.topic} maxLength={130} />
                    </label>
                    <label>
                      所属模块
                      <select name="area" defaultValue={a?.area || '其他'}>
                        {areas.map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </label>
                  </>
                )}
                {mode === 'link' && (
                  <label>
                    在办研发单
                    <select name="defect_id" required defaultValue={a?.defects[0]?.id || ''}>
                      <option value="">请选择确认相同的问题</option>
                      {open.map((d) => (
                        <option key={d.id} value={d.id}>
                          DEV-{d.id} · {d.title}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label>
                  {['ask', 'respond'].includes(mode)
                    ? '对客户可见的回复'
                    : mode === 'escalate'
                      ? '给研发的复现线索'
                      : mode === 'note'
                        ? '仅团队可见'
                        : '操作依据'}
                  <textarea
                    name="message"
                    required
                    rows={6}
                    maxLength={3000}
                    placeholder="填写具体内容"
                    defaultValue={mode === a?.action ? a.message : ''}
                  />
                </label>
                <small>
                  {['ask', 'respond'].includes(mode)
                    ? '提交后会出现在本机客户回执中。'
                    : '仅保存至本机工作台，不写入公开仓库。'}
                </small>
              </>
            )}
          </Form>
        </Dialog>
      )}
    </section>
  )
}

function Suggestion({
  a,
  inspect,
  use,
  canHandle,
}: {
  a: Proposal
  inspect: () => void
  use: () => void
  canHandle: boolean
}) {
  return (
    <article className="suggestion">
      <header>
        <div className="spark">
          <Sparkles size={17} />
        </div>
        <strong>诊断建议</strong>
        <span className="engine">{modelName(a.engine)}</span>
        <span className="push" />
        <button className="text-btn" onClick={inspect}>
          {a.trace.length} 次工具调用
          <ChevronRight />
        </button>
      </header>
      <h3>
        建议{actions[a.action]}
        <span>{a.area}</span>
      </h3>
      <p>{a.summary}</p>
      {a.gate && <p>{a.gate}</p>}
      <ol>
        {a.checks.map((s, i) => (
          <li key={i}>
            <span>{i + 1}</span>
            {s}
          </li>
        ))}
      </ol>
      <details className="draft-preview">
        <summary>
          <FileText size={15} />
          {a.action === 'escalate' ? '研发单' : '回复'}草稿
          <ChevronDown size={15} />
        </summary>
        <p>{a.message}</p>
        {canHandle && (
          <button onClick={use}>
            编辑草稿
            <ArrowUpRight />
          </button>
        )}
      </details>
    </article>
  )
}

function Evidence({
  a,
  go,
  link,
  review,
  category,
  classify,
  canHandle,
  available,
}: {
  a: Proposal | null
  go: Props['go']
  link: () => void
  review?: () => void
  category: Ticket['category']
  classify?: (value: string) => void
  canHandle: boolean
  available: number[]
}) {
  const [more, setMore] = useState(false)
  const candidates = a?.defects.filter((d) => available.includes(d.id)) || []
  return (
    <>
      {(a?.routing || canHandle || category) && (
        <section className="route">
          <h3>
            <ListChecks />
            工单分类
            <span>{category ? categoryName(category) : '待分类'}</span>
          </h3>
          {a?.routing && (
            <>
              <details>
                <summary>
                  <b>{categoryName(a.routing.label)}</b>
                  <span>
                    {a.routing.count}/{a.routing.votes.length} 个近邻同类
                  </span>
                  <ChevronDown size={14} />
                </summary>
                <p className="muted">依据 BGE 找到的相似已标注标题，可点击查看原文。</p>
                {a.routing.votes.map((v) => (
                  <a href={issueUrl(v.id)} target="_blank" rel="noreferrer" key={v.id}>
                    #{v.id}
                    <span>{v.category === 'bug' ? '故障反馈' : '功能建议'}</span>
                    <ArrowUpRight size={13} />
                  </a>
                ))}
              </details>
              {a.routing.review ? (
                <p>
                  DeepSeek 复核 · <b>{categoryName(a.routing.review.label)}</b> · 记录 #
                  {a.routing.review.run_id}
                </p>
              ) : a.routing.count === 3 && a.routing.votes.length === 5 ? (
                <>
                  <p className="muted">相似案例分类有分歧，请核对客户意图。</p>
                  {review && (
                    <button className="text-btn" onClick={review}>
                      <Bot />
                      仅复核标题分类
                    </button>
                  )}
                </>
              ) : null}
            </>
          )}
          {canHandle && (
            <div className="classify">
              {Object.entries(categories).map(([value, label]) => (
                <button
                  key={value}
                  disabled={!classify || category === value}
                  aria-pressed={category === value}
                  onClick={() => classify?.(value)}
                >
                  {category === value ? <CheckCircle2 size={13} /> : category ? '改为' : '标为'}
                  {label}
                </button>
              ))}
            </div>
          )}
        </section>
      )}
      {candidates.length > 0 && (
        <section>
          <h3>
            <GitFork />
            可能相关的研发单
          </h3>
          {candidates.map((d) => (
            <button key={d.id} className="item-link" onClick={() => go('engineering', d.id)}>
              DEV-{d.id} · {d.title}
            </button>
          ))}
          {canHandle && (
            <button onClick={link}>
              <Link2 />
              检查并关联
            </button>
          )}
        </section>
      )}
      <section>
        <h3>
          <BookOpen />
          适用知识 <span>{a?.guides.length || 0}</span>
        </h3>
        {a?.guides.length ? (
          a.guides.map((g) => (
            <button key={g.id} className="item-link" onClick={() => go('knowledge', g.id)}>
              {g.title}
              <small>
                v{g.seq} · {g.applies || '不限版本'}
              </small>
            </button>
          ))
        ) : (
          <p className="muted">{a ? '未找到适用于当前版本的已发布方案。' : '当前没有引用知识。'}</p>
        )}
      </section>
      <section>
        <h3>
          <Network />
          相关公开案例 <span>{a?.history.length || 0}</span>
        </h3>
        {a?.history.length ? (
          <>
            <p className="muted">来自 RikkaHub Issues，仅供排查。</p>
            {a.history.slice(0, more ? a.history.length : 3).map((item) => (
              <IssueLink key={item.id} item={item} />
            ))}
            {a.history.length > 3 && (
              <button className="text-btn" onClick={() => setMore(!more)}>
                {more ? '收起' : '查看全部 ' + a.history.length + ' 条'}
                <ChevronDown />
              </button>
            )}
          </>
        ) : (
          <p className="muted">可在案例库继续检索。</p>
        )}
        <button className="text-btn more-search" onClick={() => go('search')}>
          <Search />
          检索案例库
        </button>
      </section>
    </>
  )
}

function Runs({ items, data, id }: { items: Run[]; data: Workspace; id: number }) {
  const [run, set] = useState<Run>()
  const [error, setError] = useState('')
  async function show(n: number) {
    if (run?.id === n) {
      set(undefined)
      return
    }
    try {
      set(await api<Run>(data.space, 'tickets/' + id + '/runs/' + n))
      setError('')
    } catch (e) {
      setError(errorText(e))
    }
  }
  return (
    <>
      {!items.length && <Empty title="暂无诊断记录" />}
      <ErrorBox message={error} />
      {items.map((j) => (
        <article className="run" key={j.id}>
          <header>
            <strong>{modelName(j.engine, j.kind)}</strong>
            <small>
              #{j.id} · {runStates[j.status]}
            </small>
            <time>{date(j.created_at)}</time>
          </header>
          {j.details.trace?.map((tr, i) => (
            <div className="trace" key={i}>
              <CheckCircle2 size={15} />
              <span>{toolNames[tr.tool]}</span>
              <span>{tr.detail}</span>
              <time>{tr.ms} ms</time>
            </div>
          ))}
          {j.fault && <ErrorBox message={j.fault} />}
          <div className="spread">
            <small>
              工单 v{j.revision} · {j.duration_ms != null ? j.duration_ms + ' ms' : runStates[j.status]}
              {j.details.usage?.length
                ? ' · ' + j.details.usage.reduce((v, u) => v + u.input + u.output, 0) + ' tokens'
                : ''}
            </small>
            <button className="text-btn" onClick={() => show(j.id)}>
              {run?.id === j.id ? '收起' : '查看回执'}
            </button>
          </div>
          {run?.id === j.id && (
            <div className="run-receipt">
              {run.details.review && <b>标题复核 · {categoryName(run.details.review.label)}</b>}
              {run.details.proposal && (
                <>
                  <b>历史草稿 · 仅供复核</b>
                  <p>{run.details.proposal.message}</p>
                  {run.details.proposal.guides.map((g) => (
                    <small key={g.id}>
                      知识 #{g.id} · v{g.seq} · {g.title}
                    </small>
                  ))}
                </>
              )}
              {run.details.usage?.map((u, i) => (
                <p key={i}>
                  第 {i + 1} 轮 · 输入 {u.input} / 输出 {u.output} · {u.ms} ms
                </p>
              ))}
              {run.details.peak_cny != null && run.details.peak_cny > 0 && (
                <p>按高峰价估算 ¥{run.details.peak_cny}</p>
              )}
              {run.source_hash && <small>输入摘要 SHA-256 · {run.source_hash}</small>}
            </div>
          )}
        </article>
      ))}
    </>
  )
}
