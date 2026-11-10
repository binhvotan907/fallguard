import {
  AlertFilled, CheckCircleFilled, CloseCircleFilled, DisconnectOutlined, LikeFilled, StopFilled, UserOutlined, VideoCameraFilled, WarningFilled,
} from '@ant-design/icons'
import dayjs from 'dayjs'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAlerts } from '../api/hooks'
import type { Alert } from '../api/types'
import { useRealtime, type ActivityEvent } from '../realtime/RealtimeProvider'
import { t } from '../i18n'

/** Dựng lại các sự kiện gần đây từ lịch sử cảnh báo (để luồng không trống khi vừa mở trang). */
function historyEvents(alerts: Alert[]): ActivityEvent[] {
  const out: ActivityEvent[] = []
  const where = (a: Alert) => `${a.camera.name}${a.camera.location ? ' - ' + a.camera.location : ''}`
  for (const a of alerts) {
    const ms = (s: string | null) => (s ? new Date(s).getTime() : 0)
    out.push({ id: `${a.id}-suspected-`, at: ms(a.onset_at), kind: 'suspected', title: t('Nghi té ngã'), sub: where(a), alertId: a.id })
    if (a.cancelled_at) out.push({ id: `${a.id}-cancelled-`, at: ms(a.cancelled_at), kind: 'cancelled', title: t('Tự hủy cảnh báo'), sub: where(a), alertId: a.id })
    if (a.confirmed_at) out.push({ id: `${a.id}-confirmed-`, at: ms(a.confirmed_at), kind: 'confirmed', title: t('Phát hiện té ngã'), sub: where(a), alertId: a.id })
    if (a.acknowledged_at) out.push({ id: `${a.id}-acknowledged-`, at: ms(a.acknowledged_at), kind: 'acknowledged', title: t('Đã nhận xử lý'), sub: `${where(a)} - ${a.acknowledged_by?.full_name ?? ''}`, alertId: a.id })
    if (a.resolved_at) out.push({ id: `${a.id}-resolved-`, at: ms(a.resolved_at), kind: 'resolved', title: a.resolution === 'stood_up' ? t('Người ngã đã tự đứng dậy') : t('Đã xử lý xong'), sub: where(a), alertId: a.id })
  }
  return out
}

const STYLE: Record<ActivityEvent['kind'], [ReactNode, string, string]> = {
  suspected: [<WarningFilled />, 'var(--warning-soft)', 'var(--warning)'],
  confirmed: [<AlertFilled />, 'var(--danger)', '#fff'],
  cancelled: [<StopFilled />, 'var(--surface-3)', 'var(--muted)'],
  acknowledged: [<UserOutlined />, 'var(--primary-soft)', 'var(--primary)'],
  resolved: [<CheckCircleFilled />, 'var(--success-soft)', 'var(--success)'],
  verdict: [<LikeFilled />, 'var(--primary-soft)', 'var(--primary)'],
  camera_online: [<VideoCameraFilled />, 'var(--success-soft)', 'var(--success)'],
  camera_offline: [<DisconnectOutlined />, 'var(--surface-3)', 'var(--muted)'],
  camera_error: [<CloseCircleFilled />, 'var(--danger-soft)', 'var(--danger)'],
}

function ago(at: number, now: number) {
  const s = Math.max(0, Math.round((now - at) / 1000))
  if (s < 5) return t('vừa xong')
  if (s < 60) return t('{n} giây trước', { n: s })
  if (s < 3600) return t('{n} phút trước', { n: Math.floor(s / 60) })
  return dayjs(at).isSame(dayjs(), 'day') ? dayjs(at).format('HH:mm') : dayjs(at).format('HH:mm DD/MM')
}

/** Luồng sự kiện realtime (WebSocket): mỗi sự kiện mới trượt vào đầu danh sách. */
export function ActivityFeed({ limit = 8 }: { limit?: number }) {
  const { activity: live, state } = useRealtime()
  const { data: recent } = useAlerts({ size: 10, include_cancelled: true })
  const seen = new Set(live.map((e) => e.id.replace(/-[^-]*$/, '-')))
  const activity = [...live, ...historyEvents(recent?.items ?? []).filter((e) => !seen.has(e.id))]
    .filter((e, i, arr) => arr.findIndex((x) => x.id === e.id) === i)
    .sort((a, b) => b.at - a.at)
  const nav = useNavigate()
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const h = window.setInterval(() => setNow(Date.now()), 5000)
    return () => window.clearInterval(h)
  }, [])

  if (!activity.length) {
    return (
      <div className="feed-empty">
        <div className="radar"><i /></div>
        {state === 'open' ? t('Đang lắng nghe sự kiện từ các camera...') : t('Đang kết nối kênh realtime...')}
        <div style={{ fontSize: 11.5, marginTop: 4 }}>{t('Sự kiện mới sẽ hiện ở đây ngay khi xảy ra')}</div>
      </div>
    )
  }
  return (
    <div className="feed">
      <AnimatePresence initial={false}>
        {activity.slice(0, limit).map((e) => {
          const [icon, bg, fg] = STYLE[e.kind]
          return (
            <motion.div key={e.id} layout className={`feed-item ${e.alertId ? 'link' : ''}`} onClick={() => e.alertId && nav(`/alerts/${e.alertId}`)}
              initial={{ opacity: 0, x: -16, height: 0 }} animate={{ opacity: 1, x: 0, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
              transition={{ type: 'spring', stiffness: 380, damping: 32 }}>
              <span className="feed-ico" style={{ background: bg, color: fg }}>{icon}</span>
              <div style={{ minWidth: 0 }}>
                <div className="feed-title">{e.title}</div>
                <div className="feed-sub">{e.sub}</div>
              </div>
              <span className="feed-time">{ago(e.at, now)}</span>
            </motion.div>
          )
        })}
      </AnimatePresence>
    </div>
  )
}
