import { useEffect, useRef, useState } from 'react'
import type { Space } from './api'

// Use fetch so credentials stay in a header. Events contain no ticket text.
export function useChanges(space: Space, path: string, token: string, reload: () => void) {
  const [online, setOnline] = useState(false)
  const latest = useRef(reload)
  latest.current = reload
  useEffect(() => {
    if (!path) return
    let retry = 0,
      timer = 0
    const controller = new AbortController()
    const signal = controller.signal
    function refresh() {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => latest.current(), 180)
    }
    async function connect() {
      try {
        const res = await fetch('/api/' + space + '/' + path, {
          signal,
          headers: token ? { Authorization: 'Bearer ' + token } : {},
        })
        if (!res.ok || !res.body) {
          setOnline(false)
          return
        }
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
        let pending = ''
        while (!signal.aborted) {
          const { value, done } = await reader.read()
          if (done) break
          pending += value
          const messages = pending.split('\n\n')
          pending = messages.pop() || ''
          for (const m of messages) {
            if (m.startsWith('data:')) {
              setOnline(true)
              refresh()
            }
          }
        }
      } catch (e) {
        if (signal.aborted) return
      }
      if (!signal.aborted) {
        setOnline(false)
        retry = window.setTimeout(connect, 4000)
      }
    }
    void connect()
    return () => {
      controller.abort()
      clearTimeout(retry)
      clearTimeout(timer)
    }
  }, [space, path, token])
  return online
}
