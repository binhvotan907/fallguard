import { CaretRightOutlined, PauseOutlined, ReloadOutlined } from '@ant-design/icons'
import { Button, Empty, Slider, Spin, Typography } from 'antd'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import type { SkeletonClip } from '../api/types'
import { t } from '../i18n'

// COCO-17: cặp khớp vẽ xương
const BONES: [number, number][] = [
  [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [0, 1], [0, 2], [1, 3], [2, 4],
]
const KP_CONF = 0.15
const ok = (p: { x: number; y: number; c: number }) => p.c >= KP_CONF && !(p.x < 1 && p.y < 1)

/** Phát lại khung xương quanh thời điểm ngã (dữ liệu keypoint, không có ảnh - bảo vệ riêng tư). */
export function SkeletonPlayer({ alertId, height = 360, caption = true }: { alertId: number; height?: number; caption?: boolean }) {
  const { data: clip, isLoading, isError } = useQuery({
    queryKey: ['clip', alertId],
    queryFn: async () => (await api.get<SkeletonClip>(`/api/alerts/${alertId}/clip`)).data,
    staleTime: Infinity,
  })
  const canvas = useRef<HTMLCanvasElement>(null)
  const [i, setI] = useState(0)
  const [playing, setPlaying] = useState(true)
  const frames = useMemo(() => clip?.frames ?? [], [clip])

  useEffect(() => {
    if (!playing || frames.length < 2) return
    const dt = Math.max(30, ((frames[Math.min(i + 1, frames.length - 1)].t - frames[i].t) * 1000) || 100)
    const h = window.setTimeout(() => setI((x) => (x + 1 < frames.length ? x + 1 : x)), dt)
    if (i >= frames.length - 1) setPlaying(false)
    return () => window.clearTimeout(h)
  }, [playing, i, frames])

  useEffect(() => {
    const c = canvas.current
    if (!c || !clip || !frames.length) return
    const ctx = c.getContext('2d')!
    const [W, H] = clip.frame_size
    const dpr = window.devicePixelRatio || 1
    const cw = c.clientWidth
    const ch = (cw * H) / W
    c.width = cw * dpr
    c.height = ch * dpr
    ctx.setTransform((cw * dpr) / W, 0, 0, (ch * dpr) / H, 0, 0)
    ctx.fillStyle = '#16181d'
    ctx.fillRect(0, 0, W, H)
    ctx.strokeStyle = '#23262d'
    ctx.lineWidth = 1
    for (let x = 0; x < W; x += 60) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke() }
    for (let y = 0; y < H; y += 60) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke() }
    const f = frames[i]
    const phase = f.t >= clip.confirm_t ? 'confirmed' : f.t >= clip.onset_t ? 'suspected' : 'before'
    const color = phase === 'confirmed' ? '#ff4d4f' : phase === 'suspected' ? '#fa8c16' : '#36cfc9'
    for (const d of f.dets) {
      const kp = (k: number) => ({ x: d[5 + k * 3], y: d[6 + k * 3], c: d[7 + k * 3] })
      ctx.strokeStyle = color
      ctx.globalAlpha = 0.5
      ctx.lineWidth = 1.5
      ctx.strokeRect(d[0], d[1], d[2] - d[0], d[3] - d[1])
      ctx.globalAlpha = 1
      ctx.lineWidth = 4
      ctx.lineCap = 'round'
      for (const [a, b] of BONES) {
        const p = kp(a), q = kp(b)
        if (!ok(p) || !ok(q)) continue
        ctx.globalAlpha = Math.min(1, 0.35 + Math.min(p.c, q.c))
        ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke()
      }
      ctx.fillStyle = '#ffffff'
      for (let k = 0; k < 17; k++) {
        const p = kp(k)
        if (!ok(p)) continue
        ctx.globalAlpha = Math.min(1, 0.35 + p.c)
        ctx.beginPath(); ctx.arc(p.x, p.y, 3.5, 0, Math.PI * 2); ctx.fill()
      }
      ctx.globalAlpha = 1
    }
    ctx.font = '600 18px system-ui, sans-serif'
    ctx.fillStyle = color
    const label = phase === 'confirmed' ? t('ĐÃ XÁC NHẬN TÉ NGÃ') : phase === 'suspected' ? t('NGHI NGÃ - ĐANG XÁC NHẬN') : t('TRƯỚC KHI NGÃ')
    ctx.fillText(`${label}   ${(f.t - clip.onset_t >= 0 ? '+' : '') + (f.t - clip.onset_t).toFixed(1)} s`, 16, 30)
  }, [i, clip, frames])

  if (isLoading) return <div style={{ height, display: 'grid', placeItems: 'center' }}><Spin /></div>
  if (isError || !clip || !frames.length) return <Empty description={t('Không có dữ liệu khung xương')} />

  return (
    <div>
      <canvas ref={canvas} style={{ width: '100%', borderRadius: 8, display: 'block' }} />
      {/* hàng điều khiển xuống dòng được: màn hình hẹp thì chú thích nằm dưới thanh trượt thay vì bị ép thành chữ dọc */}
      <div className="player-bar">
        <Button size="small" icon={playing ? <PauseOutlined /> : <CaretRightOutlined />}
          onClick={() => { if (i >= frames.length - 1) setI(0); setPlaying(!playing) }} />
        <Button size="small" icon={<ReloadOutlined />} onClick={() => { setI(0); setPlaying(true) }} />
        <Slider className="player-slider" min={0} max={frames.length - 1} value={i} tooltip={{ formatter: (v) => `${(frames[v ?? 0].t - clip.onset_t).toFixed(1)} s` }}
          onChange={(v) => { setPlaying(false); setI(v) }} />
        {caption && (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {t('Mốc 0 = lúc nghi ngã - xác nhận sau {s} s', { s: (clip.confirm_t - clip.onset_t).toFixed(1) })}
          </Typography.Text>)}
      </div>
    </div>
  )
}
