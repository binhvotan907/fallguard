import { AlertFilled, ArrowLeftOutlined, CheckOutlined, CloseCircleOutlined, FireOutlined, MessageOutlined, SafetyCertificateOutlined, StopOutlined, UserOutlined, WarningOutlined } from '@ant-design/icons'
import { Button, Card, Col, Descriptions, Empty, Image, Input, Modal, Result, Row, Space, Spin, Tabs, Timeline, Typography } from 'antd'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, authUrl } from '../api/client'
import { useAction, useAlert } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import type { AlertDetail } from '../api/types'
import { PageHeader, StatusPill, VerdictTag } from '../components/common'
import { motion } from 'motion/react'
import { EASE } from '../components/motion'
import type { ReactNode } from 'react'
import { SkeletonPlayer } from '../components/SkeletonPlayer'
import { duration, EVENT_KIND, fmtTime, RESOLUTION } from '../utils/format'
import { t, tMsg } from '../i18n'

/** Thanh tiến trình xử lý: Nghi ngã → Xác nhận → Nhận xử lý → Hoàn tất (vạch nối chạy dần khi hoàn thành bước). */
function Stepper({ a }: { a: AlertDetail }) {
  const hhmm = (s?: string | null) => (s ? fmtTime(s).slice(0, 8) : '')
  const cancelled = a.status === 'cancelled'
  const steps: { label: string; icon: ReactNode; time: string; state: 'done' | 'current' | 'todo' | 'skipped'; danger?: boolean }[] = [
    { label: t('Nghi ngã'), icon: <WarningOutlined />, time: hhmm(a.onset_at), state: 'done' },
    cancelled
      ? { label: t('Tự hủy'), icon: <StopOutlined />, time: hhmm(a.cancelled_at), state: 'done' }
      : { label: t('Xác nhận té ngã'), icon: <AlertFilled />, time: hhmm(a.confirmed_at), state: a.confirmed_at ? 'done' : 'current' },
    { label: t('Nhận xử lý|bước'), icon: <UserOutlined />, time: a.acknowledged_at ? `${hhmm(a.acknowledged_at)} - ${a.acknowledged_by?.full_name ?? ''}` : '',
      state: cancelled ? 'skipped' : a.acknowledged_at ? 'done' : a.status === 'confirmed' ? 'current' : a.resolution === 'stood_up' ? 'skipped' : 'todo', danger: a.status === 'confirmed' },
    { label: a.resolution === 'stood_up' ? t('Tự đứng dậy') : t('Hoàn tất'), icon: <CheckOutlined />, time: hhmm(a.resolved_at),
      state: cancelled ? 'skipped' : a.resolved_at ? 'done' : a.status === 'acknowledged' ? 'current' : 'todo' },
  ]
  return (
    <div className="stepper">
      {steps.map((st, i) => (
        <div key={st.label} className={`step ${st.state} ${st.danger && st.state === 'current' ? 'danger' : ''}`}>
          {i < steps.length - 1 && (
            <span className="step-line"><motion.i initial={{ width: 0 }} animate={{ width: steps[i + 1].state === 'done' ? '100%' : '0%' }} transition={{ duration: 0.6, delay: 0.15 * i, ease: EASE }} /></span>
          )}
          <motion.span className="step-dot" initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ delay: 0.1 * i, type: 'spring', stiffness: 420, damping: 22 }}>
            {st.state === 'done' ? (st.label === t('Tự hủy') ? <StopOutlined /> : <CheckOutlined />) : st.icon}
          </motion.span>
          <div className="step-label">{st.label}</div>
          <div className="step-time">{st.state === 'skipped' ? t('Bỏ qua') : st.time || (st.state === 'current' ? t('Đang chờ...') : '')}</div>
        </div>
      ))}
    </div>
  )
}

const sec = (a?: string | null, b?: string | null) => (a && b ? (new Date(b).getTime() - new Date(a).getTime()) / 1000 : null)
// theo giây đã làm tròn xuống như giờ hiển thị (HH:mm:ss), để "+N giây" khớp với hai mốc giờ trên màn hình
const secShown = (a?: string | null, b?: string | null) => (a && b ? Math.floor(new Date(b).getTime() / 1000) - Math.floor(new Date(a).getTime() / 1000) : null)

export default function AlertDetailPage() {
  const id = Number(useParams().id)
  const nav = useNavigate()
  const family = useAuth().can('viewer')   // thành viên gia đình: bỏ mã cảnh báo, xác suất, track, phiên bản mô hình
  const { data: a, isLoading, isError } = useAlert(id)
  const [note, setNote] = useState('')
  const [resolveOpen, setResolveOpen] = useState(false)
  const [resolveNote, setResolveNote] = useState('')
  const inv = { invalidate: [['alert', id], ['alerts'], ['overview']] }
  const ack = useAction(() => api.post<AlertDetail>(`/api/alerts/${id}/acknowledge`), { success: t('Đã nhận xử lý'), ...inv })
  const resolve = useAction((n: string) => api.post(`/api/alerts/${id}/resolve`, { note: n || null }), {
    success: t('Đã đánh dấu xử lý xong'), ...inv, onSuccess: () => { setResolveOpen(false); setResolveNote('') },
  })
  const verdict = useAction((v: string) => api.post(`/api/alerts/${id}/verdict`, { verdict: v }), { success: t('Đã lưu đánh giá - cảm ơn phản hồi của bạn'), ...inv })
  const addNote = useAction((m: string) => api.post(`/api/alerts/${id}/notes`, { message: m }), { success: t('Đã thêm ghi chú'), ...inv, onSuccess: () => setNote('') })

  if (isLoading) return <Spin size="large" style={{ display: 'block', margin: '80px auto' }} />
  if (isError || !a) return <Result status="404" title={t('Không tìm thấy cảnh báo')} extra={<Button onClick={() => nav('/alerts')}>{t('Quay lại')}</Button>} />

  const open = a.status === 'confirmed' || a.status === 'acknowledged' || a.status === 'suspected'
  return (
    <>
      <PageHeader eyebrow={t('Chi tiết cảnh báo')} title={<Space><Button type="text" icon={<ArrowLeftOutlined />} onClick={() => nav(-1)} />{family ? t('Té ngã lúc {time}', { time: fmtTime(a.onset_at) }) : t('Cảnh báo #{id}', { id: a.id })}<StatusPill status={a.status} /></Space>}
        subtitle={`${a.camera.name}${a.camera.location ? ' - ' + a.camera.location : ''}`}
        extra={<>
          {a.status === 'confirmed' && <Button type="primary" icon={<CheckOutlined />} loading={ack.isPending} onClick={() => ack.mutate(undefined)}>{t('Nhận xử lý')}</Button>}
          {open && <Button icon={<SafetyCertificateOutlined />} onClick={() => setResolveOpen(true)}>{t('Đã xử lý xong|nút')}</Button>}
        </>} />

      {a.status === 'confirmed' && (
        <motion.div className="callout red" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
          <AlertFilled />
          <div><b>{t('Té ngã đã được xác nhận và chưa có ai nhận xử lý')}</b>{t('Hãy kiểm tra người bị ngã, sau đó bấm “Nhận xử lý” để những người chăm sóc khác biết bạn đang hỗ trợ.')}</div>
        </motion.div>
      )}
      <Stepper a={a} />

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={15}>
          <Card styles={{ body: { paddingTop: 8 } }}>
            <Tabs items={[
              { key: 'clip', label: t('Phát lại khung xương'), children: a.has_clip ? <SkeletonPlayer alertId={a.id} caption={!family} /> : <Empty description={a.status === 'cancelled' ? t('Cảnh báo đã hủy - không lưu dữ liệu') : t('Đang chờ worker gửi dữ liệu keypoint...')} /> },
              { key: 'snap', label: t('Ảnh lúc xác nhận'), children: a.has_snapshot ? <Image src={authUrl(`/api/alerts/${a.id}/snapshot`)} style={{ borderRadius: 8 }} /> : <Empty description={t('Không có ảnh')} /> },
            ]} />
          </Card>
        </Col>
        <Col xs={24} xl={9}>
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Card title={t('Đánh giá cảnh báo')} size="small" extra={<VerdictTag verdict={a.verdict} />}>
              <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
                {family ? t('Đánh giá của bạn giúp hệ thống báo chính xác hơn.') : t('Phản hồi của bạn giúp đo độ chính xác khi chạy thật và làm dữ liệu tái huấn luyện mô hình.')}
              </Typography.Paragraph>
              <Space wrap>
                <Button danger={a.verdict !== 'true_fall'} type={a.verdict === 'true_fall' ? 'primary' : 'default'} icon={<FireOutlined />}
                  loading={verdict.isPending && verdict.variables === 'true_fall'} onClick={() => verdict.mutate('true_fall')}>{t('Té ngã thật')}</Button>
                <Button type={a.verdict === 'false_alarm' ? 'primary' : 'default'} icon={<CloseCircleOutlined />}
                  loading={verdict.isPending && verdict.variables === 'false_alarm'} onClick={() => verdict.mutate('false_alarm')}>{t('Báo nhầm')}</Button>
              </Space>
              {a.verdict_by && <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8, marginBottom: 0 }}>{t('bởi')} {a.verdict_by.full_name} - {fmtTime(a.verdict_at)}</Typography.Paragraph>}
            </Card>
            <Card title={t('Thông tin')} size="small">
              <Descriptions column={1} size="small" items={[
                { key: 'onset', label: t('Bắt đầu ngã'), children: fmtTime(a.onset_at) },
                { key: 'conf', label: t('Xác nhận'), children: a.confirmed_at ? `${fmtTime(a.confirmed_at)} (+${duration(secShown(a.onset_at, a.confirmed_at))})` : '-' },
                { key: 'ack', label: t('Nhận xử lý|bước'), children: a.acknowledged_at ? `${a.acknowledged_by?.full_name ?? ''} - ${(sec(a.confirmed_at, a.acknowledged_at) ?? 0) < 0 ? t('ngay khi nghi ngã') : t('sau {d}', { d: duration(sec(a.confirmed_at, a.acknowledged_at)) })}` : '-' },
                { key: 'res', label: t('Hoàn tất'), children: a.resolved_at ? `${a.resolution ? RESOLUTION[a.resolution] : ''} - ${fmtTime(a.resolved_at)}` : '-' },
                ...(family ? [] : [
                  { key: 'p', label: t('Xác suất cao nhất'), children: a.probability != null ? `${(a.probability * 100).toFixed(1)}%` : '-' },
                  { key: 'track', label: t('Người (track)'), children: a.track_id != null ? `#${a.track_id}` : '-' },
                  { key: 'mv', label: t('Mô hình'), children: <span className="mono">{a.model_version ?? '-'}</span> },
                ]),
              ]} />
            </Card>
            <Card title={t('Diễn biến')} size="small">
              <Timeline items={a.events.map((e) => ({
                color: e.kind === 'confirmed' ? 'red' : e.kind === 'resolved' ? 'green' : e.kind === 'cancelled' ? 'gray' : e.kind === 'suspected' ? 'orange' : 'blue',
                children: <>
                  <b>{EVENT_KIND[e.kind] ?? e.kind}</b>{e.user && <> - {e.user.full_name}</>}
                  {e.message && <div>{tMsg(e.message)}</div>}
                  <div className="timeline-time">{fmtTime(e.at)}</div>
                </>,
              }))} />
              <Space.Compact style={{ width: '100%' }}>
                <Input placeholder={t('Thêm ghi chú...')} value={note} onChange={(e) => setNote(e.target.value)} onPressEnter={() => note.trim() && addNote.mutate(note.trim())} />
                <Button icon={<MessageOutlined />} loading={addNote.isPending} disabled={!note.trim()} onClick={() => addNote.mutate(note.trim())}>{t('Gửi')}</Button>
              </Space.Compact>
            </Card>
          </Space>
        </Col>
      </Row>

      <Modal open={resolveOpen} title={t('Xác nhận đã xử lý xong')} okText={t('Hoàn tất')} cancelText={t('Hủy')} confirmLoading={resolve.isPending}
        onOk={() => resolve.mutate(resolveNote)} onCancel={() => setResolveOpen(false)}>
        <Typography.Paragraph>{t('Hệ thống sẽ bỏ trạng thái “đã ngã” của người này trên camera.')}</Typography.Paragraph>
        <Input.TextArea rows={3} placeholder={t('Ghi chú (vd: đã đỡ dậy, không bị thương)')} value={resolveNote} onChange={(e) => setResolveNote(e.target.value)} />
      </Modal>
    </>
  )
}
