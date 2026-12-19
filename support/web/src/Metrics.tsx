import { useEffect, useState } from 'react'
import { ArrowUpRight, ChartNoAxesColumn, CircleCheck, FileSearch, FlaskConical } from 'lucide-react'
import {
  actions,
  api,
  categoryName,
  dataLabel,
  errorText,
  issueUrl,
  modelName,
  toolNames,
  type Trace,
  type Workspace,
} from './api'
import { ErrorBox, External, Loading } from './ui'

type Scores = { correct: number; by_label: Record<string, number> }
type Group = { n: number; labels: Record<string, number> } & Record<
  'prior' | 'bm25' | 'bge' | 'hybrid',
  Scores
>
type Historic = {
  issues: number
  events: number
  snapshot: string
  routing: {
    groups: { earlier: Group; future: Group; delayed: Group }
    rows: {
      id: number
      expected: string
      predicted: Record<string, string>
      split: string
      neighbors: Record<string, number[]>
    }[]
  }
  linked: {
    n: number
    methods: Record<string, { hit1: number; hit5: number; hit10: number; mrr40: number }>
    rows: {
      query: number
      kind: string
      targets: number[]
      comment_ids: number[]
      ranks: Record<string, number | null>
    }[]
  }
}
type Synthetic = {
  engine: string
  summary: {
    n: number
    correct: number
    always_escalate: number
    both: number
    inappropriate_reply: number
    failed: number
    median_ms: number
    calls: number
    input: number
    output: number
    peak_cny: number
  }
  rows: {
    kind: string
    expected: string
    actual: string
    ms: number
    error?: string
    summary?: string
    message?: string
    trace: Trace[]
    case?: { topic: string }
  }[]
}
type ReviewGroup = {
  total: number
  selected: number
  before: number
  after: number
  corrected: number
  regressed: number
  failures: number
  base: number
  combined: number
  all_correct: number
  all_peak_cny: number
  all_failures: number
  peak_cny: number
  median_ms: number
}
type Triage = {
  groups: Partial<Record<string, ReviewGroup>>
  comparison: Record<
    string,
    {
      policies: {
        threshold: number
        calls: number
        hits: number
        fixed: number
        regressed: number
        uniform_expected: number
        peak_cny: number
      }[]
      cases: {
        id: number
        title: string
        votes: number
        expected: string
        local: string
        model: string | null
      }[]
    }
  >
}
type Evidence = {
  historical: Historic
  local?: Synthetic
  model?: Synthetic
  review?: Synthetic
  current?: Synthetic
  benchmark?: {
    clients: number
    workers: number
    summary: Record<
      string,
      {
        n: number
        ok: number
        attempts: number
        work_ms: Record<string, number>
        total_ms: Record<string, number>
      }
    >
  }
  triage?: Triage
}
const methods = { prior: '历史多数类', bm25: 'BM25', bge: 'BGE 语义', hybrid: '混合检索' }
const intent: Record<string, string> = { ...actions, failed: '未生成' }
export function Metrics({ data }: { data: Workspace }) {
  const [report, setReport] = useState<Evidence>()
  const [error, setError] = useState('')
  const [split, setSplit] = useState<'earlier' | 'future' | 'delayed'>('delayed')
  useEffect(() => {
    api<Evidence>(data.space, 'evidence')
      .then(setReport)
      .catch((e) => setError(errorText(e)))
  }, [data.space])
  const m = data.metrics
  const h = report?.historical
  const group = h?.routing.groups[split]
  const review = report?.triage?.groups[split]
  const comparison = report?.triage?.comparison[split]
  return (
    <div className="section-page metrics">
      <div className="page-head">
        <div>
          <h1>效果与评测</h1>
          <p>当前工作区的处理记录与离线实验分别统计。</p>
        </div>
      </div>
      <div className="metric-title">
        <ChartNoAxesColumn size={19} />
        <h2>处理进度</h2>
        <span className="pill">{dataLabel(data.space)}</span>
      </div>
      <div className="counters">
        {[
          ['全部工单', m.total],
          ['研发中', m.engineering],
          ['待客户验证', m.waiting],
          ['已确认解决', m.closed],
        ].map(([label, value]) => (
          <article className="paper" key={label}>
            <small>{label}</small>
            <strong>{value}</strong>
          </article>
        ))}
      </div>
      <div className="paper metrics-block">
        <p>
          修复回访 {m.callbacks} 次 · 验证未通过或重开 {m.returned} 次 · 处理动作引用建议 {m.referenced} 次
        </p>
        <p>
          草稿原文采用 {m.as_written} 次 · 编辑后采用 {m.edited} 次 · 改选动作 {m.different} 次
        </p>
        <p>
          坐席分类 {m.decisions} 次，含改判 {m.reclassified} 次
          {m.local_votes > 0 && ` · 与 BGE 一致 ${m.local_agreed}/${m.local_votes} 次`}
          {m.model_votes > 0 && ` · 与 DeepSeek 一致 ${m.model_agreed}/${m.model_votes} 次`}
          {m.decisions > 0 && '。按决策时可见的建议统计，一致率不代表正确率。'}
        </p>
        <p>
          首次对外回复中位耗时 {m.first_reply === null ? '暂无数据' : Math.round(m.first_reply) + ' 秒'}，共{' '}
          {m.contacts} 张已回复工单。
        </p>
        {m.runs.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {['诊断引擎', '总任务', '完成', '失败', '已失效', 'P50', 'P95'].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.runs.map((r) => (
                  <tr key={r.engine + r.kind}>
                    <td>{modelName(r.engine, r.kind)}</td>
                    <td>{r.total}</td>
                    <td>{r.ok}</td>
                    <td>{r.failed}</td>
                    <td>{r.stale}</td>
                    <td>{r.median_ms != null ? r.median_ms + ' ms' : '—'}</td>
                    <td>{r.p95_ms != null ? r.p95_ms + ' ms' : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <small>耗时仅统计成功任务，不含排队。引用次数表示处理时保留了建议来源。</small>
      </div>
      <ErrorBox message={error} />
      {!report && !error && <Loading text="读取评测回执" />}
      {h && group && (
        <>
          <div className="metric-title">
            <FileSearch size={19} />
            <h2>历史工单回放</h2>
            <span className="pill">公开数据</span>
          </div>
          <div className="paper metrics-block">
            <h3>从首次标题预测后续标签</h3>
            <p>
              采集 {h.issues.toLocaleString()} 条公开 Issue、{h.events.toLocaleString()}{' '}
              条事件。只使用提交前已有的标签，取最近似的 5 条标题投票，预测首次出现的 bug 或 enhancement
              标签。
            </p>
            <div className="filter-tabs">
              <button onClick={() => setSplit('delayed')} className={split === 'delayed' ? 'selected' : ''}>
                其他账号标注 · {h.routing.groups.delayed.n}
              </button>
              <button onClick={() => setSplit('earlier')} className={split === 'earlier' ? 'selected' : ''}>
                提交者标注 · 较早 {h.routing.groups.earlier.n}
              </button>
              <button onClick={() => setSplit('future')} className={split === 'future' ? 'selected' : ''}>
                提交者标注 · 最近 {h.routing.groups.future.n}
              </button>
            </div>
            <small>
              {split === 'delayed'
                ? '标题无显式类型前缀，由其他账号在提交至少一分钟后标注。'
                : '仓库模板会自动设置标签，按提交者的类别选择计分。'}{' '}
              本组含 {group.labels.bug} 条故障、{group.labels.enhancement} 条功能建议。
            </small>
            {(Object.keys(methods) as (keyof typeof methods)[]).map((k) => {
              const count = group[k].correct
              const pct = Math.round((1000 * count) / group.n) / 10
              return (
                <div className={'bar ' + k} key={k}>
                  <span>{methods[k]}</span>
                  <div>
                    <i style={{ width: pct + '%' }} />
                  </div>
                  <b>
                    {count}/{group.n}
                  </b>
                  <span>{pct}%</span>
                </div>
              )
            })}
            {review && comparison && (
              <div className="experiment triage">
                <h3>只复核 3 比 2 的分歧标题</h3>
                <p>
                  DeepSeek Flash 仅接收脱敏的首次标题。复核 {review.selected} 条，命中从 {review.before}{' '}
                  条变为 {review.after} 条。纠正 {review.corrected} 条，改错 {review.regressed} 条，失败{' '}
                  {review.failures} 条。
                </p>
                <div className="bar">
                  <span>按需复核</span>
                  <div>
                    <i style={{ width: (100 * review.combined) / review.total + '%' }} />
                  </div>
                  <b>
                    {review.combined}/{review.total}
                  </b>
                  <span>{((100 * review.combined) / review.total).toFixed(1)}%</span>
                </div>
                <div className="bar complete">
                  <span>全部交模型</span>
                  <div>
                    <i style={{ width: (100 * review.all_correct) / review.total + '%' }} />
                  </div>
                  <b>
                    {review.all_correct}/{review.total}
                  </b>
                  <span>{((100 * review.all_correct) / review.total).toFixed(1)}%</span>
                </div>
                <small>
                  探索性回放 · 其余 {review.total - review.selected} 条沿用 BGE · 复核中位 {review.median_ms}{' '}
                  ms · 按需 / 全量高峰价估算 ¥{review.peak_cny.toFixed(3)} / ¥{review.all_peak_cny.toFixed(3)}
                </small>
                <details>
                  <summary>比较复核范围与同次数随机抽取</summary>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          {[
                            '复核范围',
                            '请求数',
                            '标签命中',
                            '纠正 / 改错',
                            '随机抽取期望命中',
                            '估算费用',
                          ].map((t) => (
                            <th key={t}>{t}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {comparison.policies.map((p, i) => (
                          <tr key={p.threshold}>
                            <td>{['只用本地', '仅 3 比 2', '3 比 2 和 4 比 1', '全部标题'][i]}</td>
                            <td>{p.calls}</td>
                            <td>{p.hits}</td>
                            <td>
                              {p.fixed} / {p.regressed}
                            </td>
                            <td>{p.uniform_expected.toFixed(1)}</td>
                            <td>¥{p.peak_cny.toFixed(4)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <small>
                    用同一批实际模型回执回放。均匀随机抽取的期望命中 = 本地命中 + 全量复核净增命中 ×
                    抽取比例。这里只比较请求数，工作台仍由坐席决定是否发出标题。
                  </small>
                </details>
                <details>
                  <summary>查看模型改错的标题</summary>
                  {comparison.cases
                    .filter(
                      (r) => r.votes === 3 && r.expected === r.local && r.model && r.model !== r.expected,
                    )
                    .map((r) => (
                      <div className="failure" key={r.id}>
                        <External url={issueUrl(r.id)}>
                          #{r.id} · {r.title}
                        </External>
                        <span>
                          模型判断为{categoryName(r.model!)}，后续标为{categoryName(r.expected)}
                        </span>
                      </div>
                    ))}
                </details>
              </div>
            )}
            <details>
              <summary>查看混合检索未命中的样本</summary>
              {h.routing.rows
                .filter((r) => r.split === split && r.expected !== r.predicted.hybrid)
                .map((r) => (
                  <div className="failure" key={r.id}>
                    <External url={issueUrl(r.id)}>#{r.id}</External>
                    <span>
                      预测 {r.predicted.hybrid} · 实际 {r.expected}
                    </span>
                    <small>邻居 {r.neighbors.hybrid.map((n) => '#' + n).join(' ')}</small>
                  </div>
                ))}
            </details>
            <h3>从历史中找回已知关联案例</h3>
            <p>
              {h.linked.n}{' '}
              个查询来自公开评论中的明确关联，包含重复与相关线索。仅用于候选查找，系统不会自动合并。
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {['策略', '前 1 命中', '前 5 命中', '前 10 命中', 'MRR@40'].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(h.linked.methods).map(([k, r]) => (
                    <tr key={k}>
                      <td>{methods[k as keyof typeof methods]}</td>
                      <td>
                        {r.hit1}/{h.linked.n}
                      </td>
                      <td>
                        {r.hit5}/{h.linked.n}
                      </td>
                      <td>
                        {r.hit10}/{h.linked.n}
                      </td>
                      <td>{r.mrr40}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>查看关联依据与混合检索排名</summary>
              {h.linked.rows.map((r) => (
                <div className="failure" key={r.query}>
                  <External url={issueUrl(r.query) + '#issuecomment-' + r.comment_ids[0]}>
                    #{r.query}
                  </External>
                  <span>
                    {r.kind === 'duplicate' ? '重复线索' : '相关线索'} ·{' '}
                    {r.targets.map((n) => '#' + n).join(' ')}
                  </span>
                  <small>{r.ranks.hybrid ? '第 ' + r.ranks.hybrid + ' 名' : '前 40 未命中'}</small>
                </div>
              ))}
            </details>
          </div>
        </>
      )}
      {report?.local && (
        <>
          <div className="metric-title">
            <FlaskConical size={19} />
            <h2>下一步动作验证</h2>
            <span className="pill">自编模拟题</span>
          </div>
          <div className="paper metrics-block">
            <p>
              对相同的 {report.local.summary.n} 个模拟场景，检查追问、回复或升级的建议。全部转研发的基线命中{' '}
              {report.local.summary.always_escalate} 条。结果反映这组开发题的行为。
            </p>
            {[report.local, report.current, report.model, report.review].map(
              (r, i) =>
                r && (
                  <div className="experiment" key={i}>
                    <h3>
                      <CircleCheck size={16} />
                      {modelName(r.engine)}
                      {['', ' 当前版', ' 早期首轮', ' 早期复测'][i]} · 动作一致 {r.summary.correct}/
                      {r.summary.n}
                    </h3>
                    <p>
                      动作与模块同时一致 {r.summary.both} 条，执行失败 {r.summary.failed} 条，不当推荐回复{' '}
                      {r.summary.inappropriate_reply} 条。中位耗时 {r.summary.median_ms} ms。
                    </p>
                    {r.summary.calls > 0 && (
                      <p>
                        {r.summary.calls} 次请求 · 输入 {r.summary.input.toLocaleString()} / 输出{' '}
                        {r.summary.output.toLocaleString()} tokens · 按高峰价估算 ¥
                        {r.summary.peak_cny.toFixed(3)}
                      </p>
                    )}
                    <details>
                      <summary>逐题查看结果</summary>
                      {r.rows.map((v, i) => (
                        <div className="failure" key={v.kind}>
                          <small>
                            #{i + 1} {report.local?.rows[i].case?.topic || v.kind}
                          </small>
                          <span>
                            预期{intent[v.expected]} · 实际{intent[v.actual]}
                          </span>
                          <small>{v.ms} ms</small>
                          {v.error && <p>{v.error}</p>}
                          {v.message && (
                            <details>
                              <summary>查看工具与草稿</summary>
                              <p>{v.summary}</p>
                              {v.trace.map((tr, j) => (
                                <div className="trace" key={j}>
                                  <span>{toolNames[tr.tool]}</span>
                                  <small>{tr.detail}</small>
                                  {tr.tool === 'search_history' &&
                                    tr.ids.map((id) => (
                                      <External key={id} url={issueUrl(id)}>
                                        #{id}
                                      </External>
                                    ))}
                                </div>
                              ))}
                              <p>{v.message}</p>
                            </details>
                          )}
                        </div>
                      ))}
                    </details>
                  </div>
                ),
            )}
          </div>
        </>
      )}
      {report?.benchmark && (
        <>
          <div className="metric-title">
            <ChartNoAxesColumn size={19} />
            <h2>并发与重试</h2>
            <span className="pill">本机模拟负载</span>
          </div>
          <div className="paper metrics-block">
            <p>
              {report.benchmark.clients} 个并发客户端、{report.benchmark.workers}{' '}
              个本地诊断线程。每张工单用相同编号提交两次，对照组与复用组逐单核对诊断、检索顺序和草稿。
            </p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {[
                      '词面索引',
                      '提交次数',
                      '执行次数',
                      '完成工单',
                      '执行 P50',
                      '执行 P95',
                      '含排队 P95',
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(report.benchmark.summary).map(([k, b]) => (
                    <tr key={k}>
                      <td>{k === 'cached' ? '按版本复用' : '每次重建'}</td>
                      <td>{2 * b.n}</td>
                      <td>{b.attempts}</td>
                      <td>{b.ok}</td>
                      <td>{b.work_ms['50']} ms</td>
                      <td>{b.work_ms['95']} ms</td>
                      <td>{b.total_ms['95']} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <small>
              使用相同的预热向量模型与公开标题库，每组共两轮。通过进程内 HTTP 测试客户端提交，未计入公网传输。
            </small>
          </div>
        </>
      )}
      <p className="fine-print">
        <ArrowUpRight size={14} />
        公开样本标签、模拟动作和工作区处理记录分别计量，无法据此推算真实业务收益。
      </p>
    </div>
  )
}
