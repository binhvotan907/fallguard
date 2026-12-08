import { DownloadOutlined, ReloadOutlined, VideoCameraOutlined } from '@ant-design/icons'
import { Button, Card, DatePicker, Select, Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import dayjs, { type Dayjs } from 'dayjs'
import { motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useAlerts, useCameras, type AlertFilter } from '../api/hooks'
import type { Alert } from '../api/types'
import { PageHeader, ProbBar, StatusPill, VerdictTag } from '../components/common'
import { MissedReportButton } from '../components/MissedReport'
import { fmtTime, fromNow, RESOLUTION } from '../utils/format'
import { t } from '../i18n'

type TabKey = 'all' | 'open' | 'resolved' | 'cancelled' | 'false_alarm'
const TABS: { key: TabKey; label: string; f: AlertFilter }[] = [
  { key: 'all', label: 'Tất cả', f: {} },
  { key: 'open', label: 'Cần xử lý', f: { status: ['confirmed', 'acknowledged', 'suspected'] } },
  { key: 'resolved', label: 'Đã xử lý', f: { status: ['resolved'] } },
  { key: 'cancelled', label: 'Tự hủy', f: { status: ['cancelled'] } },
  { key: 'false_alarm', label: 'Báo nhầm', f: { verdict: 'false_alarm', include_cancelled: true } },
]

function useCount(f: AlertFilter) {
  return useAlerts({ ...f, size: 1 }).data?.total
}

export default function AlertsPage() {
  const nav = useNavigate()
  const family = useAuth().can('viewer')   // thành viên gia đình: bỏ mã cảnh báo, độ tin cậy, xuất CSV, tab "Tự hủy"
  const [sp] = useSearchParams()
  const [tab, setTab] = useState<TabKey>(sp.get('open') ? 'open' : 'all')
  const [cameraId, setCameraId] = useState<number | undefined>(sp.get('camera') ? Number(sp.get('camera')) : undefined)
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(20)
  const { data: cams = [] } = useCameras()

  const common = useMemo(() => ({
    camera_id: cameraId, since: range?.[0]?.startOf('day').toISOString(), until: range?.[1]?.endOf('day').toISOString(),
  }), [cameraId, range])
  const filter = useMemo(() => ({ ...common, ...TABS.find((x) => x.key === tab)!.f, page, size }), [common, tab, page, size])
  const { data, isFetching, refetch } = useAlerts(filter)
  const counts: Record<TabKey, number | undefined> = {
    all: useCount({ ...common }), open: useCount({ ...common, ...TABS[1].f }), resolved: useCount({ ...common, ...TABS[2].f }),
    cancelled: useCount({ ...common, ...TABS[3].f }), false_alarm: useCount({ ...common, ...TABS[4].f }),
  }

  const exportCsv = async () => {
    const r = await api.get('/api/alerts/export.csv', { params: { ...filter, page: undefined, size: undefined }, responseType: 'blob', paramsSerializer: { indexes: null } })
    const url = URL.createObjectURL(r.data as Blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `canh_bao_${dayjs().format('YYYYMMDD_HHmm')}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const columns: ColumnsType<Alert> = [
    // điện thoại (< 576 px): một cột gộp camera, trạng thái, thời điểm; các cột chi tiết chỉ hiện từ màn hình sm trở lên
    { title: t('Cảnh báo'), key: 'm', responsive: ['xs'], render: (_, a) => (
      <div className="m-cell">
        <div className="m-row"><b className="cell-ellipsis">{a.camera.name}</b>{!family && <span className="mono" style={{ color: 'var(--faint)' }}>#{a.id}</span>}</div>
        <div className="m-row"><StatusPill status={a.status} /><span className="cell-sub">{dayjs(a.onset_at).format('HH:mm DD/MM')} - {fromNow(a.onset_at)}</span></div>
        {a.verdict && <div><VerdictTag verdict={a.verdict} /></div>}
      </div>) },
    ...(family ? [] : [{ title: t('Mã'), dataIndex: 'id', width: 88, responsive: ['sm' as const], render: (id: number) => <span className="mono" style={{ color: 'var(--faint)' }}>#{id}</span> }]),
    {
      title: t('Camera|cột'), key: 'cam', responsive: ['sm'], render: (_, a) => (
        <div className="cell-cam">
          <span className="ic"><VideoCameraOutlined /></span>
          <div style={{ minWidth: 0 }}><div className="cell-main">{a.camera.name}</div><div className="cell-sub">{a.camera.location ?? '-'}</div></div>
        </div>
      ),
    },
    { title: t('Trạng thái'), dataIndex: 'status', width: 176, responsive: ['sm'], render: (s: Alert['status']) => <StatusPill status={s} /> },
    {
      title: t('Thời điểm'), dataIndex: 'onset_at', width: 150, responsive: ['sm'], render: (v: string) => (
        <Tooltip title={fmtTime(v)}><div><div className="cell-main" style={{ fontWeight: 550 }}>{dayjs(v).format('HH:mm:ss')}</div><div className="cell-sub">{dayjs(v).format('DD/MM')} - {fromNow(v)}</div></div></Tooltip>
      ),
    },
    ...(family ? [] : [{ title: t('Độ tin cậy'), dataIndex: 'probability', width: 140, responsive: ['lg' as const], render: (p: number | null) => <ProbBar p={p} /> }]),
    {
      title: t('Người xử lý'), key: 'by', responsive: ['xl'], ellipsis: true, render: (_, a) => {
        const u = a.resolved_by ?? a.acknowledged_by
        if (u) return <span className="who"><span className="mini-avatar">{u.full_name.split(' ').pop()?.[0]?.toUpperCase()}</span>{u.full_name}</span>
        return <span className="cell-sub">{a.resolution ? RESOLUTION[a.resolution] : '-'}</span>
      },
    },
    { title: t('Đánh giá'), dataIndex: 'verdict', width: 120, responsive: ['md'], render: (v: Alert['verdict']) => <VerdictTag verdict={v} /> },
  ]

  return (
    <>
      <PageHeader eyebrow={t('Sự cố')} title={t('Cảnh báo té ngã')}
        subtitle={family ? t('Các lần phát hiện té ngã ở camera của gia đình. Đánh giá “Té ngã thật” hoặc “Báo nhầm” giúp hệ thống báo chính xác hơn.')
          : t('Lịch sử phát hiện, xử lý và đánh giá. Phản hồi “Té ngã thật / Báo nhầm” được dùng để đo độ chính xác và tái huấn luyện mô hình.')}
        extra={<>
          <Button icon={<ReloadOutlined spin={isFetching} />} onClick={() => void refetch()}>{t('Làm mới')}</Button>
          {!family && <Button icon={<DownloadOutlined />} onClick={() => void exportCsv()}>{t('Xuất CSV')}</Button>}
          <MissedReportButton />
        </>} />
      <Card styles={{ body: { padding: 0 } }}>
        <div className="toolbar" style={{ padding: '14px 16px', marginBottom: 0, borderBottom: '1px solid var(--border)' }}>
          <div className="qtabs">
            {TABS.filter((x) => !(family && x.key === 'cancelled')).map((x) => (
              <button key={x.key} className={`qtab ${tab === x.key ? 'active' : ''}`} onClick={() => { setTab(x.key); setPage(1) }}>
                {tab === x.key && <motion.span layoutId="alerts-tab" className="qtab-bg" transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
                <span>{t(x.label)}{counts[x.key] != null && <span className="cnt">{counts[x.key]}</span>}</span>
              </button>
            ))}
          </div>
          <div className="spacer" />
          <Select allowClear placeholder={t('Mọi camera')} style={{ minWidth: 170 }} value={cameraId}
            onChange={(v) => { setCameraId(v); setPage(1) }} options={cams.map((c) => ({ value: c.id, label: c.name }))} />
          <DatePicker.RangePicker value={range} onChange={(v) => { setRange(v); setPage(1) }} format="DD/MM/YYYY" placeholder={[t('Từ ngày'), t('Đến ngày')]} />
        </div>
        <Table rowKey="id" columns={columns} dataSource={data?.items} loading={isFetching && !data} size="middle"
          rowClassName="clickable-row" onRow={(a) => ({ onClick: () => nav(`/alerts/${a.id}`) })}
          pagination={{ current: page, pageSize: size, total: data?.total, showSizeChanger: true, showTotal: (n) => t('{n} cảnh báo', { n }),
            onChange: (p, s) => { setPage(p); setSize(s) }, style: { padding: '0 16px' } }}
          locale={{ emptyText: <div className="empty-soft"><div className="ico" style={{ background: 'var(--surface-3)', color: 'var(--faint)' }}>✓</div>{t('Không có cảnh báo nào trong mục này')}</div> }}
          tableLayout="fixed" />
      </Card>
    </>
  )
}
