import { ArrowDownOutlined, ArrowUpOutlined } from '@ant-design/icons'
import { Tag, Typography } from 'antd'
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { Area, AreaChart, ResponsiveContainer } from 'recharts'
import type { AlertStatus, Camera, Verdict } from '../api/types'
import { BRAND } from '../theme'
import { STATUS, VERDICT } from '../utils/format'
import { AnimatedNumber } from './motion'
import { getLang, t } from '../i18n'

export function StatusTag({ status }: { status: AlertStatus }) {
  const s = STATUS[status]
  return <Tag color={s.color} bordered={false} style={{ marginInlineEnd: 0 }}>{s.label}</Tag>
}

export function VerdictTag({ verdict }: { verdict: Verdict | null }) {
  if (!verdict) return <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>{t('Chưa đánh giá')}</Typography.Text>
  const v = VERDICT[verdict]
  return <Tag color={v.color} bordered={false} style={{ marginInlineEnd: 0 }}>{v.label}</Tag>
}

export function Dot({ kind, live }: { kind: 'ok' | 'err' | 'warn' | 'off'; live?: boolean }) {
  return <span className={`dot ${kind} ${live ? 'live' : ''}`} />
}

export function cameraState(cam: Pick<Camera, 'status' | 'enabled' | 'fps'>): ['ok' | 'err' | 'warn' | 'off', string] {
  if (!cam.enabled) return ['off', t('Đã tắt')]
  if (cam.status === 'online') return ['ok', `${t('Trực tuyến')}${cam.fps ? ` - ${cam.fps.toFixed(1)} FPS` : ''}`]
  if (cam.status === 'error') return ['err', t('Lỗi')]
  return ['off', t('Mất kết nối')]
}

export function CameraStatus({ cam }: { cam: Pick<Camera, 'status' | 'enabled' | 'fps'> }) {
  const [kind, text] = cameraState(cam)
  return <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, fontSize: 12.5, fontWeight: 550 }}><Dot kind={kind} live />{text}</span>
}

export function PageHeader({ title, subtitle, extra, eyebrow }: { title: ReactNode; subtitle?: ReactNode; extra?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="page-header">
      <div style={{ minWidth: 0 }}>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1 className="page-title">{title}</h1>
        {subtitle && <div className="page-sub">{subtitle}</div>}
      </div>
      {extra && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>{extra}</div>}
    </div>
  )
}

/** Số chạy từ giá trị cũ tới giá trị mới. */
export function CountUp({ value, decimals = 0, duration = 600 }: { value: number; decimals?: number; duration?: number }) {
  const [v, setV] = useState(value)
  const from = useRef(value)
  useEffect(() => {
    const start = performance.now()
    const a = from.current
    let raf = 0
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / duration)
      setV(a + (value - a) * (1 - Math.pow(1 - p, 3)))
      if (p < 1) raf = requestAnimationFrame(step)
      else from.current = value
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [value, duration])
  return <>{v.toLocaleString(getLang() === 'en' ? 'en-US' : 'vi-VN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}</>
}

export const TONE = {
  brand: BRAND.primary, danger: BRAND.danger, warn: BRAND.warning, ok: BRAND.success, cyan: BRAND.cyan, violet: BRAND.violet,
} as const

/** Mức thay đổi so với kỳ trước. goodWhenDown: giảm là tốt (vd số cú ngã, báo nhầm). */
export function Delta({ now, prev, goodWhenDown = true, suffix = t('so với kỳ trước') }: { now: number; prev: number; goodWhenDown?: boolean; suffix?: string }) {
  if (prev === 0 && now === 0) return <span><span className="delta flat">0</span> {suffix}</span>
  const diff = now - prev
  const pctv = prev ? Math.round((diff / prev) * 100) : null
  const up = diff > 0
  const cls = diff === 0 ? 'flat' : (up === goodWhenDown ? 'up' : 'down')
  return (
    <span>
      <span className={`delta ${cls}`}>
        {diff !== 0 && (up ? <ArrowUpOutlined /> : <ArrowDownOutlined />)}
        {pctv == null ? `${up ? '+' : ''}${diff}` : `${Math.abs(pctv)}%`}
      </span>{' '}{suffix}
    </span>
  )
}

export function Spark({ data, color }: { data: number[]; color: string }) {
  const id = `sp${color.replace('#', '')}`
  return (
    <div className="kpi-spark">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data.map((v, i) => ({ i, v }))} margin={{ top: 2, bottom: 2, left: 0, right: 0 }}>
          <defs><AreaGrad id={id} color={color} /></defs>
          <Area type="monotone" dataKey="v" stroke={color} strokeWidth={1.6} fill={`url(#${id})`} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

export function StatCard({ icon, label, value, suffix, decimals = 0, foot, tone = 'brand', danger, onClick, spark }: {
  icon: ReactNode; label: ReactNode; value: number | string | null | undefined; suffix?: ReactNode; decimals?: number
  foot?: ReactNode; tone?: keyof typeof TONE; danger?: boolean; onClick?: () => void; spark?: number[]
}) {
  const color = TONE[tone]
  return (
    <div className={`kpi ${danger ? 'alert' : ''} ${onClick ? 'clickable' : ''}`} onClick={onClick} style={{ '--tone': color } as CSSProperties}>
      <div className="kpi-head">
        <div className="kpi-label">{label}</div>
        <span className="kpi-icon">{icon}</span>
      </div>
      <div className="kpi-head" style={{ alignItems: 'flex-end' }}>
        <div className={`kpi-value ${typeof value === 'string' ? 'text' : ''}`}>
          {typeof value === 'number' ? <AnimatedNumber value={value} decimals={decimals} /> : (value ?? '-')}
          {suffix && <small>{suffix}</small>}
        </div>
        {spark && spark.length > 1 && <Spark data={spark} color={danger ? BRAND.danger : color} />}
      </div>
      <div className="kpi-foot">{foot}</div>
    </div>
  )
}

/** Tooltip biểu đồ dùng chung (Recharts). */
export function ChartTip({ active, payload, label, labelFormat, valueFormat }: {
  active?: boolean; payload?: { name?: string; value?: number | string; color?: string }[]; label?: string | number
  labelFormat?: (l: string | number) => ReactNode; valueFormat?: (v: number) => ReactNode
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tip">
      <div className="t">{labelFormat && label != null ? labelFormat(label) : label}</div>
      {payload.map((p) => (
        <div className="r" key={p.name}>
          <span><i style={{ background: p.color }} />{p.name}</span>
          <b>{typeof p.value === 'number' && valueFormat ? valueFormat(p.value) : p.value}</b>
        </div>
      ))}
    </div>
  )
}

export function AreaGrad({ id, color }: { id: string; color: string }) {
  return (
    <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor={color} stopOpacity={0.22} />
      <stop offset="100%" stopColor={color} stopOpacity={0} />
    </linearGradient>
  )
}

export const AXIS = { fontSize: 11.5, stroke: 'var(--faint)', tickLine: false, axisLine: false } as const
export const GRID = { strokeDasharray: '3 4', vertical: false, stroke: 'var(--border)' } as const

const PILL: Record<AlertStatus, string> = { suspected: 'orange', cancelled: 'gray', confirmed: 'red', acknowledged: 'blue', resolved: 'green' }

/** Nhãn trạng thái dạng viên có chấm màu (chấm nhấp nháy khi cần xử lý). */
export function StatusPill({ status }: { status: AlertStatus }) {
  const live = status === 'confirmed' || status === 'suspected'
  return (
    <span className={`pill ${PILL[status]}`}>
      <span className={`dot ${status === 'confirmed' ? 'err' : status === 'suspected' ? 'warn' : status === 'resolved' ? 'ok' : status === 'acknowledged' ? 'ok' : 'off'} ${live ? 'live' : ''}`}
        style={status === 'acknowledged' ? { background: 'var(--primary)' } : undefined} />
      {STATUS[status].label}
    </span>
  )
}

/** Thanh độ tin cậy của mô hình. */
export function ProbBar({ p }: { p: number | null }) {
  if (p == null) return <span style={{ color: 'var(--faint)' }}>-</span>
  const color = p >= 0.85 ? BRAND.danger : p >= 0.65 ? BRAND.warning : BRAND.slate
  return (
    <span className="prob">
      <span className="prob-bar"><i style={{ width: `${Math.round(p * 100)}%`, background: color }} /></span>
      <b>{Math.round(p * 100)}%</b>
    </span>
  )
}
