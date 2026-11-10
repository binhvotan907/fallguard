import {
  AlertFilled, AlertOutlined, CheckCircleFilled, ClockCircleOutlined, DownloadOutlined, FieldTimeOutlined, RightOutlined, SafetyCertificateOutlined,
  ThunderboltOutlined, VideoCameraOutlined, WarningFilled,
} from '@ant-design/icons'
import { Button, Card, Col, Row, Segmented } from 'antd'
import dayjs from 'dayjs'
import { motion } from 'motion/react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import { useAlerts, useByHour, useCameras, useDaily, useOverview } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { ActivityFeed } from '../components/ActivityFeed'
import { AreaGrad, AXIS, CameraStatus, ChartTip, Delta, Dot, GRID, PageHeader, StatCard, StatusPill } from '../components/common'
import { FadeIn, Shimmer, Stagger, StaggerItem } from '../components/motion'
import { useRealtime } from '../realtime/RealtimeProvider'
import { BRAND } from '../theme'
import { durationShort, fromNow } from '../utils/format'
import { t } from '../i18n'

function greeting() {
  const h = dayjs().hour()
  return h < 11 ? t('Chào buổi sáng') : h < 14 ? t('Chào buổi trưa') : h < 18 ? t('Chào buổi chiều') : t('Chào buổi tối')
}

function KpiSkeleton() {
  return (
    <div className="kpi">
      <Shimmer h={12} w="60%" />
      <Shimmer h={26} w="45%" style={{ marginTop: 6 }} />
      <Shimmer h={10} w="80%" style={{ marginTop: 6 }} />
    </div>
  )
}

export default function DashboardPage() {
  const nav = useNavigate()
  const { user } = useAuth()
  const { state } = useRealtime()
  const [days, setDays] = useState(14)
  const { data: ov } = useOverview()
  const { data: daily = [] } = useDaily(days)
  const { data: d14 = [] } = useDaily(14)
  const { data: byHour = [] } = useByHour(30)
  const { data: cams = [] } = useCameras()
  const { data: open } = useAlerts({ status: ['confirmed', 'acknowledged', 'suspected'], size: 6 })

  const conf = d14.map((d) => d.confirmed)
  const today = conf[conf.length - 1] ?? 0
  const yesterday = conf[conf.length - 2] ?? 0
  const last7 = conf.slice(-7).reduce((a, b) => a + b, 0)
  const prev7 = conf.slice(-14, -7).reduce((a, b) => a + b, 0)
  const reviewed = (ov?.true_falls_7d ?? 0) + (ov?.false_alarms_7d ?? 0)
  const unhandled = open?.items.filter((a) => a.status === 'confirmed').length ?? 0
  const offline = cams.filter((c) => c.enabled && c.status !== 'online').length
  const workerOk = cams.some((c) => c.status === 'online')

  const strip = unhandled
    ? { cls: 'bad', icon: <AlertFilled />, text: t('{n} cú ngã đang chờ người xử lý', { n: unhandled }), btn: t('Xử lý ngay'), to: '/alerts?open=1' }
    : offline
      ? { cls: 'warn', icon: <WarningFilled />, text: t('{n} camera mất kết nối', { n: offline }), btn: t('Kiểm tra camera'), to: '/cameras' }
      : { cls: 'ok', icon: <CheckCircleFilled />, text: t('Tất cả hệ thống hoạt động bình thường'), btn: null, to: '' }

  const exportCsv = async () => {
    const r = await api.get('/api/alerts/export.csv', { responseType: 'blob', params: { since: dayjs().subtract(30, 'day').toISOString() } })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(r.data as Blob)
    a.download = `bao_cao_canh_bao_${dayjs().format('YYYYMMDD')}.csv`
    a.click()
  }

  return (
    <>
      <PageHeader eyebrow={dayjs().format('dddd, DD/MM/YYYY').replace(/^./, (c) => c.toUpperCase())} title={`${greeting()}, ${user?.full_name ?? ''}`}
        subtitle={t('Tổng hợp tình hình giám sát té ngã trên toàn bộ camera.')}
        extra={<>
          <Button icon={<DownloadOutlined />} onClick={() => void exportCsv()}>{t('Xuất báo cáo 30 ngày')}</Button>
          <Button type="primary" icon={<VideoCameraOutlined />} onClick={() => nav('/live')}>{t('Giám sát trực tiếp')}</Button>
        </>} />

      <FadeIn>
        <motion.div layout className={`status-strip ${strip.cls}`}>
          <div className="status-main">
            <motion.span key={strip.cls} className="ico" initial={{ scale: 0.5, rotate: -20 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 500, damping: 20 }}>{strip.icon}</motion.span>
            {strip.text}
          </div>
          <div className="status-components">
            <span><Dot kind="ok" />API</span>
            <span><Dot kind={state === 'open' ? 'ok' : 'err'} live />Realtime</span>
            <span><Dot kind={workerOk ? 'ok' : cams.length ? 'err' : 'off'} live />Worker</span>
            <span><Dot kind={offline ? 'warn' : cams.length ? 'ok' : 'off'} />{t('Camera|cột')} {ov ? `${ov.cameras_online}/${ov.cameras_total}` : ''}</span>
            <span><Dot kind={ov?.model_version ? 'ok' : 'off'} />{t('Mô hình')}</span>
          </div>
          {strip.btn && <Button size="small" type={strip.cls === 'bad' ? 'primary' : 'default'} danger={strip.cls === 'bad'} onClick={() => nav(strip.to)}>{strip.btn}</Button>}
        </motion.div>
      </FadeIn>

      {!ov ? (
        <div className="kpi-grid">{Array.from({ length: 6 }, (_, i) => <KpiSkeleton key={i} />)}</div>
      ) : (
        <Stagger className="kpi-grid">
          <StaggerItem><StatCard tone="danger" danger={!!ov.open_alerts} icon={<AlertOutlined />} label={t('Cảnh báo mở')} value={ov.open_alerts}
            foot={t('chưa hoàn tất xử lý')} onClick={() => nav('/alerts?open=1')} /></StaggerItem>
          <StaggerItem><StatCard tone="warn" icon={<ThunderboltOutlined />} label={t('Té ngã hôm nay')} value={today} spark={conf.slice(-7)}
            foot={<Delta now={today} prev={yesterday} suffix={t('so với hôm qua')} />} /></StaggerItem>
          <StaggerItem><StatCard tone="violet" icon={<FieldTimeOutlined />} label={t('Té ngã 7 ngày')} value={last7} spark={conf}
            foot={<Delta now={last7} prev={prev7} suffix={t('so với tuần trước')} />} /></StaggerItem>
          <StaggerItem><StatCard tone="ok" icon={<SafetyCertificateOutlined />} label={t('Tỉ lệ báo đúng')} value={reviewed ? (ov.true_falls_7d / reviewed) * 100 : '-'}
            suffix={reviewed ? '%' : undefined} foot={t('{n} cảnh báo đã đánh giá', { n: reviewed })} /></StaggerItem>
          <StaggerItem><StatCard tone="brand" icon={<ClockCircleOutlined />} label={t('Phản hồi trung vị')} value={durationShort(ov.median_ack_seconds_7d)}
            foot={t('từ lúc báo tới lúc nhận xử lý')} /></StaggerItem>
          <StaggerItem><StatCard tone="cyan" icon={<VideoCameraOutlined />} label={t('Camera')} value={ov.cameras_online} suffix={`/ ${ov.cameras_total}`}
            foot={offline ? t('{n} camera mất kết nối', { n: offline }) : t('trực tuyến, đang gửi tín hiệu')} onClick={() => nav('/cameras')} /></StaggerItem>
        </Stagger>
      )}

      <Stagger>
        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          <Col xs={24} xl={16}>
            <StaggerItem style={{ height: '100%' }}>
              <Card title={<>{t('Diễn biến cảnh báo')} <span className="card-sub">{t('- theo ngày')}</span></>} style={{ height: '100%' }}
                extra={<Segmented size="small" value={days} onChange={(v) => setDays(v as number)} options={[{ label: t('7N'), value: 7 }, { label: t('14N'), value: 14 }, { label: t('30N'), value: 30 }]} />}>
                <div style={{ marginBottom: 6 }}>
                  <span className="legend-dot"><i style={{ background: BRAND.danger }} />{t('Té ngã đã xác nhận')}</span>
                  <span className="legend-dot"><i style={{ background: BRAND.warning }} />{t('Nghi ngã, tự hủy')}</span>
                </div>
                <ResponsiveContainer width="100%" height={290}>
                  <AreaChart data={daily.map((d) => ({ ...d, label: dayjs(d.day).format('DD/MM') }))} margin={{ left: -20, right: 6, top: 8 }}>
                    <defs><AreaGrad id="gC" color={BRAND.danger} /><AreaGrad id="gX" color={BRAND.warning} /></defs>
                    <CartesianGrid {...GRID} />
                    <XAxis dataKey="label" {...AXIS} minTickGap={16} />
                    <YAxis allowDecimals={false} {...AXIS} />
                    <Tooltip content={<ChartTip />} cursor={{ stroke: 'var(--border-strong)' }} />
                    <Area type="monotone" dataKey="cancelled" name={t('Nghi ngã, tự hủy')} stroke={BRAND.warning} strokeWidth={1.8} fill="url(#gX)" animationDuration={1100} />
                    <Area type="monotone" dataKey="confirmed" name={t('Té ngã')} stroke={BRAND.danger} strokeWidth={2} fill="url(#gC)" animationDuration={1300} />
                  </AreaChart>
                </ResponsiveContainer>
              </Card>
            </StaggerItem>
          </Col>
          <Col xs={24} xl={8}>
            <StaggerItem style={{ height: '100%' }}>
              <Card title={<span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}><Dot kind={state === 'open' ? 'ok' : 'warn'} live />{t('Hoạt động realtime')}</span>}
                extra={<span className="card-sub">{t('qua WebSocket')}</span>} style={{ height: '100%' }} styles={{ body: { paddingTop: 8, paddingBottom: 8 } }}>
                <ActivityFeed limit={7} />
              </Card>
            </StaggerItem>
          </Col>

          <Col xs={24} lg={12} xl={8}>
            <StaggerItem style={{ height: '100%' }}>
              <Card title={<>{t('Cần xử lý')} {!!open?.total && <span className="card-sub">- {open.total}</span>}</>} extra={<a onClick={() => nav('/alerts?open=1')}>{t('Xem tất cả')} <RightOutlined /></a>} style={{ height: '100%' }}>
                {open?.items.length ? open.items.map((a) => (
                  <motion.div key={a.id} layout className="row-item" onClick={() => nav(`/alerts/${a.id}`)}>
                    <div className={`row-icon ${a.status === 'confirmed' ? 'red' : a.status === 'suspected' ? 'orange' : 'blue'}`}><AlertFilled /></div>
                    <div className="row-main">
                      <div className="row-title">{a.camera.name}</div>
                      <div className="row-sub">{a.camera.location ? `${a.camera.location} - ` : ''}{fromNow(a.onset_at)}</div>
                    </div>
                    <StatusPill status={a.status} />
                  </motion.div>
                )) : <div className="empty-soft"><div className="ico"><CheckCircleFilled /></div>{t('Không có cảnh báo nào cần xử lý')}</div>}
              </Card>
            </StaggerItem>
          </Col>
          <Col xs={24} lg={12} xl={8}>
            <StaggerItem style={{ height: '100%' }}>
              <Card title={<>{t('Té ngã theo giờ')} <span className="card-sub">{t('- 30 ngày')}</span></>} style={{ height: '100%' }}>
                <ResponsiveContainer width="100%" height={230}>
                  <BarChart data={byHour} margin={{ left: -24, right: 4, top: 8 }}>
                    <CartesianGrid {...GRID} />
                    <XAxis dataKey="hour" tickFormatter={(h) => `${h}h`} {...AXIS} interval={3} />
                    <YAxis allowDecimals={false} {...AXIS} />
                    <Tooltip content={<ChartTip labelFormat={(h) => `${h}:00 - ${h}:59`} />} cursor={{ fill: 'var(--surface-3)' }} />
                    <Bar dataKey="count" name={t('Số cú ngã')} fill={BRAND.primary} radius={[4, 4, 0, 0]} maxBarSize={16} animationDuration={1000} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>
            </StaggerItem>
          </Col>
          <Col xs={24} xl={8}>
            <StaggerItem style={{ height: '100%' }}>
              <Card title={<>{t('Camera')} <span className="card-sub">- {cams.length}</span></>} extra={<a onClick={() => nav('/cameras')}>{t('Quản lý')} <RightOutlined /></a>} style={{ height: '100%' }}>
                {cams.length ? cams.map((c) => (
                  <div key={c.id} className="row-item" onClick={() => nav('/live')}>
                    <div className={`row-icon ${c.open_alerts ? 'red' : c.status === 'online' ? 'green' : 'gray'}`}><VideoCameraOutlined /></div>
                    <div className="row-main">
                      <div className="row-title">{c.name}</div>
                      <div className="row-sub">{c.location ?? t('Chưa ghi vị trí')}</div>
                    </div>
                    {c.open_alerts > 0 ? <StatusPill status="confirmed" /> : <CameraStatus cam={c} />}
                  </div>
                )) : <div className="empty-soft">{t('Chưa có camera.')} <a onClick={() => nav('/cameras')}>{t('Thêm camera')}</a></div>}
              </Card>
            </StaggerItem>
          </Col>
        </Row>
      </Stagger>
    </>
  )
}
