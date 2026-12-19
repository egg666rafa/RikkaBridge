import { useEffect, useRef, useState, type ReactNode, type FormEvent } from 'react'
import {
  AlertCircle,
  Check,
  Copy,
  ExternalLink,
  LoaderCircle,
  Search,
  X,
  ArrowUpRight,
  ArrowUp,
  ArrowDown,
  Minus,
} from 'lucide-react'
import {
  states,
  priorities,
  areas,
  events,
  categoryName,
  date,
  type State,
  type Ticket,
  type Issue,
  type FormValues,
  type EventItem,
} from './api'

export function Brand() {
  return (
    <div className="brand">
      <img alt="" src="/mark.svg" />
      <span>RikkaBridge</span>
    </div>
  )
}
export function Status({ state }: { state: State }) {
  return (
    <span className={'status ' + state}>
      <i />
      {states[state]}
    </span>
  )
}
export function Priority({ value }: { value: Ticket['priority'] }) {
  const Icon = { urgent: ArrowUp, normal: Minus, low: ArrowDown }[value]
  return (
    <span className={'priority ' + value}>
      <Icon size={14} strokeWidth={2.5} />
      {priorities[value]}
    </span>
  )
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Search size={21} />
      </div>
      <b>{title}</b>
      {children}
    </div>
  )
}
export function Loading({ text = '正在读取工作台' }: { text?: string }) {
  return (
    <div className="loading">
      <LoaderCircle className="spin" size={18} />
      {text}
    </div>
  )
}
export function ErrorBox({ message }: { message: string }) {
  return message ? (
    <div className="error" role="alert">
      <AlertCircle size={16} />
      {message}
    </div>
  ) : null
}
export function Dialog({
  title,
  children,
  close,
}: {
  title: string
  children: ReactNode
  close: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
    >
      <header>
        <h2>{title}</h2>
        <button type="button" className="icon" aria-label="关闭弹窗" onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  )
}
export function Form({
  children,
  submit,
  label,
  busy,
  error,
  close,
  blocked,
}: {
  children: ReactNode
  submit: (body: FormValues) => void
  label: string
  busy: boolean
  error?: string
  close?: () => void
  blocked?: boolean
}) {
  const last = useRef<{ contents: string; request_id: string } | null>(null)
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.currentTarget)) as FormValues
    const contents = JSON.stringify(fields)
    if (last.current?.contents !== contents) last.current = { contents, request_id: crypto.randomUUID() }
    submit({ ...fields, request_id: last.current.request_id })
  }
  return (
    <form className="edit-form" onSubmit={save}>
      <div className="form-body">
        {children}
        <ErrorBox message={error || ''} />
      </div>
      <footer>
        {close && (
          <button disabled={busy} type="button" onClick={close}>
            取消
          </button>
        )}
        <button disabled={busy || blocked} type="submit" className="primary">
          {busy && <LoaderCircle className="spin" size={15} />}
          {label}
        </button>
      </footer>
    </form>
  )
}
export function SearchBox({
  value,
  set,
  placeholder,
}: {
  value: string
  set: (s: string) => void
  placeholder: string
}) {
  return (
    <div className="search-box">
      <Search size={16} />
      <input
        value={value}
        aria-label={placeholder}
        placeholder={placeholder}
        onChange={(e) => set(e.target.value)}
      />
      {value && (
        <button className="icon" type="button" aria-label="清除搜索" onClick={() => set('')}>
          <X size={15} />
        </button>
      )}
    </div>
  )
}
export function Environment({ version = '', device = '' }: { version?: string; device?: string }) {
  return (
    <div className="form-pair">
      <label>
        应用版本
        <input name="product_version" defaultValue={version} maxLength={48} placeholder="例如 2.3.0" />
      </label>
      <label>
        设备和系统
        <input name="device" maxLength={100} defaultValue={device} placeholder="例如 Pixel 8 · Android 15" />
      </label>
    </div>
  )
}
export function ReportFields({ staff = false }: { staff?: boolean }) {
  return (
    <>
      <label>
        问题标题
        <input required autoFocus name="topic" maxLength={130} placeholder="一句话概括问题" />
      </label>
      <label>
        问题描述
        <textarea
          required
          name="body"
          rows={5}
          maxLength={3000}
          placeholder="做了什么、预期结果、实际看到什么？请勿粘贴密钥或个人信息。"
        />
      </label>
      <Environment />
      <div className="form-pair">
        <label>
          反馈人代称
          <input name="reporter" maxLength={48} placeholder="留空为匿名反馈" />
        </label>
        {staff && (
          <label>
            优先级
            <select name="priority" defaultValue="normal">
              {Object.entries(priorities).map(([k, v]) => (
                <option value={k} key={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </>
  )
}
export function GuideFields({
  title,
  content,
  area,
  applies,
  edit = false,
}: {
  title: string
  content: string
  area: string
  applies: string
  edit?: boolean
}) {
  return (
    <>
      <label>
        知识标题
        <input name="title" required maxLength={130} defaultValue={title} />
      </label>
      <label>
        处理方法
        <textarea name="content" required rows={6} maxLength={3000} defaultValue={content} />
      </label>
      <div className="form-pair">
        {!edit && (
          <label>
            所属模块
            <select name="area" defaultValue={area}>
              {areas.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        )}
        <label>
          适用版本
          <input name="applies" defaultValue={applies} maxLength={80} placeholder="例如 >=2.0,<3.0" />
        </label>
      </div>
      <small>版本留空表示所有版本。请移除个人信息，只保留可复用的排查步骤。</small>
    </>
  )
}
export function IssueLink({ item, wide = false }: { item: Issue; wide?: boolean }) {
  return (
    <a href={item.url} className={'issue-link' + (wide ? ' wide' : '')} target="_blank" rel="noreferrer">
      <span>
        <strong>#{item.id}</strong>
        <small>{item.opened}</small>
        <ArrowUpRight size={14} />
      </span>
      <span>{item.title}</span>
    </a>
  )
}
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [status, set] = useState('')
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text)
          set('已复制')
        } catch {
          set('复制失败，请手动选择')
        }
        setTimeout(() => set(''), 2200)
      }}
    >
      {status === '已复制' ? <Check /> : <Copy />}
      {status || label}
    </button>
  )
}
export function External({ url, children }: { url: string; children: ReactNode }) {
  return (
    <a href={url} target="_blank" rel="noreferrer" className="outlink">
      {children}
      <ExternalLink size={13} />
    </a>
  )
}
export function EventList({
  items,
  internal = false,
}: {
  items: Pick<EventItem, 'action' | 'created_at' | 'message'>[]
  internal?: boolean
}) {
  return (
    <div className="timeline">
      {items.map((it, i) => {
        const event = it as EventItem
        const incoming = ['submit', 'supplement', 'confirm', 'reject', 'reopen'].includes(it.action)
        return (
          <article key={i} className={incoming ? 'incoming' : ''}>
            <header>
              <strong>{events[it.action]}</strong>
              {internal && <small>{event.actor}</small>}
              <time>{date(it.created_at)}</time>
            </header>
            <p>{it.message}</p>
            {internal && event.details?.defect_id && <small>研发单 DEV-{event.details.defect_id}</small>}
            {internal && event.details?.run_id && <small>引用诊断 #{event.details.run_id}</small>}
            {internal && event.details?.local_label && (
              <small>
                当时的 BGE 建议为{categoryName(event.details.local_label)} · 诊断 #
                {event.details.diagnosis_id}
              </small>
            )}
            {internal && event.details?.model_label && (
              <small>
                DeepSeek 建议为{categoryName(event.details.model_label)} · 复核 #{event.details.review_id}
              </small>
            )}
          </article>
        )
      })}
    </div>
  )
}
