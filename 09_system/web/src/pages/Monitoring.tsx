import { AimOutlined, DashboardOutlined, FieldTimeOutlined, FireOutlined } from '@ant-design/icons'
import { Card, Col, Empty, Row, Segmented, Select, Table } from 'antd'
import { useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useEffect, useState } from 'react'
import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { useCameras } from '../api/hooks'
import { AreaGrad, ChartTip, PageHeader, StatCard } from '../components/common'
import { DriftCard } from '../components/DriftCard'
import { OpsCard } from '../components/OpsCard'
import { BRAND } from '../theme'
import { duration, fmtNum, pct } from '../utils/format'
import { t } from '../i18n'

interface MetricPoint { ts: string; fps?: number; pose_ms?: number; model_ms?: number; n_people?: number; kp_conf?: number }
interface PredPoint { ts: string; n: number; fall_ratio: number; mean_prob: number | null; p95_latency_ms: number | null; with_people: number }
interface PredStats { step_seconds: number; total: number; fall: number; fall_ratio: number | null; by_model_version: Record<string, number>; points: PredPoint[] }
interface QualityRow { model_version: string; suspected: number; cancelled: number; confirmed: number; true_fall: number; false_alarm: number; missed_by_confirm: number; unreviewed: number; precision: number | null; median_ack_seconds: number | null }
interface Quality { days: number; by_model_version: QualityRow[]; monitored_hours: number; false_alarms_per_hour: number | null }

const AXIS = { fontSize: 12, stroke: 'var(--muted)', tickLine: false, axisLine: false } as const
const tick = (v: string) => dayjs(v).format('HH:mm')
const tipTime = (v: string | number) => dayjs(v).format('HH:mm:ss - DD/MM')
const f2 = (v: number) => v.toFixed(2)

function Legend({ items }: { items: [string, string][] }) {
  return <div style={{ marginBottom: 6 }}>{items.map(([c, l]) => <span key={l} className="legend-dot"><i style={{ background: c }} />{l}</span>)}</div>
}

export default function MonitoringPage() {
  const { data: cams = [] } = useCameras()
  const [cameraId, setCameraId] = useState<number | undefined>()
  const [minutes, setMinutes] = useState(60)
  useEffect(() => { if (cameraId == null && cams.length) setCameraId(cams[0].id) }, [cams, cameraId])

  const metrics = useQuery({
    queryKey: ['mon-metrics', cameraId, minutes], enabled: cameraId != null, refetchInterval: 10000,
    queryFn: async () => (await api.get<{ points: MetricPoint[] }>('/api/monitoring/metrics', { params: { camera_id: cameraId, minutes } })).data,
  })
  const preds = useQuery({
    queryKey: ['mon-preds', cameraId, minutes], enabled: cameraId != null, refetchInterval: 15000,
    queryFn: async () => (await api.get<PredStats>('/api/monitoring/predictions', { params: { camera_id: cameraId, hours: Math.max(1, Math.round(minutes / 60)) } })).data,
  })
  const quality = useQuery({ queryKey: ['mon-quality'], queryFn: async () => (await api.get<Quality>('/api/monitoring/quality', { params: { days: 30 } })).data })

  const m = metrics.data?.points ?? []
  const p = preds.data?.points ?? []
  const last = m[m.length - 1]

  return (
    <>
      <PageHeader eyebrow="MLOps - Monitoring" title={t('Giám sát mô hình')} subtitle={t('Hiệu năng, đầu ra và chất lượng của mô hình khi chạy thật trên từng camera.')}
        extra={<>
          <Select style={{ width: 220 }} value={cameraId} onChange={setCameraId} options={cams.map((c) => ({ value: c.id, label: c.name }))} placeholder={t('Chọn camera')} />
          <Segmented value={minutes} onChange={(v) => setMinutes(v as number)} options={[{ label: t('1 giờ'), value: 60 }, { label: t('6 giờ'), value: 360 }, { label: t('24 giờ'), value: 1440 }, { label: t('7 ngày'), value: 10080 }]} />
        </>} />
      <Row gutter={[18, 18]} className="stagger">
        <Col xs={12} lg={6}><StatCard tone="cyan" icon={<DashboardOutlined />} label={t('FPS xử lý')} value={last?.fps ?? null} decimals={1} foot={t('khung hình / giây (hiện tại)')} /></Col>
        <Col xs={12} lg={6}><StatCard tone="violet" icon={<FieldTimeOutlined />} label={t('Thời gian pose / frame')} value={last?.pose_ms ?? null} suffix="ms" foot={t('mô hình + hậu xử lý {v} ms', { v: last?.model_ms?.toFixed(1) ?? '-' })} /></Col>
        <Col xs={12} lg={6}><StatCard tone="warn" icon={<FireOutlined />} label={t('Tỉ lệ giây dự đoán Fall')} value={preds.data?.fall_ratio != null ? preds.data.fall_ratio * 100 : null} decimals={2} suffix="%" foot={t('{n} giây đã dự đoán', { n: fmtNum(preds.data?.total ?? 0) })} /></Col>
        <Col xs={12} lg={6}><StatCard tone="danger" icon={<AimOutlined />} label={t('Báo nhầm / giờ giám sát')} value={quality.data?.false_alarms_per_hour ?? null} decimals={3} foot={t('{n} giờ dữ liệu - 30 ngày', { n: quality.data?.monitored_hours ?? 0 })} /></Col>

        <Col span={24}><OpsCard /></Col>
        <Col span={24}><DriftCard cameraId={cameraId} /></Col>

        <Col xs={24} xl={12}>
          <Card title={t('Hiệu năng xử lý')}>
            {m.length ? (<>
              <Legend items={[[BRAND.primary, 'FPS'], [BRAND.warning, 'Pose (ms)'], [BRAND.success, t('Mô hình (ms)')]]} />
              <ResponsiveContainer width="100%" height={250}>
                <AreaChart data={m} margin={{ left: -14, right: 0, top: 6 }}>
                  <defs><AreaGrad id="mF" color={BRAND.primary} /></defs>
                  <CartesianGrid strokeDasharray="4 6" vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="ts" tickFormatter={tick} minTickGap={40} {...AXIS} />
                  <YAxis yAxisId="l" {...AXIS} />
                  <YAxis yAxisId="r" orientation="right" {...AXIS} />
                  <Tooltip content={<ChartTip labelFormat={tipTime} valueFormat={f2} />} />
                  <Area yAxisId="l" type="monotone" dataKey="fps" name="FPS" stroke={BRAND.primary} strokeWidth={2.5} fill="url(#mF)" />
                  <Line yAxisId="r" type="monotone" dataKey="pose_ms" name="Pose (ms)" stroke={BRAND.warning} dot={false} strokeWidth={2} />
                  <Line yAxisId="r" type="monotone" dataKey="model_ms" name={t('Mô hình (ms)')} stroke={BRAND.success} dot={false} strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </>) : <Empty description={t('Chưa có dữ liệu heartbeat')} />}
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <Card title={t('Đầu ra mô hình')}>
            {p.length ? (<>
              <Legend items={[[BRAND.violet, t('Xác suất té ngã TB')], [BRAND.danger, t('Tỉ lệ Fall')]]} />
              <ResponsiveContainer width="100%" height={250}>
                <AreaChart data={p} margin={{ left: -14, right: 8, top: 6 }}>
                  <defs><AreaGrad id="mP" color={BRAND.violet} /><AreaGrad id="mR" color={BRAND.danger} /></defs>
                  <CartesianGrid strokeDasharray="4 6" vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="ts" tickFormatter={tick} minTickGap={40} {...AXIS} />
                  <YAxis domain={[0, 1]} {...AXIS} />
                  <Tooltip content={<ChartTip labelFormat={tipTime} valueFormat={(v) => v.toFixed(3)} />} />
                  <Area type="monotone" dataKey="mean_prob" name={t('Xác suất TB')} stroke={BRAND.violet} strokeWidth={2.5} fill="url(#mP)" />
                  <Area type="monotone" dataKey="fall_ratio" name={t('Tỉ lệ Fall')} stroke={BRAND.danger} strokeWidth={2} fill="url(#mR)" />
                </AreaChart>
              </ResponsiveContainer>
            </>) : <Empty description={t('Chưa có dự đoán')} />}
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <Card title={t('Dữ liệu đầu vào - tín hiệu drift')}>
            {m.length ? (<>
              <Legend items={[[BRAND.cyan, t('Độ tin cậy keypoint TB')], [BRAND.slate, t('Số người / frame')]]} />
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={m} margin={{ left: -14, right: 0, top: 6 }}>
                  <defs><AreaGrad id="mK" color={BRAND.cyan} /></defs>
                  <CartesianGrid strokeDasharray="4 6" vertical={false} stroke="var(--border)" />
                  <XAxis dataKey="ts" tickFormatter={tick} minTickGap={40} {...AXIS} />
                  <YAxis yAxisId="l" domain={[0, 1]} {...AXIS} />
                  <YAxis yAxisId="r" orientation="right" {...AXIS} />
                  <Tooltip content={<ChartTip labelFormat={tipTime} valueFormat={f2} />} />
                  <Area yAxisId="l" type="monotone" dataKey="kp_conf" name={t('Độ tin cậy keypoint')} stroke={BRAND.cyan} strokeWidth={2.5} fill="url(#mK)" />
                  <Line yAxisId="r" type="monotone" dataKey="n_people" name={t('Số người')} stroke={BRAND.slate} dot={false} strokeDasharray="5 4" />
                </AreaChart>
              </ResponsiveContainer>
            </>) : <Empty />}
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <Card title={t('Chất lượng theo phiên bản mô hình')} extra={<span className="page-sub" style={{ margin: 0, fontSize: 12.5 }}>{t('phản hồi người dùng - 30 ngày')}</span>}>
            <Table size="small" rowKey="model_version" pagination={false} dataSource={quality.data?.by_model_version} tableLayout="fixed" scroll={{ x: 560 }}
              columns={[
                { title: t('Phiên bản'), dataIndex: 'model_version', ellipsis: true, render: (v) => <span className="mono">{v}</span> },
                { title: t('Nghi ngã'), dataIndex: 'suspected', width: 76, align: 'right' },
                { title: t('Tự hủy'), dataIndex: 'cancelled', width: 68, align: 'right', responsive: ['xxl'] },
                { title: t('Xác nhận'), dataIndex: 'confirmed', width: 76, align: 'right' },
                { title: t('Đúng / nhầm'), key: 'v', width: 96, align: 'right', render: (_, r: QualityRow) => `${r.true_fall} / ${r.false_alarm}` },
                { title: 'Precision', dataIndex: 'precision', width: 82, align: 'right', render: (v) => pct(v) },
                { title: t('Phản hồi'), dataIndex: 'median_ack_seconds', width: 80, align: 'right', responsive: ['xxl'], render: (v) => duration(v) },
              ]} />
          </Card>
        </Col>
      </Row>
    </>
  )
}
