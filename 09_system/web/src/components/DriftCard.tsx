import { CheckCircleFilled, ExclamationCircleFilled, InfoCircleOutlined, WarningFilled } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Card, Col, Empty, Row, Segmented, Table, Tooltip as AntTooltip } from 'antd'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { t } from '../i18n'
import { BRAND } from '../theme'
import { AXIS, ChartTip, GRID } from './common'

interface DriftFeature { name: string; psi: number | null; nan_psi: number | null; ref_mean: number | null; cur_mean: number | null; ref_nan: number; cur_nan: number }
interface DriftReport {
  available: boolean; reason?: string; status?: 'insufficient' | 'stable' | 'watch' | 'drift'; n?: number; hours?: number
  median_psi?: number | null; max_psi?: number | null; n_drifted?: number
  thresholds?: { warn: number; alert: number; feature: number; min_samples: number; warn_features: number; alert_features: number }
  reference?: { model: string; experiment: string; source: string; n_frames: number; created: string }
  features?: DriftFeature[]; series?: { ts: string; n: number; median_psi: number | null; max_psi: number | null }[]
}

const STATUS = {
  stable: { color: BRAND.success, icon: <CheckCircleFilled />, label: 'Ổn định', desc: 'Dữ liệu camera giống phân bố huấn luyện.' },
  watch: { color: BRAND.warning, icon: <WarningFilled />, label: 'Cần theo dõi', desc: 'Một số đặc trưng bắt đầu lệch khỏi dữ liệu huấn luyện.' },
  drift: { color: BRAND.danger, icon: <ExclamationCircleFilled />, label: 'Phát hiện drift', desc: 'Dữ liệu đã thay đổi đáng kể, nên đánh giá lại và cân nhắc tái huấn luyện mô hình.' },
  insufficient: { color: BRAND.slate, icon: <InfoCircleOutlined />, label: 'Chưa đủ dữ liệu', desc: 'Cần thêm mẫu đặc trưng từ camera (mỗi giây có người gửi 1 mẫu).' },
} as const

const psiColor = (v: number | null, feature: number) => (v == null ? BRAND.slate : v > feature ? BRAND.danger : v > feature / 2.5 ? BRAND.warning : BRAND.success)

/** Giám sát drift dữ liệu đầu vào: PSI từng đặc trưng so với phân bố dữ liệu huấn luyện. */
export function DriftCard({ cameraId }: { cameraId?: number }) {
  const [hours, setHours] = useState(24)
  const { data, isLoading } = useQuery({
    queryKey: ['mon-drift', cameraId, hours], refetchInterval: 60000,
    queryFn: async () => (await api.get<DriftReport>('/api/monitoring/drift', { params: { camera_id: cameraId, hours } })).data,
  })
  const extra = <Segmented size="small" value={hours} onChange={(v) => setHours(v as number)}
    options={[{ label: '6h', value: 6 }, { label: '24h', value: 24 }, { label: t('7 ngày'), value: 168 }]} />

  if (isLoading || !data) return <Card title={t('Drift dữ liệu đầu vào')} loading extra={extra} />
  if (!data.available) return <Card title={t('Drift dữ liệu đầu vào')} extra={extra}><Empty description={t(data.reason ?? 'Chưa có tham chiếu drift')} /></Card>

  const th = data.thresholds!
  const st = STATUS[data.status ?? 'insufficient']
  const top = (data.features ?? []).filter((f) => f.psi != null).slice(0, 12)
  return (
    <Card title={<span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>{t('Drift dữ liệu đầu vào')}
      <AntTooltip title={t('PSI (Population Stability Index) so sánh phân bố từng đặc trưng của camera với dữ liệu huấn luyện. Cần theo dõi: PSI trung vị > {w} hoặc ≥ {n1} đặc trưng có PSI > {f}. Drift: PSI trung vị > {a} hoặc ≥ {n2} đặc trưng.', { w: th.warn, a: th.alert, f: th.feature, n1: th.warn_features, n2: th.alert_features })}>
        <InfoCircleOutlined style={{ color: 'var(--faint)', fontSize: 13 }} /></AntTooltip></span>} extra={extra}>
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={7}>
          <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start', padding: 14, borderRadius: 12, background: `color-mix(in srgb, ${st.color} 10%, transparent)`,
            border: `1px solid color-mix(in srgb, ${st.color} 30%, transparent)` }}>
            <span style={{ fontSize: 22, color: st.color, lineHeight: 1 }}>{st.icon}</span>
            <div>
              <div style={{ fontWeight: 650, color: st.color }}>{t(st.label)}</div>
              <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 2 }}>{t(st.desc)}</div>
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 12 }}>
            {[
              [t('PSI trung vị'), data.median_psi?.toFixed(3) ?? '-'], [t('PSI lớn nhất'), data.max_psi?.toFixed(3) ?? '-'],
              [t('Đặc trưng lệch'), `${data.n_drifted ?? 0} / ${data.features?.length ?? 0}`], [t('Mẫu đã so'), `${data.n ?? 0}`],
            ].map(([l, v]) => (
              <div key={l} style={{ padding: '10px 12px', borderRadius: 10, border: '1px solid var(--border)' }}>
                <div style={{ fontSize: 11.5, color: 'var(--faint)' }}>{l}</div>
                <div style={{ fontWeight: 650, fontSize: 16, fontVariantNumeric: 'tabular-nums' }}>{v}</div>
              </div>
            ))}
          </div>
          <div style={{ fontSize: 12, color: 'var(--faint)', marginTop: 12, lineHeight: 1.5 }}>
            {t('Tham chiếu')}: <span className="mono">{data.reference?.experiment}</span> - {t('{n} frame huấn luyện', { n: data.reference?.n_frames ?? 0 })}
            <br />{t('Tối thiểu {n} mẫu để đánh giá', { n: th.min_samples })}
          </div>
        </Col>
        <Col xs={24} lg={10}>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--muted)', marginBottom: 6 }}>{t('PSI theo đặc trưng (12 đặc trưng lệch nhất)')}</div>
          {top.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={top} layout="vertical" margin={{ left: 8, right: 16 }}>
                <CartesianGrid {...GRID} horizontal={false} vertical />
                <XAxis type="number" {...AXIS} />
                <YAxis type="category" dataKey="name" width={140} {...AXIS} tick={{ fontSize: 11 }} interval={0} />
                <Tooltip content={<ChartTip valueFormat={(v) => v.toFixed(3)} />} cursor={{ fill: 'var(--surface-3)' }} />
                <ReferenceLine x={th.feature} stroke={BRAND.danger} strokeDasharray="4 4" />
                <Bar dataKey="psi" name="PSI" radius={[0, 4, 4, 0]} maxBarSize={14}>
                  {top.map((f) => <Cell key={f.name} fill={psiColor(f.psi, th.feature)} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : <Empty description={t('Chưa có mẫu đặc trưng')} />}
        </Col>
        <Col xs={24} lg={7}>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--muted)', marginBottom: 6 }}>{t('PSI trung vị theo thời gian')}</div>
          {data.series?.length ? (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={data.series} margin={{ left: -18, right: 6, top: 6 }}>
                <CartesianGrid {...GRID} />
                <XAxis dataKey="ts" tickFormatter={(v) => dayjs(v).format(hours > 24 ? 'DD/MM' : 'HH:mm')} minTickGap={30} {...AXIS} />
                <YAxis {...AXIS} />
                <Tooltip content={<ChartTip labelFormat={(v) => dayjs(v).format('HH:mm DD/MM')} valueFormat={(v) => v.toFixed(3)} />} />
                <ReferenceLine y={th.warn} stroke={BRAND.warning} strokeDasharray="4 4" />
                <ReferenceLine y={th.alert} stroke={BRAND.danger} strokeDasharray="4 4" />
                <Line type="monotone" dataKey="median_psi" name={t('PSI trung vị')} stroke={BRAND.primary} strokeWidth={2} dot={{ r: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('Chưa đủ mẫu theo từng khoảng thời gian')} />}
        </Col>
        <Col span={24}>
          <Table size="small" rowKey="name" pagination={{ pageSize: 8, size: 'small' }} dataSource={data.features} tableLayout="fixed" scroll={{ x: 480 }}
            columns={[
              { title: t('Đặc trưng'), dataIndex: 'name', ellipsis: true, render: (v) => <span className="mono">{v}</span> },
              { title: 'PSI', dataIndex: 'psi', width: 90, align: 'right', sorter: (a: DriftFeature, b: DriftFeature) => (a.psi ?? 0) - (b.psi ?? 0),
                render: (v: number | null) => <b style={{ color: psiColor(v, th.feature) }}>{v?.toFixed(3) ?? '-'}</b> },
              { title: t('PSI tỉ lệ thiếu'), dataIndex: 'nan_psi', width: 120, align: 'right', responsive: ['xl'], render: (v: number | null) => v?.toFixed(3) ?? '-' },
              { title: t('TB huấn luyện'), dataIndex: 'ref_mean', width: 116, align: 'right', responsive: ['md'], render: (v: number | null) => v?.toFixed(3) ?? '-' },
              { title: t('TB hiện tại'), dataIndex: 'cur_mean', width: 106, align: 'right', responsive: ['md'], render: (v: number | null) => v?.toFixed(3) ?? '-' },
              { title: t('Thiếu (huấn luyện / hiện tại)'), key: 'nan', width: 130, align: 'right', responsive: ['lg'], render: (_, r: DriftFeature) => `${(r.ref_nan * 100).toFixed(0)}% / ${(r.cur_nan * 100).toFixed(0)}%` },
            ]} />
        </Col>
      </Row>
    </Card>
  )
}
