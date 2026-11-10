import type { AlertStatus, Role } from './types'

type T = (vi: string, vars?: Record<string, string | number>) => string
const pad = (n: number) => String(n).padStart(2, '0')

export function fmtTime(s?: string | null): string {
  if (!s) return '-'
  const d = new Date(s)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())} ${pad(d.getDate())}/${pad(d.getMonth() + 1)}`
}

export function hhmm(s?: string | null): string {
  if (!s) return ''
  const d = new Date(s)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

export function fromNow(t: T, s?: string | null, now = Date.now()): string {
  if (!s) return '-'
  const sec = Math.max(0, Math.round((now - new Date(s).getTime()) / 1000))
  if (sec < 10) return t('vừa xong')
  if (sec < 60) return t('{n} giây trước', { n: sec })
  if (sec < 3600) return t('{n} phút trước', { n: Math.floor(sec / 60) })
  if (sec < 86400) return t('{n} giờ trước', { n: Math.floor(sec / 3600) })
  return t('{n} ngày trước', { n: Math.floor(sec / 86400) })
}

export function duration(t: T, sec?: number | null): string {
  if (sec == null) return '-'
  if (sec < 60) return t('{n} giây', { n: Math.round(sec) })
  if (sec < 3600) return t('{n} phút', { n: Math.round(sec / 60) })
  return t('{n} giờ', { n: (sec / 3600).toFixed(1) })
}

export const STATUS: Record<AlertStatus, { label: string; tone: 'danger' | 'warning' | 'primary' | 'success' | 'muted' }> = {
  suspected: { label: 'Nghi ngã', tone: 'warning' },
  cancelled: { label: 'Đã tự hủy', tone: 'muted' },
  confirmed: { label: 'Chưa xử lý', tone: 'danger' },
  acknowledged: { label: 'Đang xử lý', tone: 'primary' },
  resolved: { label: 'Đã xử lý', tone: 'success' },
}

export const ROLE: Record<Role, string> = { admin: 'Quản trị viên', operator: 'Nhân viên giám sát', viewer: 'Người nhà / chăm sóc' }

export const EVENT_KIND: Record<string, string> = {
  suspected: 'Nghi ngã', confirmed: 'Xác nhận té ngã', cancelled: 'Hủy cảnh báo', notified: 'Đã gửi thông báo', notify_failed: 'Gửi thông báo lỗi',
  acknowledged: 'Nhận xử lý', resolved: 'Hoàn tất', verdict: 'Đánh giá', note: 'Ghi chú', missed: 'Báo bỏ sót',
}

export const where = (a: { camera: { name: string; location: string | null } }) => `${a.camera.name}${a.camera.location ? ' - ' + a.camera.location : ''}`
