import { ArrowLeftOutlined, CheckCircleFilled, CloseCircleFilled, EyeInvisibleOutlined, EyeOutlined, ReloadOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Col, Descriptions, Empty, Input, Result, Row, Segmented, Space, Spin, Switch, Tag, Timeline, Typography } from 'antd'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Area, AreaChart, CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from 'recharts'
import { useNavigate, useParams } from 'react-router-dom'
import { api, authUrl } from '../api/client'
import { useAction } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { AXIS, ChartTip, GRID, PageHeader } from '../components/common'
import { t } from '../i18n'
import { BRAND } from '../theme'
import { fmtTime } from '../utils/format'
import { fmtSec, LABEL, ResultTag, type VideoTest } from './VideoTests'

interface Ev { t: number; kind: 'suspected' | 'confirmed' | 'cancelled' | 'cleared'; track: number; onset_t?: number; prob?: number; lost?: boolean }
interface Res {
  src_fps: number; analysis_fps: number; frames_processed: number; frame_size: [number, number]; threshold: number; confirm_seconds: number
  confirm_rule: string; events: Ev[]; series: [number, number | null][]; elapsed_s: number; speed_x: number; pose_ms: number; model_ms: number
  max_people: number; pending_at_end: boolean
}
interface Dets { frame_size: [number, number]; crop: [number, number, number, number]; model_frame: [number, number]; frames: { t: number; dets: number[][]; ids: number[] }[] }

const BONES: [number, number][] = [[5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [0, 1], [0, 2], [1, 3], [2, 4]]
const EV: Record<string, { label: string; color: string }> = {
  suspected: { label: 'Nghi ngã', color: 'orange' }, confirmed: { label: 'Xác nhận té ngã', color: 'red' },
  cancelled: { label: 'Tự hủy', color: 'gray' }, cleared: { label: 'Đã đứng dậy', color: 'green' },
}

/** Tìm khung keypoint gần nhất trước thời điểm t (tìm nhị phân). */
function frameAt(frames: Dets['frames'], tt: number) {
  let lo = 0, hi = frames.length - 1
  if (hi < 0 || tt < frames[0].t - 0.2) return null
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (frames[mid].t <= tt) lo = mid
    else hi = mid - 1
  }
  return tt - frames[lo].t < 0.5 ? frames[lo] : null
}

function Player({ v, res, dets, seek, onTime }: { v: VideoTest; res: Res; dets: Dets | undefined; seek: number | null; onTime: (t: number) => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [overlay, setOverlay] = useState(true)
  const [showCrop, setShowCrop] = useState(true)
  const [err, setErr] = useState(false)
  const intervals = useMemo(() => {
    const out: { a: number; b: number; kind: 'suspected' | 'confirmed' }[] = []
    const open: Record<number, number> = {}
    for (const e of res.events) {
      if (e.kind === 'suspected') open[e.track] = e.t
      else if (e.kind === 'confirmed') { out.push({ a: e.t, b: e.t + 3, kind: 'confirmed' }); delete open[e.track] }
      else if (e.kind === 'cancelled' && open[e.track] != null) { out.push({ a: open[e.track], b: e.t, kind: 'suspected' }); delete open[e.track] }
    }
    return out
  }, [res])

  useEffect(() => { if (seek != null && video.current) { video.current.currentTime = Math.max(0, seek); void video.current.play().catch(() => {}) } }, [seek])

  useEffect(() => {
    let raf = 0
    const draw = () => {
      raf = requestAnimationFrame(draw)
      const vd = video.current, c = canvas.current
      if (!vd || !c) return
      const r = vd.getBoundingClientRect()
      const dpr = window.devicePixelRatio || 1
      if (c.width !== Math.round(r.width * dpr) || c.height !== Math.round(r.height * dpr)) { c.width = Math.round(r.width * dpr); c.height = Math.round(r.height * dpr) }
      const ctx = c.getContext('2d')!
      ctx.setTransform(1, 0, 0, 1, 0, 0)
      ctx.clearRect(0, 0, c.width, c.height)
      onTime(vd.currentTime)
      if (!dets || !vd.videoWidth) return
      // khung video thực trong thẻ <video> (object-fit: contain)
      const s = Math.min(r.width / vd.videoWidth, r.height / vd.videoHeight)
      const ox = (r.width - vd.videoWidth * s) / 2, oy = (r.height - vd.videoHeight * s) / 2
      const [fw, fh] = dets.frame_size
      const k = (vd.videoWidth / fw) * s
      const [cx, cy, cw, ch] = dets.crop
      const [mw, mh] = dets.model_frame
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      if (showCrop && (cw < fw || ch < fh)) {   // vùng mô hình nhìn thấy (cắt giữa 3:2)
        ctx.fillStyle = 'rgba(0,0,0,0.45)'
        const X = ox + cx * k, Y = oy + cy * k, W = cw * k, H = ch * k
        ctx.fillRect(ox, oy, vd.videoWidth * s, Y - oy)
        ctx.fillRect(ox, Y + H, vd.videoWidth * s, oy + vd.videoHeight * s - Y - H)
        ctx.fillRect(ox, Y, X - ox, H)
        ctx.fillRect(X + W, Y, ox + vd.videoWidth * s - X - W, H)
      }
      if (!overlay) return
      const f = frameAt(dets.frames, vd.currentTime)
      if (!f) return
      const tt = vd.currentTime
      const iv = intervals.find((x) => tt >= x.a && tt <= x.b)
      const color = iv?.kind === 'confirmed' ? '#ff4d4f' : iv ? '#fa8c16' : '#36cfc9'
      const px = (x: number) => ox + (cx + (x * cw) / mw) * k
      const py = (y: number) => oy + (cy + (y * ch) / mh) * k
      ctx.lineWidth = 2.5
      ctx.lineCap = 'round'
      for (const d of f.dets) {
        // keypoint ở (0,0) là lỗi của YOLO (vẫn có conf cao) → bỏ
        const kp = (j: number) => { const x = d[5 + j * 3], y = d[6 + j * 3]; return { x, y, c: x < 1 && y < 1 ? 0 : d[7 + j * 3] } }
        ctx.strokeStyle = color
        ctx.globalAlpha = 0.55
        ctx.strokeRect(px(d[0]), py(d[1]), px(d[2]) - px(d[0]), py(d[3]) - py(d[1]))
        ctx.globalAlpha = 1
        for (const [a, b] of BONES) {
          const p = kp(a), q = kp(b)
          if (p.c < 0.15 || q.c < 0.15) continue
          ctx.beginPath(); ctx.moveTo(px(p.x), py(p.y)); ctx.lineTo(px(q.x), py(q.y)); ctx.stroke()
        }
        ctx.fillStyle = '#fff'
        for (let j = 0; j < 17; j++) {
          const p = kp(j)
          if (p.c < 0.15) continue
          ctx.beginPath(); ctx.arc(px(p.x), py(p.y), 2.6, 0, Math.PI * 2); ctx.fill()
        }
      }
      if (iv) {
        ctx.font = '600 13px Mona Sans, system-ui'
        const txt = iv.kind === 'confirmed' ? t('XÁC NHẬN TÉ NGÃ') : t('NGHI NGÃ')
        const w = ctx.measureText(txt).width + 16
        ctx.fillStyle = color
        ctx.fillRect(ox + 10, oy + 10, w, 24)
        ctx.fillStyle = '#fff'
        ctx.fillText(txt, ox + 18, oy + 27)
      }
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [dets, overlay, showCrop, intervals, onTime])

  return (
    <div>
      <div className="vt-player">
        <video ref={video} src={authUrl(`/api/video-tests/${v.id}/video`)} controls playsInline preload="metadata" onError={() => setErr(true)} />
        <canvas ref={canvas} />
      </div>
      {err && <Alert type="warning" showIcon style={{ marginTop: 10 }} message={t('Trình duyệt không phát được định dạng video này. Bấm "Chạy lại" để worker tạo bản MP4 (H.264) phát được.')} />}
      <Space wrap style={{ marginTop: 10 }}>
        <Switch size="small" checked={overlay} onChange={setOverlay} disabled={!dets} /> <Typography.Text>{overlay ? <EyeOutlined /> : <EyeInvisibleOutlined />} {t('Khung xương')}</Typography.Text>
        <Switch size="small" checked={showCrop} onChange={setShowCrop} disabled={!dets} /> <Typography.Text>{t('Vùng mô hình nhìn thấy')}</Typography.Text>
        {!dets && v.has_dets && <Spin size="small" />}
      </Space>
    </div>
  )
}

export default function VideoTestDetailPage() {
  const id = Number(useParams().id)
  const nav = useNavigate()
  const { can } = useAuth()
  const [cur, setCur] = useState(0)
  const [seek, setSeek] = useState<number | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['video-tests', id], queryFn: async () => (await api.get<VideoTest>(`/api/video-tests/${id}`)).data,
    refetchInterval: (qq) => qq.state.data && (qq.state.data.status === 'queued' || qq.state.data.status === 'processing') ? 2500 : false })
  const v = q.data
  const dq = useQuery({ queryKey: ['video-tests', id, 'dets', v?.finished_at], enabled: !!v?.has_dets && v.status === 'done', staleTime: Infinity,
    queryFn: async () => (await api.get<Dets>(`/api/video-tests/${id}/dets`)).data })
  const patch = useAction((body: Record<string, unknown>) => api.patch(`/api/video-tests/${id}`, body), { success: t('Đã lưu'), invalidate: [['video-tests']] })
  const rerun = useAction(() => api.post(`/api/video-tests/${id}/rerun`), { success: t('Đã đưa vào hàng đợi'), invalidate: [['video-tests']] })
  const lastT = useRef(0)
  const onTime = useMemo(() => (tt: number) => { if (Math.abs(tt - lastT.current) > 0.1) { lastT.current = tt; setCur(tt) } }, [])

  if (q.isLoading) return <div style={{ padding: 80, textAlign: 'center' }}><Spin /></div>
  if (!v) return <Result status="404" title={t('Không tìm thấy video')} extra={<Button onClick={() => nav('/video-tests')}>{t('Quay lại')}</Button>} />
  const res = (v.result ?? {}) as unknown as Res
  const done = v.status === 'done' && !!res.series
  const data = done ? res.series.map(([tt, p]) => ({ t: tt, p })) : []

  return (
    <>
      <PageHeader eyebrow={<a onClick={() => nav('/video-tests')}><ArrowLeftOutlined /> {t('Kiểm thử video')}</a>} title={v.name}
        subtitle={<Space wrap><Tag color={LABEL[v.label].color}>{t(LABEL[v.label].label)}</Tag><ResultTag v={v} />
          {v.correct != null && (v.correct ? <Tag icon={<CheckCircleFilled />} color="success">{t('Đúng với nhãn')}</Tag> : <Tag icon={<CloseCircleFilled />} color="error">{t('Sai so với nhãn')}</Tag>)}</Space>}
        extra={can('admin') && <Button icon={<ReloadOutlined />} onClick={() => rerun.mutate(undefined)} disabled={v.status === 'queued' || v.status === 'processing'}>{t('Chạy lại')}</Button>} />

      {v.status === 'failed' && <Alert type="error" showIcon style={{ marginBottom: 16 }} message={t('Xử lý lỗi')} description={v.error} />}
      {(v.status === 'queued' || v.status === 'processing') && (
        <Alert type="info" showIcon style={{ marginBottom: 16 }} message={v.status === 'queued' ? t('Đang chờ worker nhận video') : t('Worker đang xử lý: {p}%', { p: Math.round(v.progress * 100) })}
          description={t('Cần worker đang chạy (python -m fallguard_worker). Trang tự cập nhật khi xong.')} />
      )}

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={15}>
          <Card styles={{ body: { padding: 14 } }}>
            {done ? <Player v={v} res={res} dets={dq.data} seek={seek} onTime={onTime} />
              : <div className="vt-player"><video src={authUrl(`/api/video-tests/${v.id}/video`)} controls playsInline preload="metadata" /></div>}
          </Card>
          {done && (
            <Card title={t('Xác suất ngã theo thời gian')} style={{ marginTop: 16 }} extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>{t('bấm vào biểu đồ để tua video')}</Typography.Text>}>
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 0 }} onClick={(e) => { const x = Number(e?.activeLabel); if (Number.isFinite(x)) setSeek(x) }}>
                  <defs><linearGradient id="vtp" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={BRAND.primary} stopOpacity={0.35} /><stop offset="100%" stopColor={BRAND.primary} stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="t" type="number" domain={[0, 'dataMax']} tickFormatter={(x) => fmtSec(Number(x))} {...AXIS} />
                  <YAxis domain={[0, 1]} {...AXIS} />
                  <RTooltip content={<ChartTip labelFormat={(l) => fmtSec(Number(l))} valueFormat={(x) => Number(x).toFixed(3)} />} />
                  {res.events.filter((e) => e.kind === 'confirmed').map((e, i) => <ReferenceArea key={i} x1={e.onset_t ?? e.t} x2={e.t} fill={BRAND.danger} fillOpacity={0.12} />)}
                  <ReferenceLine y={res.threshold} stroke={BRAND.danger} strokeDasharray="4 4" label={{ value: t('ngưỡng {v}', { v: res.threshold }), position: 'insideTopRight', fontSize: 11, fill: BRAND.danger }} />
                  {res.events.filter((e) => e.kind !== 'cleared').map((e, i) => <ReferenceLine key={`e${i}`} x={e.t} stroke={e.kind === 'confirmed' ? BRAND.danger : e.kind === 'suspected' ? BRAND.warning : '#9ca3af'} strokeDasharray="2 3" />)}
                  <ReferenceLine x={cur} stroke="var(--text)" strokeOpacity={0.5} />
                  <Area type="monotone" dataKey="p" name={t('Xác suất')} stroke={BRAND.primary} strokeWidth={2} fill="url(#vtp)" connectNulls={false} isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            </Card>
          )}
        </Col>
        <Col xs={24} xl={9}>
          <Card title={t('Sự kiện')} style={{ marginBottom: 16 }}>
            {done && res.events.length ? (
              <Timeline items={res.events.map((e) => ({
                color: EV[e.kind].color,
                children: (
                  <a onClick={() => setSeek(Math.max(0, (e.kind === 'confirmed' ? e.onset_t ?? e.t : e.t) - 2))} className="vt-ev">
                    <b>{t(EV[e.kind].label)}</b> <span className="mono">{fmtSec(e.t)}</span>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}> - {t('người #{n}', { n: e.track })}
                      {e.kind === 'confirmed' && e.onset_t != null ? ` - ${t('bắt đầu ngã {s}', { s: fmtSec(e.onset_t) })}` : ''}{e.lost ? ` - ${t('mất dấu')}` : ''}</Typography.Text>
                  </a>),
              }))} />
            ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={done ? t('Không có sự kiện nào - mô hình không nghi ngã') : t('Chưa có kết quả')} />}
            {done && res.pending_at_end && <Alert type="warning" showIcon message={t('Video kết thúc khi đang chờ xác nhận tư thế')} style={{ marginTop: 8 }} />}
          </Card>
          <Card title={t('Thông tin')}>
            <Descriptions size="small" column={1} items={[
              ...(can('admin') ? [{ key: 'lab', label: t('Nhãn'), children: (
                <Segmented size="small" value={v.label} onChange={(x) => patch.mutate({ label: x })} options={[
                  { value: 'fall', label: t('Té ngã') }, { value: 'adl', label: t('Sinh hoạt') }, { value: 'unknown', label: t('Chưa rõ') }]} />) }] : []),
              { key: 'dur', label: t('Thời lượng'), children: `${fmtSec(v.duration_s)}${done ? ` - ${res.frame_size[0]}×${res.frame_size[1]} - ${res.src_fps} fps` : ''}` },
              ...(done ? [
                { key: 'an', label: t('Phân tích'), children: t('{n} khung ({f} khung/giây)', { n: res.frames_processed, f: res.analysis_fps }) },
                { key: 'm', label: t('Mô hình'), children: <span className="mono" style={{ fontSize: 12 }}>{v.model_version}</span> },
                { key: 'c', label: t('Cấu hình'), children: t('ngưỡng {t} - xác nhận {s} s quy tắc {r}', { t: res.threshold, s: res.confirm_seconds, r: res.confirm_rule.toUpperCase() }) },
                { key: 'sp', label: t('Tốc độ xử lý'), children: t('×{x} thời gian thật - pose {p} ms - mô hình {m} ms', { x: res.speed_x, p: res.pose_ms, m: res.model_ms }) },
                { key: 'pp', label: t('Số người tối đa'), children: res.max_people },
              ] : []),
              { key: 'up', label: t('Tải lên'), children: `${fmtTime(v.created_at)}${v.created_by ? ` - ${v.created_by}` : ''}` },
              { key: 'note', label: t('Ghi chú'), children: can('admin') ? (
                <Input.TextArea autoSize={{ minRows: 1, maxRows: 4 }} defaultValue={v.note ?? ''} onChange={(e) => setNote(e.target.value)}
                  onBlur={() => { if (note != null && note !== (v.note ?? '')) patch.mutate({ note }) }} placeholder={t('Mô tả video, góc quay...')} />) : (v.note ?? '-') },
            ]} />
          </Card>
        </Col>
      </Row>
    </>
  )
}
