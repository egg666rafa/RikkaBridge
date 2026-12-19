import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  FileSearch,
  GitFork,
  Inbox as Tray,
  LogOut,
  Menu,
  MessagesSquare,
  PanelLeft,
  Plus,
  RefreshCw,
  UserRound,
  X,
} from 'lucide-react'
import {
  api,
  dataLabel,
  errorText,
  pending,
  receiptUrl,
  RequestError,
  session,
  type Detail,
  type Page,
  type Perform,
  type Space,
  type Workspace,
} from './api'
import { Brand, Dialog, ErrorBox, Form, Loading, ReportFields } from './ui'
import Inbox from './Inbox'
import { Cases, Engineering, Knowledge } from './Work'
import { Metrics } from './Metrics'
import Portal from './Portal'
import { useChanges } from './useChanges'
import './style.css'
import './responsive.css'

const nav = {
  inbox: { label: '工单收件箱', icon: Tray },
  engineering: { label: '研发协作', icon: GitFork },
  knowledge: { label: '处理知识库', icon: BookOpen },
  search: { label: '公开案例库', icon: FileSearch },
  metrics: { label: '效果与评测', icon: BarChart3 },
}
const user = session()
function App() {
  const [space, setSpace] = useState<Space>(user.space)
  const [page, setPage] = useState<Page>('inbox')
  const [selection, setSelection] = useState<Partial<Record<Page, number>>>({})
  const [data, setData] = useState<Workspace>()
  const [item, setItem] = useState<Detail>()
  const [error, setError] = useState('')
  const [fault, setFault] = useState('')
  const [busy, setBusy] = useState(false)
  const [manual, update] = useState(0)
  const [create, setCreate] = useState(false)
  const [showDetail, setShowDetail] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [profile, setProfile] = useState(false)
  const [toast, notice] = useState('')
  const selected = selection[page]
  const ticket = selection.inbox
  const top = useRef<HTMLDivElement>(null)
  function clear() {
    setError('')
  }
  function refresh() {
    update((x) => x + 1)
  }
  const online = useChanges(space, 'changes', user.staff, refresh)
  function go(p: Page, n?: number) {
    setDrawer(false)
    setProfile(false)
    clear()
    setPage(p)
    if (n) setSelection((v) => ({ ...v, [p]: n }))
    if (p === 'inbox') setShowDetail(Boolean(n))
    top.current?.scrollTo(0, 0)
  }
  useEffect(() => {
    let live = true
    async function load() {
      try {
        const summary = await api<Workspace>(space, 'workspace')
        if (!live) return
        setData(summary)
        setFault('')
        const current =
          summary.tickets.find((t) => t.id === ticket) ||
          summary.tickets.find((t) => ['new', 'active'].includes(t.state)) ||
          summary.tickets[0]
        if (page === 'inbox' && current) {
          if (!ticket || ticket !== current.id) {
            setSelection((v) => ({ ...v, inbox: current.id }))
            return
          }
          const detail = await api<Detail>(space, 'tickets/' + current.id)
          if (live) setItem(detail)
        }
      } catch (e) {
        if (live) setFault(errorText(e))
      }
    }
    void load()
    return () => {
      live = false
    }
  }, [space, manual, ticket, page])
  const running = data?.tickets.some((t) => pending(t.run_state)) || pending(item?.runs[0]?.status)
  useEffect(() => {
    if (online || !running) return
    const timer = window.setInterval(refresh, 1250)
    return () => clearInterval(timer)
  }, [running, online])
  useEffect(() => {
    const focus = () => {
      if (!document.querySelector('dialog[open]')) refresh()
    }
    window.addEventListener('focus', focus)
    return () => window.removeEventListener('focus', focus)
  }, [])
  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => notice(''), 3500)
    return () => clearTimeout(timer)
  }, [toast])
  const perform: Perform = async (path, values, success, after) => {
    if (busy) return
    setBusy(true)
    clear()
    try {
      const result = await api<{ id: number; defect_id?: number }>(space, path, values)
      notice(success)
      after?.(result)
      refresh()
    } catch (e) {
      setError(errorText(e))
      if (e instanceof RequestError && e.code === 409) refresh()
    } finally {
      setBusy(false)
    }
  }
  function switchSpace(next: Space) {
    setProfile(false)
    if (next === space) return
    sessionStorage.setItem('space', next)
    setData(undefined)
    setItem(undefined)
    setSelection({})
    setSpace(next)
    go('inbox')
  }
  const counts = {
    inbox: data?.tickets.filter((t) => t.state === 'new' || t.state === 'active').length,
    engineering: data?.defects.filter((d) => d.phase === 'open').length,
    knowledge: data?.articles.filter((a) => a.status === 'draft').length,
    metrics: 0,
    search: 0,
  }
  function links(keys: Page[]) {
    return keys.map((k) => {
      const Icon = nav[k].icon
      return (
        <button key={k} className={page === k ? 'on' : ''} onClick={() => go(k)}>
          <Icon />
          {nav[k].label}
          {!!counts[k] && <span>{counts[k]}</span>}
        </button>
      )
    })
  }
  const canCreate = !!data && ['owner', 'support', 'demo'].includes(data.role)
  return (
    <div className={'app' + (drawer ? ' drawer-open' : '')}>
      {drawer && <button className="veil" onClick={() => setDrawer(false)} aria-label="关闭导航" />}
      <aside className="sidebar">
        <Brand />
        <nav>
          <small>工作区</small>
          {links(['inbox', 'engineering', 'knowledge'])}
          <small>数据与验证</small>
          {links(['search', 'metrics'])}
        </nav>
        <div className="sidebar-bottom">
          <div className="index-info">
            <Database />
            <span>
              公开案例索引<strong>{data?.public_cases.toLocaleString() || '—'} 条</strong>
            </span>
          </div>
          {profile && (
            <div className="profile">
              {(['demo', 'personal'] as const).map((k) => (
                <button key={k} onClick={() => switchSpace(k)} disabled={k === 'personal' && !user.staff}>
                  {dataLabel(k)}
                  {k === space && <Check />}
                </button>
              ))}
              {user.staff ? (
                <button
                  onClick={() => {
                    sessionStorage.removeItem('desk')
                    sessionStorage.removeItem('space')
                    location.reload()
                  }}
                >
                  <LogOut />
                  退出本机身份
                </button>
              ) : (
                <small>使用本机启动脚本的个人入口可处理自己的反馈。</small>
              )}
            </div>
          )}
          <button className="identity" onClick={() => setProfile(!profile)}>
            <span className="avatar">
              <UserRound size={17} />
            </span>
            <span>
              {data?.name || '本机工作台'}
              <small>{dataLabel(space)}</small>
            </span>
            <ChevronDown size={15} />
          </button>
        </div>
      </aside>
      <div className="shell">
        <header className="topbar">
          <button className="icon menu" aria-label="打开导航" onClick={() => setDrawer(true)}>
            <Menu />
          </button>
          <div className="breadcrumbs">
            <PanelLeft size={16} />
            <span>支持工作台</span>
            <ChevronRight size={14} />
          </div>
          <b>{nav[page].label}</b>
          <span className={'mode ' + space}>{dataLabel(space)}</span>
          <span className="push" />
          <span className={'sync ' + (online ? 'connected' : '')}>
            <i />
            {online ? '实时同步' : '未连接实时同步'}
          </span>
          <button
            className="icon refresh"
            aria-label="刷新工作台"
            title="刷新工作台"
            onClick={() => {
              clear()
              refresh()
            }}
          >
            <RefreshCw size={16} />
          </button>
          <a
            href={receiptUrl(space)}
            aria-label="客户入口"
            className="portal-link"
            target="_blank"
            rel="noreferrer"
          >
            <MessagesSquare size={16} />
            <span>客户入口</span>
            <ArrowUpRight size={14} />
          </a>
          {canCreate && (
            <button
              className="primary"
              onClick={() => {
                clear()
                setCreate(true)
              }}
            >
              <Plus />
              新建工单
            </button>
          )}
        </header>
        {fault && (
          <div className="banner">
            <ErrorBox message={fault} />
            <button onClick={refresh}>重试</button>
            {user.staff && <button onClick={() => switchSpace('demo')}>演示区</button>}
          </div>
        )}
        {error && (
          <div className="banner">
            <ErrorBox message={error} />
            <button className="icon" onClick={clear} aria-label="关闭提示">
              <X />
            </button>
          </div>
        )}
        <div className="content" ref={top}>
          {data ? (
            (() => {
              const shared = { data, selected, go, perform, busy, error, clear }
              switch (page) {
                case 'inbox':
                  return (
                    <Inbox
                      {...shared}
                      item={item}
                      pick={(n) => go('inbox', n)}
                      showDetail={showDetail}
                      back={() => setShowDetail(false)}
                    />
                  )
                case 'engineering':
                  return <Engineering {...shared} />
                case 'knowledge':
                  return <Knowledge {...shared} />
                case 'search':
                  return <Cases data={data} />
                case 'metrics':
                  return <Metrics data={data} />
              }
            })()
          ) : !fault ? (
            <Loading />
          ) : null}
        </div>
      </div>
      {create && (
        <Dialog title="新建工单" close={() => setCreate(false)}>
          <Form
            label="提交工单"
            busy={busy}
            error={error}
            close={() => setCreate(false)}
            submit={(body) =>
              void perform(
                'tickets',
                { ...body, reporter: body.reporter || '匿名反馈' },
                '工单已创建，正在本地诊断',
                (r) => {
                  setCreate(false)
                  go('inbox', r.id)
                },
              )
            }
          >
            <div className="form-context">
              {space === 'demo' ? '模拟区 · 请使用虚构内容' : '本机区 · 仅本机处理'} · 提交后自动发起本地诊断
            </div>
            <ReportFields staff />
          </Form>
        </Dialog>
      )}
      {toast && (
        <div className="toast" role="status">
          <Check size={17} />
          {toast}
        </div>
      )}
    </div>
  )
}

const root = createRoot(document.getElementById('root')!)
function render() {
  const link = session().portal
  root.render(link ? <Portal key={link} token={link} /> : <App />)
}
window.addEventListener('hashchange', render)
render()
