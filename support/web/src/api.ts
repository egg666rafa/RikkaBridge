export type Space = 'personal' | 'demo'
export const states = {
  new: '新工单',
  active: '处理中',
  waiting: '待补充',
  engineering: '研发中',
  verify: '待验证',
  closed: '已解决',
}
export type State = keyof typeof states
export const events: Record<string, string> = {
  submit: '提交反馈',
  claim: '接手工单',
  classify: '坐席分类',
  ask: '追问客户',
  respond: '发送方案',
  supplement: '补充信息',
  escalate: '新建研发单',
  link: '关联研发单',
  unlink: '取消关联',
  note: '内部备注',
  fix: '发起回访',
  confirm: '确认解决',
  reject: '验证未通过',
  reopen: '重新打开',
  draft: '提取知识',
}
export const priorities = { urgent: '紧急', normal: '普通', low: '低优先级' }
export const categories = { bug: '故障反馈', enhancement: '功能建议' }
export const areas = ['MCP', '模型接口', '对话', '更新', '语音', '其他']
export const actions = { ask: '追问客户', respond: '回复方案', escalate: '转给研发' }
export const toolNames: Record<string, string> = {
  inspect_case: '检查工单信息',
  search_history: '检索公开案例',
  lookup_guides: '核对已发布知识',
  find_defects: '查找在办研发单',
}
export const runStates: Record<string, string> = {
  queued: '等待执行',
  running: '诊断中',
  succeeded: '已完成',
  failed: '失败',
  stale: '已失效',
}
export const kStates = { draft: '待审核', published: '已发布', disputed: '暂停引用' }
export type Issue = { id: number; title: string; opened: string; url: string; similarity: number | null }
export type Ticket = {
  id: number
  topic: string
  body: string
  product_version: string
  device: string
  reporter: string
  priority: keyof typeof priorities
  state: State
  category: keyof typeof categories | null
  assignee: string
  defect_id: number | null
  created_at: string
  updated_at: string
  revision: number
  run_state?: string
  area?: string
}
export type EventItem = {
  revision: number
  action: string
  actor: string
  message: string
  details: {
    defect_id?: number
    run_id?: number
    local_label?: string
    model_label?: string
    diagnosis_id?: number
    review_id?: number
  }
  created_at: string
}
export type Guide = {
  id: number
  title: string
  applies: string
  content: string
  area: string
  seq: number
  ticket: number
}
export type Version = {
  status: keyof typeof kStates
  seq: number
  actor: string
  note: string
  created_at: string
  title: string
  content: string
  applies: string
}
export type Article = Guide & Version & { versions: Version[] }
export type Defect = {
  id: number
  area: string
  title: string
  details: string
  phase: 'open' | 'fixed'
  outcome: string
  revision: number
  release: string
  created_at: string
  tickets: Pick<Ticket, 'id' | 'topic' | 'state'>[]
  returns: { id: number; topic: string; message: string; action: 'reject' | 'reopen'; created_at: string }[]
}
export type Trace = { tool: string; ms: number; ids: number[]; detail: string }
export type Usage = { model: string; input: number; output: number; ms: number; hit: number }
export type Proposal = {
  run_id: number
  engine: 'local' | 'deepseek'
  area: string
  action: keyof typeof actions
  checks: string[]
  issues: string[]
  summary: string
  message: string
  guide_id?: number
  missing: string[]
  gate: string
  history: Issue[]
  defects: Defect[]
  guides: Guide[]
  trace: Trace[]
  usage: Usage[]
  related: number[]
  routing?: {
    label: string
    count: number
    votes: { id: number; category: string }[]
    review?: { label: string; run_id: number }
  }
}
export type Run = {
  id: number
  engine: string
  kind: string
  status: string
  revision: number
  created_at: string
  duration_ms: number
  fault: string
  details: {
    trace?: Trace[]
    usage?: Usage[]
    peak_cny?: number
    proposal?: Proposal
    review?: { label: string }
  }
  source_hash?: string
}
export type Detail = Ticket & {
  runs: Run[]
  history: EventItem[]
  receipt?: string
  analysis: Proposal | null
  resolution: string
  obsolete: boolean
}
export type Portal = Pick<
  Ticket,
  'id' | 'topic' | 'product_version' | 'device' | 'revision' | 'state' | 'created_at'
> & { history: Pick<EventItem, 'action' | 'message' | 'created_at'>[] }
export type Metrics = {
  total: number
  closed: number
  waiting: number
  engineering: number
  returned: number
  referenced: number
  decisions: number
  reclassified: number
  local_votes: number
  local_agreed: number
  model_votes: number
  model_agreed: number
  callbacks: number
  as_written: number
  edited: number
  different: number
  contacts: number
  first_reply: number | null
  runs: {
    engine: string
    kind: string
    total: number
    ok: number
    failed: number
    stale: number
    median_ms: number | null
    p95_ms: number | null
    peak_cny: number
  }[]
}
export type Workspace = {
  role: string
  name: string
  space: Space
  external: boolean
  public_cases: number
  tickets: Ticket[]
  defects: Defect[]
  articles: Article[]
  metrics: Metrics
}
export type Page = 'inbox' | 'engineering' | 'knowledge' | 'search' | 'metrics'
export type FormValues = Record<string, string | number | boolean | undefined>
export type Perform = (
  path: string,
  values: FormValues,
  success: string,
  after?: (result: { id: number; defect_id?: number }) => void,
) => Promise<void>
export const pending = (status?: string) => status === 'queued' || status === 'running'
export const live = (state: State) => ['new', 'active', 'waiting'].includes(state)
export const modelName = (engine: string, kind?: string) =>
  kind === 'category' ? 'DeepSeek 标题分类' : engine === 'local' ? '本地规则' : 'DeepSeek Flash'
export const categoryName = (label: string) => (label === 'bug' ? '故障反馈' : '功能建议')
export const date = (time: string) =>
  new Date(time).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
export const age = (time: string) => {
  const m = Math.max(0, Math.round((Date.now() - new Date(time).getTime()) / 60000))
  return m < 1
    ? '刚刚'
    : m < 60
      ? m + ' 分钟前'
      : m < 1440
        ? Math.floor(m / 60) + ' 小时前'
        : date(time).split(' ')[0]
}

export function session() {
  const link = new URLSearchParams(location.hash.slice(1))
  if (link.has('access')) {
    sessionStorage.setItem('desk', link.get('access')!)
    sessionStorage.setItem('space', 'personal')
    history.replaceState(null, '', location.pathname)
  }
  return {
    portal: link.get('portal'),
    staff: sessionStorage.getItem('desk') || '',
    space: (sessionStorage.getItem('space') === 'personal' ? 'personal' : 'demo') as Space,
  }
}

export class RequestError extends Error {
  constructor(
    public code: number,
    message: string,
  ) {
    super(message)
  }
}
export async function api<T>(
  space: Space,
  path: string,
  body?: FormValues,
  token = sessionStorage.getItem('desk') || '',
): Promise<T> {
  const headers: Record<string, string> = { 'X-Desk-Request': '1' }
  if (token) headers.Authorization = 'Bearer ' + token
  if (body) headers['Content-Type'] = 'application/json'
  const res = await fetch('/api/' + space + '/' + path, {
    method: body ? 'POST' : 'GET',
    headers,
    body: body ? JSON.stringify({ request_id: crypto.randomUUID(), ...body }) : undefined,
  })
  if (!res.ok) {
    const p = await res.json().catch(() => ({}))
    throw new RequestError(res.status, p.message || '服务返回错误 ' + res.status)
  }
  return res.json()
}
export const errorText = (error: unknown) =>
  error instanceof RequestError ? error.message : '连接工作台失败，请检查本机服务。'
export const receiptUrl = (receipt: string) => location.origin + '/#portal=' + receipt
export const issueUrl = (id: number) => 'https://github.com/rikkahub/rikkahub/issues/' + id
export const dataLabel = (space: Space) => (space === 'demo' ? '模拟数据' : '本机记录')
