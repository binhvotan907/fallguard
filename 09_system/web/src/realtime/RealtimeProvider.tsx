import { useQueryClient } from '@tanstack/react-query'
import { App } from 'antd'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { wsUrl } from '../api/client'
import type { Alert } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { t, tMsg } from '../i18n'

type WsState = 'connecting' | 'open' | 'closed'

/** Một dòng trong luồng "Hoạt động realtime". */
export interface ActivityEvent {
  id: string
  at: number
  kind: 'suspected' | 'confirmed' | 'cancelled' | 'acknowledged' | 'resolved' | 'verdict' | 'camera_online' | 'camera_offline' | 'camera_error'
  title: string
  sub: string
  alertId?: number
}

interface RealtimeState {
  state: WsState
  alarms: Alert[]               // cảnh báo té ngã đã xác nhận, chưa ai nhận xử lý (hiện popup + chuông)
  dismiss: (id: number) => void
  muted: boolean
  setMuted: (m: boolean) => void
  activity: ActivityEvent[]
}

const Ctx = createContext<RealtimeState | null>(null)

/** Chuông báo động tạo bằng WebAudio (không cần file âm thanh). */
class Siren {
  private ctx: AudioContext | null = null
  private timer: number | null = null

  start() {
    if (this.timer != null) return
    try {
      this.ctx ??= new AudioContext()
    } catch {
      return
    }
    const beep = () => {
      const ctx = this.ctx!
      void ctx.resume()
      for (let i = 0; i < 3; i++) {
        const o = ctx.createOscillator()
        const g = ctx.createGain()
        o.type = 'square'
        o.frequency.value = i % 2 ? 880 : 1320
        g.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.22)
        g.gain.exponentialRampToValueAtTime(0.16, ctx.currentTime + i * 0.22 + 0.02)
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.22 + 0.18)
        o.connect(g).connect(ctx.destination)
        o.start(ctx.currentTime + i * 0.22)
        o.stop(ctx.currentTime + i * 0.22 + 0.2)
      }
    }
    beep()
    this.timer = window.setInterval(beep, 1500)
  }

  stop() {
    if (this.timer != null) window.clearInterval(this.timer)
    this.timer = null
  }
}

const where = (a: Alert) => `${a.camera.name}${a.camera.location ? ' - ' + a.camera.location : ''}`

function alertActivity(a: Alert, prev: string | undefined): ActivityEvent | null {
  if (prev === a.status && a.status !== 'resolved') return null
  const base = { id: `${a.id}-${a.status}-${a.verdict ?? ''}`, at: Date.now(), alertId: a.id }
  switch (a.status) {
    case 'suspected': return { ...base, kind: 'suspected', title: t('Nghi té ngã'), sub: `${where(a)} - ${t('đang xác nhận tư thế')}` }
    case 'confirmed': return { ...base, kind: 'confirmed', title: t('Phát hiện té ngã'), sub: where(a) }
    case 'cancelled': return { ...base, kind: 'cancelled', title: t('Tự hủy cảnh báo'), sub: `${where(a)} - ${t('người đó đã đứng / ngồi dậy')}` }
    case 'acknowledged': return { ...base, kind: 'acknowledged', title: t('Đã nhận xử lý'), sub: `${where(a)} - ${a.acknowledged_by?.full_name ?? ''}` }
    case 'resolved':
      if (a.verdict && prev === 'resolved') return { ...base, kind: 'verdict', title: a.verdict === 'true_fall' ? t('Đánh giá: té ngã thật') : t('Đánh giá: báo nhầm'), sub: where(a) }
      return prev === 'resolved' ? null : { ...base, kind: 'resolved', title: a.resolution === 'stood_up' ? t('Người ngã đã tự đứng dậy') : t('Đã xử lý xong'), sub: where(a) }
  }
  return null
}

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const qc = useQueryClient()
  const { notification } = App.useApp()
  const [state, setState] = useState<WsState>('closed')
  const [alarms, setAlarms] = useState<Alert[]>([])
  const [activity, setActivity] = useState<ActivityEvent[]>([])
  const [muted, setMutedState] = useState(() => {
    try {
      return localStorage.getItem('fallguard.muted') === '1'
    } catch {
      return false
    }
  })
  const siren = useRef(new Siren())
  const lastStatus = useRef(new Map<number, string>())
  const camStatus = useRef(new Map<number, string>())

  const setMuted = useCallback((m: boolean) => {
    setMutedState(m)
    try {
      localStorage.setItem('fallguard.muted', m ? '1' : '0')
    } catch {
      /* bỏ qua */
    }
  }, [])

  const dismiss = useCallback((id: number) => setAlarms((a) => a.filter((x) => x.id !== id)), [])
  const push = useCallback((e: ActivityEvent) => setActivity((cur) => (cur.some((x) => x.id === e.id) ? cur : [e, ...cur].slice(0, 40))), [])

  useEffect(() => {
    if (alarms.length && !muted) siren.current.start()
    else siren.current.stop()
  }, [alarms.length, muted])

  useEffect(() => () => siren.current.stop(), [])

  useEffect(() => {
    if (!user) return
    let ws: WebSocket | null = null
    let retry = 0
    let closed = false
    let ping: number | undefined
    let reconnect: number | undefined

    const onAlert = (a: Alert) => {
      void qc.invalidateQueries({ queryKey: ['alerts'] })
      void qc.invalidateQueries({ queryKey: ['overview'] })
      void qc.invalidateQueries({ queryKey: ['daily'] })
      void qc.invalidateQueries({ queryKey: ['alert', a.id] })
      void qc.invalidateQueries({ queryKey: ['family'] })
      const prev = lastStatus.current.get(a.id)
      lastStatus.current.set(a.id, a.status)
      const ev = alertActivity(a, prev)
      if (ev) push(ev)
      if (a.status === 'suspected' && prev !== 'suspected') {
        notification.warning({ key: `a${a.id}`, message: t('Nghi té ngã'), description: `${where(a)} - ${t('đang chờ xác nhận tư thế 1,5 giây')}`, placement: 'bottomRight', duration: 4 })
      } else if (a.status === 'cancelled' && prev === 'suspected') {
        notification.info({ key: `a${a.id}`, message: t('Đã tự hủy cảnh báo'), description: `${where(a)} - ${t('người đó đã đứng / ngồi dậy')}`, placement: 'bottomRight', duration: 3 })
      }
      if (a.status === 'confirmed') {
        notification.destroy(`a${a.id}`)
        setAlarms((cur) => (cur.some((x) => x.id === a.id) ? cur.map((x) => (x.id === a.id ? a : x)) : [a, ...cur]))
        if ('Notification' in window && Notification.permission === 'granted' && document.hidden) {
          const n = new Notification(t('PHÁT HIỆN TÉ NGÃ'), { body: where(a), tag: `alert-${a.id}`, requireInteraction: true })
          n.onclick = () => {
            window.focus()
            window.location.assign(`/alerts/${a.id}`)
          }
        }
      } else {
        setAlarms((cur) => cur.filter((x) => x.id !== a.id))
      }
    }

    const onCamera = (d: { id: number; status: string; message?: string | null }) => {
      void qc.invalidateQueries({ queryKey: ['cameras'] })
      void qc.invalidateQueries({ queryKey: ['family'] })
      void qc.invalidateQueries({ queryKey: ['overview'] })
      const prev = camStatus.current.get(d.id)
      camStatus.current.set(d.id, d.status)
      if (prev === d.status || !d.status) return
      const cams = qc.getQueryData<{ id: number; name: string }[]>(['cameras'])
      const name = cams?.find((c) => c.id === d.id)?.name ?? `Camera #${d.id}`
      const kind = d.status === 'online' ? 'camera_online' : d.status === 'error' ? 'camera_error' : 'camera_offline'
      push({ id: `c${d.id}-${d.status}-${Date.now()}`, at: Date.now(), kind, title: d.status === 'online' ? t('Camera trực tuyến') : d.status === 'error' ? t('Camera gặp lỗi') : t('Camera mất kết nối'), sub: d.message ? `${name} - ${tMsg(d.message)}` : name })
      if (d.status !== 'online' && prev === 'online') {
        notification.error({ message: `${name}: ${d.status === 'error' ? t('gặp lỗi') : t('mất kết nối')}`, description: d.message ? tMsg(d.message) : t('Kiểm tra camera, mạng hoặc worker xử lý.'), placement: 'bottomRight', duration: 6 })
      }
    }

    const connect = () => {
      setState('connecting')
      ws = new WebSocket(wsUrl('/api/ws'))
      ws.onopen = () => {
        retry = 0
        setState('open')
        ping = window.setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send('ping'), 25000)
        void qc.invalidateQueries()   // bắt kịp những gì đã xảy ra khi mất kết nối
      }
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data as string) as { event: string; data: unknown }
        if (msg.event === 'alert.created' || msg.event === 'alert.updated') onAlert(msg.data as Alert)
        else if (msg.event === 'camera.status') onCamera(msg.data as { id: number; status: string; message?: string })
        else if (msg.event.startsWith('camera.')) void qc.invalidateQueries({ queryKey: ['cameras'] })
        else if (msg.event.startsWith('video_test.')) void qc.invalidateQueries({ queryKey: ['video-tests'] })
        else if (msg.event.startsWith('retrain.')) void qc.invalidateQueries({ queryKey: ['retrain'] })
        else if (msg.event === 'ops.event' || msg.event === 'ops.resolved') {
          void qc.invalidateQueries({ queryKey: ['ops'] })
          const e = msg.data as { title: string; message?: string | null; severity: string; kind: string }
          // camera mất kết nối đã có thông báo riêng (camera.status); ở đây báo drift, MLflow, tái huấn luyện
          if (msg.event === 'ops.event' && !e.kind.startsWith('camera_')) {
            const fn = e.severity === 'critical' ? notification.error : e.severity === 'warning' ? notification.warning : notification.info
            fn({ message: t(e.title), description: e.message ? t(e.message) : undefined, placement: 'bottomRight', duration: 8 })
          }
        }
      }
      ws.onclose = (ev) => {
        window.clearInterval(ping)
        setState('closed')
        if (closed || ev.code === 4401) return
        retry = Math.min(retry + 1, 6)
        reconnect = window.setTimeout(connect, 1000 * 2 ** (retry - 1))
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(reconnect)
      window.clearInterval(ping)
      ws?.close()
    }
  }, [user, qc, notification, push])

  return <Ctx.Provider value={{ state, alarms, dismiss, muted, setMuted, activity }}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useRealtime(): RealtimeState {
  const v = useContext(Ctx)
  if (!v) throw new Error(t('useRealtime ngoài RealtimeProvider'))
  return v
}
