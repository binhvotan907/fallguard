import { useQueryClient } from '@tanstack/react-query'
import Constants from 'expo-constants'
import * as Device from 'expo-device'
import * as Haptics from 'expo-haptics'
import * as Notifications from 'expo-notifications'
import { router } from 'expo-router'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { AppState, Platform, Vibration } from 'react-native'
import { post, wsUrl } from './api'
import { useAuth } from './auth'
import { where } from './format'
import { useT } from './prefs'
import type { Alert } from './types'

type WsState = 'connecting' | 'open' | 'closed'

interface RealtimeState {
  state: WsState
  alarms: Alert[]           // té ngã đã xác nhận, chưa ai nhận xử lý → màn hình báo động
  dismiss: (id: number) => void
  pushStatus: { key: string; vars?: Record<string, string> }   // trạng thái đăng ký thông báo đẩy (trang Cài đặt)
  lastEvent: number
}

const Ctx = createContext<RealtimeState | null>(null)

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: true }),
})

async function localNotify(title: string, body: string, data: Record<string, unknown>) {
  try {
    await Notifications.scheduleNotificationAsync({ content: { title, body, data, sound: 'default' }, trigger: null })
  } catch {
    /* chưa cấp quyền thông báo */
  }
}

/** Đăng ký Expo push token với máy chủ (cần projectId của Expo; thiếu thì vẫn dùng WebSocket + thông báo cục bộ). */
async function registerPush(): Promise<{ key: string; vars?: Record<string, string> }> {
  const perm = await Notifications.getPermissionsAsync()
  let granted = perm.granted || perm.ios?.status === Notifications.IosAuthorizationStatus.PROVISIONAL
  if (!granted) {
    const r = await Notifications.requestPermissionsAsync({ ios: { allowAlert: true, allowBadge: true, allowSound: true } })
    granted = r.granted
  }
  if (!granted) return { key: 'Chưa cho phép thông báo - bật trong Cài đặt iPhone' }
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('fall-alerts', { name: 'FallGuard', importance: Notifications.AndroidImportance.MAX, vibrationPattern: [0, 500, 250, 500] })
  }
  const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId
  if (!projectId || !Device.isDevice) return { key: 'Báo động khi app đang mở (realtime). Thông báo đẩy khi tắt app cần cấu hình Expo project' }
  try {
    const token = (await Notifications.getExpoPushTokenAsync({ projectId })).data
    await post('/api/auth/push-tokens', { token, platform: Platform.OS, device_name: Device.deviceName ?? Device.modelName ?? null })
    return { key: 'Đã bật thông báo đẩy' }
  } catch (e) {
    return { key: 'Không đăng ký được thông báo đẩy: {e}', vars: { e: (e as Error).message } }
  }
}

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const qc = useQueryClient()
  const [state, setState] = useState<WsState>('closed')
  const [alarms, setAlarms] = useState<Alert[]>([])
  const [pushStatus, setPushStatus] = useState<{ key: string; vars?: Record<string, string> }>({ key: 'Đang kiểm tra...' })
  const t = useT()
  const [lastEvent, setLastEvent] = useState(0)
  const lastStatus = useRef(new Map<number, string>())

  const dismiss = useCallback((id: number) => setAlarms((a) => a.filter((x) => x.id !== id)), [])

  // rung liên tục khi có báo động
  useEffect(() => {
    if (!alarms.length) { Vibration.cancel(); return }
    Vibration.vibrate([0, 700, 400, 700], true)
    void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error)
    return () => Vibration.cancel()
  }, [alarms.length])

  useEffect(() => {
    if (!user) return
    void registerPush().then(setPushStatus).catch(() => setPushStatus({ key: 'Báo động khi app đang mở (realtime). Thông báo đẩy khi tắt app cần cấu hình Expo project' }))
    const sub = Notifications.addNotificationResponseReceivedListener((r) => {
      const id = (r.notification.request.content.data as { alert_id?: number })?.alert_id
      if (id) router.push(`/alert/${id}`)
    })
    return () => sub.remove()
  }, [user])

  useEffect(() => {
    if (!user) return
    let ws: WebSocket | null = null
    let closed = false
    let retry = 0
    let ping: ReturnType<typeof setInterval> | undefined
    let reconnect: ReturnType<typeof setTimeout> | undefined

    const onAlert = (a: Alert) => {
      setLastEvent(Date.now())
      void qc.invalidateQueries({ queryKey: ['alerts'] })
      void qc.invalidateQueries({ queryKey: ['overview'] })
      void qc.invalidateQueries({ queryKey: ['alert', a.id] })
      const prev = lastStatus.current.get(a.id)
      lastStatus.current.set(a.id, a.status)
      const background = AppState.currentState !== 'active'
      if (a.status === 'confirmed') {   // cập nhật cả khi ảnh khung xương được gửi lên sau
        setAlarms((cur) => (cur.some((x) => x.id === a.id) ? cur.map((x) => (x.id === a.id ? a : x)) : prev === 'confirmed' ? cur : [a, ...cur]))
      }
      if (a.status === 'confirmed' && prev !== 'confirmed') {
        void localNotify(t('PHÁT HIỆN TÉ NGÃ'), `${where(a)} - ${t('mở để xem và xác nhận')}`, { alert_id: a.id })
      } else if (a.status === 'suspected' && !prev) {
        void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning)
        if (background && user.notify_suspected) void localNotify(t('Nghi té ngã'), `${where(a)} - ${t('đang xác nhận tư thế')}`, { alert_id: a.id })
      }
      if (a.status !== 'confirmed') setAlarms((cur) => cur.filter((x) => x.id !== a.id))
    }

    const connect = () => {
      setState('connecting')
      ws = new WebSocket(wsUrl('/api/ws'))
      ws.onopen = () => {
        retry = 0
        setState('open')
        ping = setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send('ping'), 25000)
        void qc.invalidateQueries()
      }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(String(ev.data)) as { event: string; data: unknown }
          if (msg.event === 'alert.created' || msg.event === 'alert.updated') onAlert(msg.data as Alert)
          else if (msg.event.startsWith('camera.')) {
            setLastEvent(Date.now())
            void qc.invalidateQueries({ queryKey: ['cameras'] })
            void qc.invalidateQueries({ queryKey: ['overview'] })
          }
        } catch {
          /* bỏ qua tin nhắn lỗi */
        }
      }
      ws.onclose = () => {
        if (ping) clearInterval(ping)
        setState('closed')
        if (closed) return
        retry = Math.min(retry + 1, 5)
        reconnect = setTimeout(connect, 1000 * 2 ** (retry - 1))
      }
      ws.onerror = () => ws?.close()
    }
    connect()
    // quay lại app → kết nối lại ngay nếu iOS đã cắt WebSocket khi app ở nền
    const appSub = AppState.addEventListener('change', (s) => {
      if (s === 'active' && ws?.readyState !== WebSocket.OPEN) {
        if (reconnect) clearTimeout(reconnect)
        if (ws) { ws.onclose = null; ws.close() }
        connect()
      }
    })
    return () => {
      closed = true
      appSub.remove()
      if (reconnect) clearTimeout(reconnect)
      if (ping) clearInterval(ping)
      ws?.close()
    }
  }, [user, qc, t])

  return <Ctx.Provider value={{ state, alarms, dismiss, pushStatus, lastEvent }}>{children}</Ctx.Provider>
}

export function useRealtime() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useRealtime ngoài RealtimeProvider')
  return v
}
