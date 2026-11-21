import {
  CheckCircleFilled, CloseCircleFilled, CloudUploadOutlined, DeleteOutlined, ExperimentOutlined, FieldTimeOutlined,
  InboxOutlined, ReloadOutlined, ThunderboltOutlined, VideoCameraOutlined, WarningOutlined,
} from '@ant-design/icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Card, Empty, Modal, Popconfirm, Progress, Segmented, Select, Space, Table, Tag, Tooltip, Typography, Upload } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { UploadFile } from 'antd/es/upload/interface'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import { useAction } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { PageHeader, StatCard } from '../components/common'
import { t } from '../i18n'
import { fmtTime, fromNow } from '../utils/format'

export interface VideoTest {
  id: number; name: string; note: string | null; label: 'fall' | 'adl' | 'unknown'; status: 'queued' | 'processing' | 'done' | 'failed'
  progress: number; size_bytes: number; duration_s: number | null; model_version: string | null; error: string | null
  settings: { analysis_fps?: number }; created_at: string; started_at: string | null; finished_at: string | null; created_by: string | null
  has_dets: boolean; first_suspected_t: number | null; first_confirmed_t: number | null; n_confirmed: number | null; speed_x: number | null
  detected: boolean | null; confirmed?: boolean; pending_end?: boolean; correct: boolean | null; result?: Record<string, unknown>
}
interface Summary {
  total: number; done: number; queued: number; failed: number; falls_total: number; falls_detected: number; falls_confirmed: number
  adl_total: number; adl_alarmed: number; adl_hours: number; adl_alerts: number; false_alarms_per_hour: number | null; median_speed_x: number | null
}

export const LABEL: Record<string, { label: string; color: string }> = {
  fall: { label: 'Té ngã', color: 'red' }, adl: { label: 'Sinh hoạt', color: 'blue' }, unknown: { label: 'Chưa gắn nhãn', color: 'default' },
}
export const fmtSec = (s: number | null | undefined) => s == null ? '-' : s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`
const fmtSize = (b: number) => b > 1 << 30 ? `${(b / (1 << 30)).toFixed(1)} GB` : `${(b / (1 << 20)).toFixed(1)} MB`
const pct = (a: number, b: number) => b ? `${Math.round((100 * a) / b)}%` : '-'

export function ResultTag({ v }: { v: Pick<VideoTest, 'status' | 'detected' | 'confirmed' | 'pending_end' | 'progress' | 'error'> }) {
  if (v.status === 'queued') return <Tag>{t('Đang chờ')}</Tag>
  if (v.status === 'processing') return <Progress percent={Math.round(v.progress * 100)} size="small" status="active" style={{ width: 120, margin: 0 }} />
  if (v.status === 'failed') return <Tooltip title={v.error}><Tag color="error">{t('Lỗi')}</Tag></Tooltip>
  if (v.confirmed) return <Tag color="red" icon={<WarningOutlined />}>{t('Có cảnh báo')}</Tag>
  if (v.pending_end) return <Tooltip title={t('Video kết thúc khi đang chờ xác nhận tư thế - tính là phát hiện như khi chấm test ngoài')}><Tag color="orange">{t('Nghi ngã (hết video)')}</Tag></Tooltip>
  return <Tag color="green">{t('Không cảnh báo')}</Tag>
}

function UploadModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [files, setFiles] = useState<UploadFile[]>([])
  const [label, setLabel] = useState<'fall' | 'adl' | 'unknown'>('fall')
  const [fps, setFps] = useState<number>(10)
  const [busy, setBusy] = useState(false)
  const [prog, setProg] = useState<Record<string, number>>({})
  const qc = useQueryClient()
  const { message } = App.useApp()

  const submit = async () => {
    setBusy(true)
    let ok = 0
    for (const f of files) {
      const fd = new FormData()
      fd.append('file', f.originFileObj as File)
      fd.append('label', label)
      fd.append('analysis_fps', String(fps))
      try {
        await api.post('/api/video-tests', fd, {
          timeout: 0, onUploadProgress: (e) => setProg((p) => ({ ...p, [f.uid]: e.total ? e.loaded / e.total : 0 })),
        })
        ok++
      } catch (e) {
        void message.error(`${f.name}: ${errorMessage(e)}`)
      }
    }
    setBusy(false)
    if (ok) void message.success(t('Đã tải {n} video lên - worker sẽ xử lý lần lượt', { n: ok }))
    void qc.invalidateQueries({ queryKey: ['video-tests'] })
    setFiles([]); setProg({})
    onClose()
  }

  return (
    <Modal open={open} title={t('Tải video kiểm thử')} onCancel={() => !busy && onClose()} width={620} destroyOnHidden
      okText={t('Tải lên {n} video', { n: files.length })} cancelText={t('Hủy')} okButtonProps={{ disabled: !files.length, loading: busy }} onOk={() => void submit()}>
      <Space direction="vertical" size={14} style={{ width: '100%' }}>
        <Upload.Dragger multiple accept=".mp4,.mov,.m4v,.avi,.mkv,.webm,video/*" fileList={files} beforeUpload={() => false}
          onChange={({ fileList }) => setFiles(fileList)} disabled={busy}
          itemRender={(node, f) => <div>{node}{prog[f.uid] != null && <Progress percent={Math.round(prog[f.uid] * 100)} size="small" />}</div>}>
          <p className="ant-upload-drag-icon"><InboxOutlined /></p>
          <p className="ant-upload-text">{t('Kéo thả hoặc bấm để chọn video')}</p>
          <p className="ant-upload-hint">{t('MP4, MOV, AVI, MKV, WEBM. Chọn nhiều video cùng loại một lần.')}</p>
        </Upload.Dragger>
        <div>
          <Typography.Text strong>{t('Nhãn của các video này')}</Typography.Text>
          <Segmented block style={{ marginTop: 6 }} value={label} onChange={(v) => setLabel(v as typeof label)} options={[
            { value: 'fall', label: t('Có té ngã') }, { value: 'adl', label: t('Sinh hoạt bình thường') }, { value: 'unknown', label: t('Chưa rõ') },
          ]} />
        </div>
        <div>
          <Typography.Text strong>{t('Tốc độ phân tích')}</Typography.Text>
          <Select style={{ width: '100%', marginTop: 6 }} value={fps} onChange={setFps} options={[
            { value: 10, label: t('10 khung/giây - giống camera thật trên laptop (khuyên dùng)') },
            { value: 15, label: t('15 khung/giây') },
            { value: 0, label: t('Mọi khung hình của video (chậm hơn)') },
          ]} />
        </div>
        <Alert type="info" showIcon message={t('Nên quay ngang, thấy toàn thân. Hệ thống cắt giữa khung hình về tỉ lệ 3:2 như dữ liệu huấn luyện nên video quay dọc sẽ bị cắt nhiều. Video chỉ lưu trên máy chủ của bạn, kết quả không tạo cảnh báo thật.')} />
      </Space>
    </Modal>
  )
}

export default function VideoTestsPage() {
  const { can } = useAuth()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const [label, setLabel] = useState<string>('all')
  const list = useQuery({ queryKey: ['video-tests', 'list'], queryFn: async () => (await api.get<VideoTest[]>('/api/video-tests')).data,
    refetchInterval: (q) => (q.state.data ?? []).some((v) => v.status === 'queued' || v.status === 'processing') ? 3000 : 20000 })
  const sum = useQuery({ queryKey: ['video-tests', 'summary'], queryFn: async () => (await api.get<Summary>('/api/video-tests/summary')).data, refetchInterval: 10000 })
  const rerun = useAction((id: number) => api.post(`/api/video-tests/${id}/rerun`), { success: t('Đã đưa vào hàng đợi'), invalidate: [['video-tests']] })
  const del = useAction((id: number) => api.delete(`/api/video-tests/${id}`), { success: t('Đã xóa'), invalidate: [['video-tests']] })
  const s = sum.data
  const rows = (list.data ?? []).filter((v) => label === 'all' || v.label === label)

  const columns: ColumnsType<VideoTest> = [
    { title: t('Video'), key: 'name', render: (_, v) => (
      <div style={{ minWidth: 0 }}>
        <Tooltip title={v.name} placement="topLeft"><a className="cell-ellipsis" onClick={() => nav(`/video-tests/${v.id}`)} style={{ fontWeight: 600 }}>{v.name}</a></Tooltip>
        <Typography.Text type="secondary" className="cell-ellipsis" style={{ fontSize: 12 }}>
          {fmtSec(v.duration_s)} - {fmtSize(v.size_bytes)} - <Tooltip title={fmtTime(v.created_at)}>{fromNow(v.created_at)}</Tooltip>{v.note ? ` - ${v.note}` : ''}
        </Typography.Text>
      </div>) },
    { title: t('Nhãn'), key: 'label', width: 112, render: (_, v) => <Tag color={LABEL[v.label].color}>{t(LABEL[v.label].label)}</Tag> },
    { title: t('Kết quả'), key: 'res', width: 170, render: (_, v) => <ResultTag v={v} /> },
    { title: t('Đúng / sai'), key: 'ok', width: 92, align: 'center', render: (_, v) => v.correct == null ? '-'
      : v.correct ? <CheckCircleFilled style={{ color: 'var(--success)', fontSize: 18 }} /> : <CloseCircleFilled style={{ color: 'var(--danger)', fontSize: 18 }} /> },
    { title: t('Cảnh báo lúc'), key: 'at', width: 124, responsive: ['md'], render: (_, v) => v.first_confirmed_t != null ? fmtSec(v.first_confirmed_t)
      : v.first_suspected_t != null ? <Typography.Text type="secondary">{t('nghi')} {fmtSec(v.first_suspected_t)}</Typography.Text> : '-' },
    { title: t('Tốc độ'), key: 'sp', width: 84, responsive: ['xl'], render: (_, v) => v.speed_x ? `×${v.speed_x}` : '-' },
    ...(can('admin') ? [{ title: '', key: 'act', width: 88, render: (_: unknown, v: VideoTest) => (
      <Space size={2}>
        <Tooltip title={t('Chạy lại')}><Button type="text" size="small" icon={<ReloadOutlined />} disabled={v.status === 'queued'} onClick={() => rerun.mutate(v.id)} /></Tooltip>
        <Popconfirm title={t('Xóa video này?')} okText={t('Xóa')} okButtonProps={{ danger: true }} cancelText={t('Hủy')} onConfirm={() => del.mutate(v.id)}>
          <Button type="text" size="small" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      </Space>) }] : []),
  ]

  return (
    <>
      <PageHeader eyebrow="MLOps - Offline evaluation" title={t('Kiểm thử video')}
        subtitle={t('Tải video té ngã và sinh hoạt bình thường lên để chạy đúng mô hình đang triển khai, xem từng sự kiện và đo độ chính xác.')}
        extra={can('admin') && <Button type="primary" icon={<CloudUploadOutlined />} onClick={() => setOpen(true)}>{t('Tải video lên')}</Button>} />

      <div className="kpi-grid kpi-4" style={{ marginBottom: 16 }}>
        <StatCard icon={<VideoCameraOutlined />} label={t('Video đã xử lý')} value={s?.done} tone="brand"
          foot={s && s.queued ? t('{n} video đang chờ / xử lý', { n: s.queued }) : t('{n} video tất cả', { n: s?.total ?? 0 })} />
        <StatCard icon={<CheckCircleFilled />} label={t('Phát hiện té ngã')} value={s ? pct(s.falls_detected, s.falls_total) : undefined} tone="ok"
          foot={t('{a}/{b} video té ngã - {c} có cảnh báo xác nhận', { a: s?.falls_detected ?? 0, b: s?.falls_total ?? 0, c: s?.falls_confirmed ?? 0 })} />
        <StatCard icon={<WarningOutlined />} label={t('Báo nhầm khi sinh hoạt')} value={s ? pct(s.adl_alarmed, s.adl_total) : undefined} tone="warn"
          foot={s?.false_alarms_per_hour != null ? t('{a}/{b} video - {r} lần / giờ', { a: s.adl_alarmed, b: s.adl_total, r: s.false_alarms_per_hour }) : t('{a}/{b} video', { a: s?.adl_alarmed ?? 0, b: s?.adl_total ?? 0 })} />
        <StatCard icon={<ThunderboltOutlined />} label={t('Tốc độ xử lý')} value={s?.median_speed_x != null ? `×${s.median_speed_x}` : undefined} tone="violet"
          foot={t('so với thời gian thật (trung vị)')} />
      </div>

      <Card styles={{ body: { padding: 0 } }}>
        <div className="toolbar" style={{ padding: '14px 16px', marginBottom: 0, borderBottom: '1px solid var(--border)' }}>
          <Segmented value={label} onChange={(v) => setLabel(v as string)} options={[
            { value: 'all', label: t('Tất cả') }, { value: 'fall', label: t('Té ngã') }, { value: 'adl', label: t('Sinh hoạt') }, { value: 'unknown', label: t('Chưa gắn nhãn') },
          ]} />
          <Typography.Text type="secondary" style={{ fontSize: 12.5 }}><FieldTimeOutlined /> {t('Đánh giá: có cảnh báo xác nhận, hoặc video hết khi đang chờ xác nhận = phát hiện')}</Typography.Text>
        </div>
        <Table rowKey="id" columns={columns} dataSource={rows} loading={list.isLoading} pagination={{ pageSize: 20, hideOnSinglePage: true }} tableLayout="fixed" scroll={{ x: 820 }}
          onRow={(v) => ({ onDoubleClick: () => nav(`/video-tests/${v.id}`) })}
          locale={{ emptyText: <Empty image={<ExperimentOutlined style={{ fontSize: 40, color: 'var(--faint)' }} />}
            description={can('admin') ? t('Chưa có video. Bấm "Tải video lên" để bắt đầu.') : t('Chưa có video kiểm thử')} /> }} />
      </Card>
      <UploadModal open={open} onClose={() => setOpen(false)} />
    </>
  )
}
