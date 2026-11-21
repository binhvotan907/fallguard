import {
  CheckCircleFilled, CloseCircleFilled, CloudServerOutlined, CloudUploadOutlined, DownloadOutlined, ExperimentOutlined,
  EyeInvisibleOutlined, FileSearchOutlined, LikeOutlined, RocketOutlined, SafetyCertificateOutlined, StopOutlined, SyncOutlined,
} from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Descriptions, Drawer, Empty, Popconfirm, Progress, Radio, Space, Table, Tag, Tooltip, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useState } from 'react'
import { api, authUrl } from '../api/client'
import { useAction, useMlflow } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { PageHeader, StatCard } from '../components/common'
import { FadeIn } from '../components/motion'
import { t } from '../i18n'
import { duration, fmtTime, fromNow } from '../utils/format'

interface Counts { total: number; true_fall: number; false_alarm: number; missed: number }
interface Summary {
  all: Counts; since_last_job: Counts; without_clip: number; min_feedback: number; enabled: boolean; kernel: string
  holdout_exclude: string; active_job: number | null
  auto: { enabled: boolean; min_hard: number; cooldown_hours: number; hard_since_last: number; drift_trigger?: boolean; drift_min_hard?: number; drift_active?: boolean }
}
interface Check { name: string; old: number; new: number; ok: boolean; old_detail?: string; new_detail?: string }
interface Gate { passed: boolean; reasons: string[]; checks: Check[] }
interface Job {
  id: number; status: string; created_at: string; started_at: string | null; finished_at: string | null; n_feedback: number
  external_ref: string | null; base_version: { id: number; version: number; experiment: string } | null
  candidate_version: { id: number; version: number; stage: string } | null; gate: Gate | null
  export: { n: number; fall: number; adl: number; missed: number } | null; policy?: string; log?: string; report?: Record<string, unknown>
  mlflow?: { run_id: string; experiment_id: string; model_version: number | null } | null
}

const ACTIVE = ['pending', 'exporting', 'uploading', 'running']
const POLICY: Record<string, { label: string; desc: string }> = {
  hard: { label: 'Mẫu khó', desc: 'Báo nhầm + bỏ sót: thông tin mới cho mô hình, không làm lệch tỉ lệ mẫu' },
  all: { label: 'Tất cả', desc: 'Thêm cả cảnh báo đúng (mô hình đã bắt được, nhãn khoảng ngã ước lượng quanh mốc cảnh báo)' },
}
const STATUS: Record<string, { label: string; color: string; icon?: React.ReactNode }> = {
  pending: { label: 'Chờ', color: 'default', icon: <SyncOutlined spin /> },
  exporting: { label: 'Xuất dữ liệu', color: 'processing', icon: <SyncOutlined spin /> },
  uploading: { label: 'Tải lên Kaggle', color: 'processing', icon: <SyncOutlined spin /> },
  running: { label: 'Đang huấn luyện', color: 'processing', icon: <SyncOutlined spin /> },
  passed: { label: 'Qua cổng chất lượng', color: 'success', icon: <CheckCircleFilled /> },
  rejected: { label: 'Không qua cổng', color: 'warning', icon: <StopOutlined /> },
  failed: { label: 'Lỗi', color: 'error', icon: <CloseCircleFilled /> },
  promoted: { label: 'Đã triển khai', color: 'green', icon: <RocketOutlined /> },
}
const CHECK: Record<string, string> = {
  val_pr_auc: 'VAL PR-AUC (MCFD + Le2i)',
  holdout_recall: 'Tập giữ riêng: phát hiện ngã',
  holdout_false_alarms: 'Tập giữ riêng: video sinh hoạt bị báo nhầm',
}
// nhãn ngắn cho bảng lịch sử (cột hẹp); nhãn đầy đủ hiện khi rê chuột và trong khung Chi tiết
const CHECK_SHORT: Record<string, string> = {
  val_pr_auc: 'PR-AUC (VAL)',
  holdout_recall: 'Bắt được ngã',
  holdout_false_alarms: 'Báo nhầm',
}
const STEPS = [
  { icon: <LikeOutlined />, title: 'Phản hồi', desc: 'Người dùng bấm Té ngã thật / Báo nhầm / Báo bỏ sót' },
  { icon: <FileSearchOutlined />, title: 'Xuất dữ liệu', desc: 'Clip keypoint + nhãn, gói mô hình đang chạy' },
  { icon: <CloudUploadOutlined />, title: 'Kaggle', desc: 'Dataset có phiên bản, kernel kltn-10-retrain' },
  { icon: <ExperimentOutlined />, title: 'Huấn luyện', desc: 'CV 5 fold + mô hình cuối, phản hồi chỉ vào tập train' },
  { icon: <SafetyCertificateOutlined />, title: 'Cổng chất lượng', desc: 'So với mô hình đang chạy trên cùng dữ liệu đánh giá' },
  { icon: <RocketOutlined />, title: 'Triển khai', desc: 'Quản trị viên duyệt, worker tự nạp mô hình mới' },
]

function stepOf(s?: string) {
  return s === 'exporting' ? 1 : s === 'uploading' ? 2 : s === 'running' ? 3 : s === 'passed' || s === 'rejected' ? 4 : s === 'promoted' ? 5 : 0
}

const fmtCheck = (c: Check, v: number, d?: string) => d ?? (c.name === 'val_pr_auc' ? v.toFixed(3) : c.name === 'holdout_recall' ? `${(v * 100).toFixed(1)}%` : String(v))

function GateView({ gate, compact }: { gate: Gate; compact?: boolean }) {
  return (
    <div className={`gate${compact ? ' compact' : ''}`}>
      {gate.checks.map((c) => (
        <div key={c.name} className={`gate-row ${c.ok ? 'ok' : 'bad'}`}>
          <span className="gate-label">{c.ok ? <CheckCircleFilled /> : <CloseCircleFilled />}{compact
            ? <Tooltip title={t(CHECK[c.name] ?? c.name)}><span className="gate-name">{t(CHECK_SHORT[c.name] ?? c.name)}</span></Tooltip>
            : <span className="gate-name">{t(CHECK[c.name] ?? c.name)}</span>}</span>
          <span className="gate-val">
            <span className="mono">{fmtCheck(c, c.old, c.old_detail)}</span>
            <span className="gate-arrow">→</span>
            <b className="mono">{fmtCheck(c, c.new, c.new_detail)}</b>
          </span>
        </div>
      ))}
      {gate.reasons.length > 0 && <Typography.Text type="warning" style={{ fontSize: 12.5 }}>{gate.reasons.join('; ')}</Typography.Text>}
    </div>
  )
}

export default function RetrainPage() {
  const { can } = useAuth()
  const [detail, setDetail] = useState<number | null>(null)
  const [policy, setPolicy] = useState<'hard' | 'all'>('hard')
  const mlf = useMlflow().data
  const summary = useQuery({ queryKey: ['retrain', 'summary'], queryFn: async () => (await api.get<Summary>('/api/retrain/summary')).data, refetchInterval: 15000 })
  const active = summary.data?.active_job != null
  const jobs = useQuery({ queryKey: ['retrain', 'jobs'], queryFn: async () => (await api.get<Job[]>('/api/retrain/jobs')).data, refetchInterval: active ? 4000 : 30000 })
  const job = useQuery({ queryKey: ['retrain', 'job', detail], enabled: detail != null, refetchInterval: active ? 4000 : false,
    queryFn: async () => (await api.get<Job>(`/api/retrain/jobs/${detail}`)).data })
  const start = useAction((p: string) => api.post('/api/retrain/jobs', { policy: p }), { success: t('Đã bắt đầu tái huấn luyện'), invalidate: [['retrain']] })
  const promote = useAction((v: { id: number; force: boolean }) => api.post(`/api/retrain/jobs/${v.id}/promote`, { force: v.force }), {
    success: t('Đã triển khai - worker sẽ nạp mô hình mới trong vài giây'), invalidate: [['retrain'], ['models'], ['overview']],
  })

  const s = summary.data
  const latest = jobs.data?.[0]
  const cur = stepOf(latest?.status)
  const enough = (s?.since_last_job.total ?? 0) >= (s?.min_feedback ?? 20)

  const columns: ColumnsType<Job> = [
    { title: 'Job', key: 'id', width: 64, render: (_, j) => <b>#{j.id}</b> },
    { title: t('Trạng thái'), key: 'st', width: 176, render: (_, j) => <Tag color={STATUS[j.status]?.color} icon={STATUS[j.status]?.icon}>{t(STATUS[j.status]?.label ?? j.status)}</Tag> },
    { title: t('Chính sách'), key: 'pol', width: 104, responsive: ['xxl'], render: (_, j) => <Tag>{t(POLICY[j.policy ?? 'all']?.label ?? j.policy ?? '')}</Tag> },
    { title: t('Phản hồi'), key: 'fb', width: 112, responsive: ['md'], render: (_, j) => j.export
      ? <Tooltip title={t('{f} té ngã thật - {a} báo nhầm - {m} bỏ sót', { f: j.export.fall - j.export.missed, a: j.export.adl, m: j.export.missed })}>
          <span>{j.export.n} clip <Typography.Text type="secondary">({j.export.fall}/{j.export.adl})</Typography.Text></span></Tooltip>
      : '-' },
    { title: t('Cổng chất lượng'), key: 'gate', render: (_, j) => j.gate ? <GateView gate={j.gate} compact /> : <Typography.Text type="secondary">-</Typography.Text> },
    { title: t('Bắt đầu'), key: 't', width: 140, responsive: ['xl'], render: (_, j) => (
      <Tooltip title={fmtTime(j.created_at)}><div>
        <div>{fromNow(j.created_at)}</div>
        {j.finished_at && <div className="cell-sub">{t('chạy {d}', { d: duration((Date.parse(j.finished_at) - Date.parse(j.created_at)) / 1000) })}</div>}
      </div></Tooltip>) },
    { title: '', key: 'act', width: 220, render: (_, j) => (
      <Space>
        <Button size="small" onClick={() => setDetail(j.id)}>{t('Chi tiết')}</Button>
        {can('admin') && j.status === 'passed' && (
          <Popconfirm title={t('Triển khai mô hình v{v}?', { v: j.candidate_version?.version ?? '' })} okText={t('Triển khai')} cancelText={t('Hủy')}
            onConfirm={() => promote.mutate({ id: j.id, force: false })}>
            <Button size="small" type="primary" icon={<RocketOutlined />}>{t('Triển khai')}</Button>
          </Popconfirm>)}
        {can('admin') && j.status === 'rejected' && (
          <Popconfirm title={t('Mô hình không qua cổng chất lượng')} description={t('Vẫn triển khai? Hành động này được ghi vào nhật ký.')}
            okText={t('Vẫn triển khai')} okButtonProps={{ danger: true }} cancelText={t('Hủy')} onConfirm={() => promote.mutate({ id: j.id, force: true })}>
            <Button size="small" danger>{t('Bỏ qua cổng')}</Button>
          </Popconfirm>)}
      </Space>) },
  ]

  return (
    <>
      <PageHeader eyebrow="MLOps - Continuous training" title={t('Tái huấn luyện')}
        subtitle={t('Dùng phản hồi của người dùng để huấn luyện lại mô hình trên Kaggle, chỉ triển khai khi mô hình mới không kém mô hình đang chạy.')}
        extra={can('admin') && <>
          <Button icon={<DownloadOutlined />} href={authUrl(`/api/retrain/export.zip?policy=${policy}`)}>{t('Tải dữ liệu phản hồi')}</Button>
          <Popconfirm title={t('Bắt đầu tái huấn luyện?')} description={
            <div style={{ maxWidth: 360 }}>
              <Typography.Paragraph type="secondary" style={{ fontSize: 12.5 }}>{t('Dữ liệu phản hồi và gói mô hình đang chạy sẽ được tải lên Kaggle (dataset riêng tư), kernel chạy trên GPU.')}</Typography.Paragraph>
              <Radio.Group value={policy} onChange={(e) => setPolicy(e.target.value)} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {Object.entries(POLICY).map(([k, v]) => (
                  <Radio key={k} value={k}><b>{t(v.label)}</b><div style={{ fontSize: 12, color: 'var(--muted)' }}>{t(v.desc)}</div></Radio>
                ))}
              </Radio.Group>
            </div>}
            okText={t('Bắt đầu')} cancelText={t('Hủy')} onConfirm={() => start.mutate(policy)} disabled={active || !s?.enabled}>
            <Button type="primary" icon={<CloudServerOutlined />} loading={start.isPending || active} disabled={!s?.enabled}>
              {active ? t('Đang chạy job #{id}', { id: s?.active_job ?? '' }) : t('Tái huấn luyện')}
            </Button>
          </Popconfirm>
        </>} />

      <div className="kpi-grid kpi-4" style={{ marginBottom: 16 }}>
        <StatCard icon={<LikeOutlined />} label={t('Phản hồi dùng được')} value={s?.all.total} tone="brand"
          foot={t('{n} phản hồi mới từ lần huấn luyện trước', { n: s?.since_last_job.total ?? 0 })} />
        <StatCard icon={<CheckCircleFilled />} label={t('Té ngã thật')} value={s?.all.true_fall} tone="ok" foot={t('cảnh báo đúng, có clip keypoint')} />
        <StatCard icon={<StopOutlined />} label={t('Báo nhầm')} value={s?.all.false_alarm} tone="warn" foot={t('mẫu âm khó cho mô hình')} />
        <StatCard icon={<EyeInvisibleOutlined />} label={t('Báo bỏ sót')} value={s?.all.missed} tone="danger" foot={t('cú ngã hệ thống không cảnh báo')} />
      </div>

      <FadeIn>
        <Card style={{ marginBottom: 16 }} title={t('Quy trình')} extra={latest && <Tag color={STATUS[latest.status]?.color}>Job #{latest.id} - {t(STATUS[latest.status]?.label ?? latest.status)}</Tag>}>
          <div className="pipeline">
            {STEPS.map((st, i) => {
              const state = !latest ? 'todo' : i < cur ? 'done' : i === cur ? (ACTIVE.includes(latest.status) ? 'current' : latest.status === 'failed' ? 'bad' : latest.status === 'rejected' && i === 4 ? 'bad' : 'done') : 'todo'
              return (
                <div key={st.title} className={`pipe-step ${state}`}>
                  <div className="pipe-icon">{st.icon}</div>
                  <div className="pipe-title">{t(st.title)}</div>
                  <div className="pipe-desc">{t(st.desc)}</div>
                </div>
              )
            })}
          </div>
          {!enough && s && (
            <Alert type="info" showIcon style={{ marginTop: 16 }}
              message={t('Nên có ít nhất {n} phản hồi mới trước khi tái huấn luyện (hiện có {k}).', { n: s.min_feedback, k: s.since_last_job.total })} />
          )}
          {s?.auto && (
            <div style={{ marginTop: 12, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <Tag color={s.auto.enabled ? 'processing' : 'default'} icon={<SyncOutlined spin={false} />}>
                {s.auto.enabled ? t('Tự động tái huấn luyện: bật') : t('Tự động tái huấn luyện: tắt')}
              </Tag>
              <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>
                {s.auto.enabled
                  ? t('Tự bắt đầu job (mẫu khó) khi có ≥ {n} báo nhầm + bỏ sót mới (hiện {k}), cách nhau ít nhất {h} giờ; mô hình mới vẫn phải qua cổng chất lượng và chờ duyệt.', { n: s.auto.min_hard, k: s.auto.hard_since_last, h: s.auto.cooldown_hours })
                  : t('Bật bằng FG_RETRAIN_AUTO=true: hệ thống tự bắt đầu job khi có ≥ {n} mẫu khó mới (hiện {k}).', { n: s.auto.min_hard, k: s.auto.hard_since_last })}
              </Typography.Text>
              {s.auto.drift_trigger && (
                <>
                  <Tag color={s.auto.drift_active ? 'error' : 'default'}>{s.auto.drift_active ? t('Đang có drift') : t('Không drift')}</Tag>
                  <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>
                    {t('Khi drift kéo dài, chỉ cần ≥ {n} mẫu khó mới để bắt đầu sớm; drift mà chưa có phản hồi thì chỉ báo quản trị viên (không có nhãn mới để học).', { n: s.auto.drift_min_hard ?? 5 })}
                  </Typography.Text>
                </>
              )}
            </div>
          )}
          {s && s.without_clip > 0 && (
            <Typography.Paragraph type="secondary" style={{ margin: '12px 0 0', fontSize: 12.5 }}>
              {t('{n} phản hồi chưa có clip keypoint (không dùng được để huấn luyện).', { n: s.without_clip })}
            </Typography.Paragraph>
          )}
        </Card>
      </FadeIn>

      <Card title={t('Lịch sử tái huấn luyện')}>
        <Table rowKey="id" columns={columns} dataSource={jobs.data ?? []} loading={jobs.isLoading} pagination={false} tableLayout="fixed" scroll={{ x: 840 }}
          locale={{ emptyText: <Empty description={t('Chưa có lần tái huấn luyện nào')} /> }} />
      </Card>

      <Drawer open={detail != null} onClose={() => setDetail(null)} width={Math.min(720, window.innerWidth)} title={`Job #${detail ?? ''}`} destroyOnHidden>
        {job.data && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Descriptions size="small" column={1} bordered items={[
              { key: 'st', label: t('Trạng thái'), children: <Tag color={STATUS[job.data.status]?.color} icon={STATUS[job.data.status]?.icon}>{t(STATUS[job.data.status]?.label ?? job.data.status)}</Tag> },
              { key: 'base', label: t('Mô hình gốc'), children: job.data.base_version ? `v${job.data.base_version.version} - ${job.data.base_version.experiment}` : '-' },
              { key: 'cand', label: t('Mô hình ứng viên'), children: job.data.candidate_version ? `v${job.data.candidate_version.version} (${job.data.candidate_version.stage})` : '-' },
              { key: 'k', label: 'Kaggle', children: job.data.external_ref
                ? <a href={`https://www.kaggle.com/code/${job.data.external_ref}`} target="_blank" rel="noreferrer" className="mono">{job.data.external_ref}</a> : '-' },
              ...(job.data.mlflow && mlf?.ui_url ? [{ key: 'mlf', label: 'MLflow', children: (
                <Space wrap>
                  <a href={`${mlf.ui_url}/#/experiments/${job.data.mlflow.experiment_id}/runs/${job.data.mlflow.run_id}`} target="_blank" rel="noreferrer">{t('Run tái huấn luyện')}</a>
                  {job.data.mlflow.model_version != null && (
                    <a href={`${mlf.ui_url}/#/models/${encodeURIComponent(mlf.registered_model)}/versions/${job.data.mlflow.model_version}`} target="_blank" rel="noreferrer">
                      <Tag color="blue">{mlf.registered_model} v{job.data.mlflow.model_version}</Tag></a>)}
                </Space>) }] : []),
              { key: 'pol', label: t('Chính sách'), children: t(POLICY[job.data.policy ?? 'all']?.desc ?? '') },
              { key: 'fb', label: t('Dữ liệu phản hồi'), children: job.data.export ? t('{n} clip: {f} té ngã ({m} bỏ sót), {a} sinh hoạt', { n: job.data.export.n, f: job.data.export.fall, m: job.data.export.missed, a: job.data.export.adl }) : '-' },
              { key: 'h', label: t('Tập giữ riêng'), children: t('Le2i, URFD và UP-Fall trừ người {s} (đã dùng làm luồng phản hồi)', { s: s?.holdout_exclude ?? '' }) },
              { key: 't', label: t('Thời gian'), children: `${fmtTime(job.data.created_at)}${job.data.finished_at ? ` → ${fmtTime(job.data.finished_at)}` : ''}` },
            ]} />
            {ACTIVE.includes(job.data.status) && <Progress percent={Math.round((stepOf(job.data.status) / 4) * 100)} status="active" showInfo={false} />}
            {job.data.gate && <Card size="small" title={t('Cổng chất lượng')}><GateView gate={job.data.gate} /></Card>}
            <Card size="small" title={t('Nhật ký')}>
              <pre className="mono job-log">{job.data.log || '-'}</pre>
            </Card>
          </Space>
        )}
      </Drawer>
    </>
  )
}
