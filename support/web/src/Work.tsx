import { useEffect, useState } from 'react'
import {
  ArrowRight,
  BookCheck,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  FileClock,
  GitFork,
  History,
  Pencil,
  RotateCcw,
  Search,
  ShieldAlert,
} from 'lucide-react'
import { api, date, errorText, kStates, type Issue, type Page, type Perform, type Workspace } from './api'
import { Dialog, Empty, ErrorBox, Form, GuideFields, IssueLink, Loading, SearchBox, Status } from './ui'

type Props = {
  data: Workspace
  selected?: number
  go: (page: Page, n?: number) => void
  perform: Perform
  busy: boolean
  error: string
  clear: () => void
}
export function Engineering({ data, selected, go, perform, busy, error, clear }: Props) {
  const [q, setQ] = useState('')
  const [editing, setEditing] = useState(false)
  const [fixedBase, setFixedBase] = useState({ id: 0, revision: 0 })
  const [phase, change] = useState('all')
  const items = data.defects.filter(
    (d) =>
      (d.phase === phase || phase === 'all') &&
      ('DEV-' + d.id + ' ' + d.title + ' ' + d.area).toLowerCase().includes(q.toLowerCase()),
  )
  const d = items.find((x) => x.id === selected) || items[0]
  const canFix = ['demo', 'owner', 'engineer'].includes(data.role)
  return (
    <div className="section-page">
      <div className="page-head">
        <div>
          <h1>研发协作</h1>
          <p>同一故障合并派单，修复后逐单回访。</p>
        </div>
        <SearchBox placeholder="搜索研发单" value={q} set={setQ} />
      </div>
      <div className="filter-tabs">
        {[
          ['all', '全部'],
          ['open', '待修复'],
          ['fixed', '已修复'],
        ].map(([k, title]) => (
          <button key={k} onClick={() => change(k)} className={k === phase ? 'selected' : ''}>
            {title}
            <span>{data.defects.filter((d) => k === 'all' || d.phase === k).length}</span>
          </button>
        ))}
      </div>
      {d ? (
        <div className="browse">
          <div className="picker">
            {items.map((item) => (
              <button
                key={item.id}
                className={'picker-item' + (item.id === d.id ? ' chosen' : '')}
                onClick={() => go('engineering', item.id)}
              >
                <div className="meta">
                  <GitFork size={15} />
                  DEV-{item.id}
                  <span className="push" />
                  {item.phase === 'open' ? '待修复' : '已修复'}
                </div>
                <strong>{item.title}</strong>
                <small>
                  {item.area} · {item.tickets.length} 张关联工单
                  {item.returns.length > 0 && <span className="return-count"> · {item.returns.length} 次退回或重开</span>}
                </small>
              </button>
            ))}
          </div>
          <article className="paper record engineering-record">
            <div className="meta">
              <span className="pill">DEV-{d.id}</span>
              {d.area}
              <span className="push" />
              {date(d.created_at)}
            </div>
            <h2>{d.title}</h2>
            {d.phase === 'fixed' ? (
              <>
                <div className="fix-info">
                  <b>
                    <CheckCircle2 size={16} /> 已登记修复 · {d.release}
                  </b>
                  <p>{d.outcome}</p>
                </div>
                <div className="release-counts" aria-label="客户验证进度" aria-live="polite">
                  <div><span><strong>{d.tickets.filter(t => t.state === 'closed').length}</strong> 张</span>已解决</div>
                  <div><span><strong>{d.tickets.filter(t => t.state === 'verify').length}</strong> 张</span>待客户验证</div>
                  <div className={d.returns.length ? 'attention' : ''}><span><strong>{d.returns.length}</strong> 次</span>退回或重开</div>
                </div>
                <details className="original-report">
                  <summary>查看报障原文和复现步骤</summary>
                  <p>{d.details}</p>
                </details>
              </>
            ) : (
              <p>{d.details}</p>
            )}
            {d.phase !== 'fixed' && canFix && (
              <button
                className="primary"
                onClick={() => {
                  clear()
                  setFixedBase({ id: d.id, revision: d.revision })
                  setEditing(true)
                }}
              >
                <CheckCircle2 />
                登记修复并回访
              </button>
            )}
            <h3>
              关联客户工单 <span>{d.tickets.length}</span>
            </h3>
            <p className="muted">{d.returns.length ? '退回或重开的工单已转回收件箱，下方保留原回访记录。' : '修复版本发出后，每位反馈人分别确认处理结果。'}</p>
            {d.tickets.map((t) => (
              <button className="list-row" key={t.id} onClick={() => go('inbox', t.id)}>
                <small>#{t.id}</small>
                <span>{t.topic}</span>
                <Status state={t.state} />
                <ChevronRight />
              </button>
            ))}
            {!d.tickets.length && <p>暂无关联工单。</p>}
            {d.returns.length > 0 && (
              <h3>
                退回与重开记录 <span>{d.returns.length}</span>
              </h3>
            )}
            {d.returns.map((r) => (
              <div className="followup" key={r.id}>
                <button className="text-btn" onClick={() => go('inbox', r.id)}>
                  #{r.id} · {r.topic}
                  <ChevronRight />
                </button>
                <p>
                  <b>{r.action === 'reject' ? '验证未通过' : '解决后重开'}</b> · {date(r.created_at)} ·{' '}
                  {r.message}
                </p>
              </div>
            ))}
            {editing && (
              <Dialog title="登记修复" close={() => setEditing(false)}>
                <Form
                  close={() => setEditing(false)}
                  busy={busy}
                  error={error}
                  label="登记并发起回访"
                  submit={(body) =>
                    void perform(
                      'defects/' + fixedBase.id + '/fix',
                      { ...body, revision: fixedBase.revision },
                      '已登记修复，关联客户工单进入待验证',
                      () => setEditing(false),
                    )
                  }
                >
                  <div className="form-context">
                    DEV-{d.id} · {d.title}
                  </div>
                  <label>
                    修复版本
                    <input autoFocus name="release" required maxLength={130} placeholder="例如 2.4.2" />
                  </label>
                  <label>
                    客户可见的验证方法
                    <textarea
                      required
                      name="outcome"
                      rows={5}
                      maxLength={3000}
                      placeholder="说明如何重新验证原问题"
                    />
                  </label>
                  <small>
                    将更新 {d.tickets.filter((t) => t.state === 'engineering').length}{' '}
                    张工单。只有反馈人能确认结单。
                  </small>
                </Form>
              </Dialog>
            )}
          </article>
        </div>
      ) : (
        <Empty title="没有匹配的研发单">
          <button onClick={() => go('inbox')}>
            打开工单箱
            <ArrowRight />
          </button>
        </Empty>
      )}
    </div>
  )
}

export function Knowledge({ data, selected, go, perform, busy, error, clear }: Props) {
  const [q, setQ] = useState('')
  const [mode, choose] = useState('')
  const [version, target] = useState(0)
  const [base, remember] = useState({ id: 0, revision: 0 })
  const labels: Record<string, string> = {
    publish: '审核发布',
    revise: '编辑草稿',
    dispute: '暂停引用',
    restore: '恢复版本',
  }
  const items = data.articles.filter((a) =>
    (a.title + ' ' + a.content + ' ' + a.area).toLowerCase().includes(q.toLowerCase()),
  )
  const a = items.find((x) => x.id === selected) || items[0]
  const canReview = ['demo', 'owner', 'reviewer'].includes(data.role)
  function action(mode: string, seq = 0) {
    clear()
    remember({ id: a.id, revision: a.seq })
    choose(mode)
    target(seq)
  }
  return (
    <div className="section-page">
      <div className="page-head">
        <div>
          <h1>处理知识库</h1>
          <p>从客户确认过的工单提取方案，按版本范围引用。</p>
        </div>
        <SearchBox value={q} set={setQ} placeholder="搜索知识标题或处理方法" />
      </div>
      {a ? (
        <div className="browse">
          <div className="picker">
            {items.map((item) => (
              <button
                className={'picker-item' + (item.id === a.id ? ' chosen' : '')}
                key={item.id}
                onClick={() => go('knowledge', item.id)}
              >
                <div className="meta">
                  <BookCheck size={15} />
                  KB-{item.id}
                  <span className="push" />
                  {kStates[item.status]}
                </div>
                <strong>{item.title}</strong>
                <small>
                  {item.area} · {item.applies || '不限版本'}
                </small>
              </button>
            ))}
          </div>
          <article className="paper record">
            <div className="meta">
              <span className={'pill ' + a.status}>{kStates[a.status]}</span>
              <span>v{a.seq}</span>
              <i className="dot" />
              {a.area}
              <span className="push" />
              <button className="text-btn" onClick={() => go('inbox', a.ticket)}>
                来源工单 #{a.ticket}
                <ExternalLink />
              </button>
            </div>
            <h2>{a.title}</h2>
            <p>{a.content}</p>
            <div className="versions">
              适用范围 <code>{a.applies || '不限版本'}</code>
            </div>
            {canReview && (
              <div className="buttons">
                {a.status === 'draft' && (
                  <button className="primary" onClick={() => action('publish')}>
                    <BookCheck />
                    审核发布
                  </button>
                )}
                <button onClick={() => action('revise')}>
                  <Pencil />
                  编辑草稿
                </button>
                {a.status !== 'disputed' && (
                  <button className="danger-text" onClick={() => action('dispute')}>
                    <ShieldAlert />
                    暂停引用
                  </button>
                )}
              </div>
            )}
            <h3>
              <History size={16} />
              版本历史
            </h3>
            {a.versions.map((v) => (
              <div className="version" key={v.seq}>
                <div className="meta">
                  <FileClock size={15} />
                  <b>v{v.seq}</b>
                  {kStates[v.status]}
                  <span className="push" />
                  {date(v.created_at)}
                </div>
                <p>
                  {v.actor} · {v.note}
                </p>
                <details>
                  <summary>查看版本内容</summary>
                  <b>{v.title}</b>
                  <p>{v.content}</p>
                  <small>{v.applies || '不限版本'}</small>
                </details>
                {canReview && v.status === 'published' && v.seq < a.seq && (
                  <button onClick={() => action('restore', v.seq)}>
                    <RotateCcw />
                    恢复 v{v.seq}
                  </button>
                )}
              </div>
            ))}
            {mode && (
              <Dialog title={labels[mode]} close={() => action('')}>
                <Form
                  busy={busy}
                  error={error}
                  close={() => action('')}
                  label={labels[mode]}
                  submit={(body) =>
                    void perform(
                      'articles/' + base.id,
                      { ...body, action: mode, revision: base.revision, target: version || undefined },
                      '知识状态已更新',
                      () => action(''),
                    )
                  }
                >
                  <div className="form-context">
                    KB-{a.id} · {a.title}
                    {version > 0 ? ' · 恢复到 v' + version : ''}
                  </div>
                  {mode === 'revise' && <GuideFields {...a} edit />}
                  {mode === 'revise' && a.status === 'published' && (
                    <small>新草稿需重新审核，在此期间暂停引用当前方案。</small>
                  )}
                  {mode === 'dispute' && <small>暂停后新诊断不会引用此方案，已有建议需要重新核对。</small>}
                  <label>
                    操作说明
                    <input name="note" required maxLength={130} placeholder="请填写审核或变更依据" />
                  </label>
                </Form>
              </Dialog>
            )}
          </article>
        </div>
      ) : (
        <Empty title="没有匹配的知识">
          <p>在已解决工单中选择“提取知识”。</p>
        </Empty>
      )}
    </div>
  )
}

export function Cases({ data }: { data: Workspace }) {
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [items, setItems] = useState<Issue[]>([])
  useEffect(() => {
    setItems([])
    setQuery('')
    setText('')
  }, [data.space])
  async function search(q: string) {
    if (!q.trim()) return
    setQuery(q)
    setText(q)
    setBusy(true)
    setError('')
    setItems([])
    try {
      setItems(await api<Issue[]>(data.space, 'search?q=' + encodeURIComponent(q)))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="section-page">
      <div className="page-head">
        <div>
          <h1>公开案例库</h1>
          <p>
            检索 {data.public_cases.toLocaleString()} 条 RikkaHub 公开 Issue
            标题。案例相似性不代表问题已解决。
          </p>
        </div>
      </div>
      <div className="case-search paper">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void search(text)
          }}
        >
          <SearchBox value={text} set={setText} placeholder="输入现象、产品模块或错误码" />
          <button disabled={busy || !text.trim()} className="primary" type="submit">
            <Search />
            检索
          </button>
        </form>
        <div className="buttons">
          {['SSE MCP 连接首次成功，第二次无法调用', 'Gemini 内置搜索与 MCP', 'DeepSeek 标题生成失败'].map(
            (q) => (
              <button type="button" key={q} disabled={busy} className="chip" onClick={() => void search(q)}>
                {q}
              </button>
            ),
          )}
        </div>
      </div>
      <ErrorBox message={error} />
      {busy ? (
        <Loading text="检索相关案例" />
      ) : items.length ? (
        <div className="case-grid">
          {items.map((item) => (
            <IssueLink key={item.id} item={item} wide />
          ))}
        </div>
      ) : (
        !error && (
          <Empty title={query ? '暂无可用的公开案例' : '输入工单现象开始检索'}>
            <p>使用 BM25 和 BGE 向量检索合并候选，点击标题可查看公开原文。</p>
          </Empty>
        )
      )}
    </div>
  )
}
