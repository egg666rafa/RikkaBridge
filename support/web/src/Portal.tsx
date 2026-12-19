import { useEffect, useState } from 'react'
import { ArrowLeft, CheckCircle2, MessagesSquare, RefreshCw } from 'lucide-react'
import {
  api,
  dataLabel,
  errorText,
  receiptUrl,
  type Portal as Data,
  type Space,
  type FormValues,
} from './api'
import {
  Brand,
  CopyButton,
  Environment,
  ErrorBox,
  EventList,
  Form,
  Loading,
  ReportFields,
  Status,
} from './ui'
import { useChanges } from './useChanges'

export default function Portal({ token }: { token: string }) {
  const [space, number] = token.split('.') as [Space, string | undefined]
  const [record, setRecord] = useState<Data>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [choice, choose] = useState('')
  const [base, setBase] = useState(0)
  function setChoice(next: string) {
    setBase(record?.revision || 0)
    choose(next)
  }
  async function load() {
    if (!number) return
    try {
      setRecord(await api<Data>(space, 'portal/' + number, undefined, token))
      setError('')
    } catch (e) {
      setError(errorText(e))
    }
  }
  useEffect(() => {
    void load()
  }, [token])
  useChanges(space, number ? 'portal/' + number + '/changes' : '', token, () => {
    if (!choice) void load()
  })
  async function send(form: FormValues) {
    setBusy(true)
    setError('')
    try {
      if (!number) {
        const result = await api<{ receipt: string }>(
          space,
          'portal',
          { ...form, reporter: form.reporter || '匿名反馈' },
          '',
        )
        location.replace(receiptUrl(result.receipt))
      } else {
        await api(space, 'portal/' + number, { ...form, action: choice, revision: base }, token)
        setChoice('')
        await load()
      }
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  const labels: Record<string, string> = {
    confirm: '确认已解决',
    reject: '仍未解决',
    reopen: '重新打开',
    supplement: '补充信息',
  }
  return (
    <div className="portal">
      <header className="portal-top">
        <Brand />
        <span>技术支持</span>
        <span className="mode">{dataLabel(space)}</span>
      </header>
      <main>
        {!number ? (
          <>
            <div className="portal-intro">
              <MessagesSquare />
              <h1>遇到了什么问题？</h1>
              <p>提交后会生成专属回执，可以在本机查看进度和回复。</p>
            </div>
            <section className="paper">
              <Form submit={send} label="提交反馈" busy={busy} error={error}>
                <ReportFields />
              </Form>
            </section>
          </>
        ) : record ? (
          <>
            <div className="spread">
              <a className="outlink" href={receiptUrl(space)}>
                <ArrowLeft size={15} />
                提交其他问题
              </a>
              <button onClick={load}>
                <RefreshCw />
                刷新进度
              </button>
            </div>
            <section className="paper portal-ticket">
              <div className="meta">
                <span>反馈 #{record.id}</span>
                <Status state={record.state} />
              </div>
              <h1>{record.topic}</h1>
              <div className="meta">
                {[record.product_version, record.device].filter(Boolean).join(' · ')}
              </div>
              <div className="notice">
                <span>请保存本机回执链接，持有者可查看和回复本单。</span>
                <CopyButton label="复制回执" text={receiptUrl(token)} />
              </div>
              <EventList items={record.history} />
              {record.state === 'closed' && (
                <div className="success-line">
                  <CheckCircle2 />
                  感谢确认，工单已解决。
                </div>
              )}
              {!choice ? (
                <div className="buttons end">
                  {record.state === 'verify' ? (
                    <>
                      <button onClick={() => setChoice('reject')}>仍未解决</button>
                      <button className="primary" onClick={() => setChoice('confirm')}>
                        确认已解决
                      </button>
                    </>
                  ) : record.state === 'closed' ? (
                    <button onClick={() => setChoice('reopen')}>重新打开</button>
                  ) : (
                    <button className="primary" onClick={() => setChoice('supplement')}>
                      补充信息
                    </button>
                  )}
                </div>
              ) : (
                <Form
                  submit={send}
                  label={choice === 'confirm' ? '确认结单' : labels[choice]}
                  busy={busy}
                  error={error}
                  close={() => {
                    setChoice('')
                    setError('')
                    void load()
                  }}
                >
                  <label>
                    {choice === 'confirm' ? '验证结果（可选）' : '请描述最新情况'}
                    <textarea
                      rows={3}
                      name="message"
                      maxLength={3000}
                      required={choice !== 'confirm'}
                      autoFocus
                    />
                  </label>
                  {choice !== 'confirm' && (
                    <Environment version={record.product_version} device={record.device} />
                  )}
                </Form>
              )}
              {!choice && <ErrorBox message={error} />}
            </section>
          </>
        ) : error ? (
          <ErrorBox message={error} />
        ) : (
          <Loading text="正在读取反馈" />
        )}
        <p className="fine-print">
          {space === 'demo' ? '演示区使用模拟工单，请勿录入真实个人信息。' : '本机反馈与模拟数据分开保存。'}{' '}
          回执仅限当前电脑访问。
        </p>
      </main>
    </div>
  )
}
