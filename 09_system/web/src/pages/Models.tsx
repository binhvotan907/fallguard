import { CloudUploadOutlined, ExportOutlined, ExperimentOutlined, RollbackOutlined, SyncOutlined } from '@ant-design/icons'
import { Alert, Badge, Button, Card, Descriptions, Popconfirm, Space, Table, Tag, Tooltip, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { api } from '../api/client'
import { useAction, useMlflow, useModels } from '../api/hooks'
import type { MlflowStatus, ModelVersion } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { PageHeader } from '../components/common'
import { fmtTime, fromNow, METRIC_LABEL } from '../utils/format'
import { t, tMsg } from '../i18n'

const STAGE: Record<string, { label: string; color: string }> = {
  production: { label: 'Production', color: 'green' },
  staging: { label: 'Staging', color: 'gold' },
  archived: { label: 'Lưu trữ', color: 'default' },
}

const mlflowVersionUrl = (s: MlflowStatus, v: number) => `${s.ui_url}/#/models/${encodeURIComponent(s.registered_model)}/versions/${v}`
const mlflowRunUrl = (s: MlflowStatus, exp: string, run: string) => `${s.ui_url}/#/experiments/${exp}/runs/${run}`

function MlflowCard({ s, admin }: { s: MlflowStatus | undefined; admin: boolean }) {
  const sync = useAction(() => api.post('/api/mlflow/sync'), { success: t('Đã đưa vào hàng đợi đồng bộ MLflow'), invalidate: [['mlflow'], ['models']] })
  if (!s) return null
  const state = !s.enabled ? { status: 'default' as const, text: t('Chưa cấu hình') }
    : s.reachable ? { status: 'success' as const, text: t('Đã kết nối') }
    : s.reachable === false ? { status: 'error' as const, text: t('Mất kết nối') } : { status: 'processing' as const, text: t('Đang kết nối') }
  return (
    <Card style={{ marginBottom: 16 }}
      title={<Space><ExperimentOutlined />MLflow <Typography.Text type="secondary" style={{ fontWeight: 400 }}>- Tracking + Model Registry</Typography.Text></Space>}
      extra={s.enabled && <Space>
        {admin && <Button size="small" icon={<SyncOutlined />} loading={sync.isPending} onClick={() => sync.mutate(undefined)}>{t('Đồng bộ ngay')}</Button>}
        {s.ui_url && <Button size="small" type="primary" icon={<ExportOutlined />} href={s.ui_url} target="_blank">{t('Mở MLflow')}</Button>}
      </Space>}>
      {!s.enabled ? (
        <Typography.Paragraph type="secondary" style={{ margin: 0 }}>
          {t('Chạy MLflow server (mlops/mlflow/chay_mlflow.bat hoặc docker compose) rồi đặt FG_MLFLOW_TRACKING_URI=http://localhost:5000 cho API để đồng bộ registry, thí nghiệm và các lần tái huấn luyện.')}
        </Typography.Paragraph>
      ) : (
        <Descriptions size="small" column={{ xs: 1, md: 2, xl: 4 }} items={[
          { key: 'st', label: t('Trạng thái'), children: <Badge status={state.status} text={state.text} /> },
          { key: 'uri', label: 'Tracking URI', children: <span className="mono">{s.tracking_uri}</span> },
          { key: 'rm', label: 'Registered model', children: <span className="mono">{s.registered_model}</span> },
          { key: 'n', label: t('Phiên bản / experiment'), children: `${Object.keys(s.versions).length} / ${s.experiments}` },
          { key: 'sync', label: t('Đồng bộ lần cuối'), children: s.last_sync ? <Tooltip title={fmtTime(s.last_sync)}>{fromNow(s.last_sync)}</Tooltip> : '-' },
          ...(s.error ? [{ key: 'err', label: t('Lỗi'), children: <Typography.Text type="danger" style={{ fontSize: 12 }}>{s.error}</Typography.Text> }] : []),
        ]} />
      )}
      {s.enabled && (
        <Typography.Paragraph type="secondary" style={{ margin: '10px 0 0', fontSize: 12.5 }}>
          {t('Đồng bộ hai chiều: triển khai / quay lại ở đây sẽ đổi alias production trong MLflow; đổi alias production trong MLflow thì hệ thống tự triển khai phiên bản đó.')}
        </Typography.Paragraph>
      )}
    </Card>
  )
}

export default function ModelsPage() {
  const { can } = useAuth()
  const { data = [], isLoading } = useModels()
  const { data: mlf } = useMlflow()
  const prod = data.find((m) => m.stage === 'production')
  const promote = useAction((id: number) => api.post(`/api/models/${id}/promote`), {
    success: t('Đã triển khai - worker sẽ nạp mô hình mới trong vài giây'), invalidate: [['models'], ['overview'], ['cameras'], ['mlflow']],
  })

  const columns: ColumnsType<ModelVersion> = [
    { title: t('Phiên bản'), key: 'v', width: 84, render: (_, m) => <b>v{m.version}</b> },
    { title: t('Thí nghiệm'), key: 'exp', render: (_, m) => <Space direction="vertical" size={0}><span className="mono">{m.experiment}</span><Typography.Text type="secondary" style={{ fontSize: 12 }}>{tMsg(m.description)}</Typography.Text></Space> },
    { title: t('Thuật toán'), dataIndex: 'algorithm', width: 110, responsive: ['md'], render: (a: string) => <Tag>{a.toUpperCase()}</Tag> },
    { title: t('Ngưỡng'), dataIndex: 'threshold', width: 80, responsive: ['lg'] },
    { title: 'PR-AUC', key: 'auc', width: 80, render: (_, m) => m.metrics.val_pr_auc?.toFixed(3) ?? '-' },
    { title: t('Trạng thái'), dataIndex: 'stage', width: 110, render: (s: string) => <Tag color={STAGE[s]?.color}>{STAGE[s] ? t(STAGE[s].label) : s}</Tag> },
    ...(mlf?.enabled ? [{
      title: 'MLflow', key: 'mlflow', width: 190, responsive: ['xl' as const], render: (_: unknown, m: ModelVersion) => {
        const v = mlf.versions[String(m.id)]
        if (!v) return <Typography.Text type="secondary">{t('chưa đồng bộ')}</Typography.Text>
        return (
          <Space size={4} wrap>
            <a href={mlflowVersionUrl(mlf, v.version)} target="_blank" rel="noreferrer"><Tag color="blue" style={{ cursor: 'pointer' }}>{mlf.registered_model} v{v.version}</Tag></a>
            {v.aliases.map((a) => <Tag key={a} color={a === 'production' ? 'green' : 'gold'}>@{a}</Tag>)}
            {v.run_id && v.experiment_id && (
              <Tooltip title={t('Run huấn luyện trong MLflow')}>
                <a href={mlflowRunUrl(mlf, v.experiment_id, v.run_id)} target="_blank" rel="noreferrer"><ExperimentOutlined /></a>
              </Tooltip>)}
          </Space>)
      } }] : []),
    ...(can('admin') ? [{
      title: '', key: 'act', width: 128, render: (_: unknown, m: ModelVersion) => m.stage === 'production' ? null : (
        <Popconfirm title={t('Triển khai v{v}?', { v: m.version })} description={t('Mọi camera sẽ chuyển sang phiên bản này.')} okText={t('Triển khai')} cancelText={t('Hủy')}
          onConfirm={() => promote.mutate(m.id)}>
          <Button size="small" icon={prod && m.version < prod.version ? <RollbackOutlined /> : <CloudUploadOutlined />}>
            {prod && m.version < prod.version ? t('Quay lại') : t('Triển khai')}
          </Button>
        </Popconfirm>) }] : []),
  ]

  return (
    <>
      <PageHeader eyebrow="MLOps - Model registry" title={t('Phiên bản mô hình')} subtitle={t('Model registry: lịch sử mô hình, chỉ số đánh giá, triển khai và quay lại (rollback)')} />
      {prod && (
        <Card style={{ marginBottom: 16 }} title={<Space>{t('Đang chạy')} <Tag color="green">Production</Tag></Space>}>
          <Descriptions column={{ xs: 1, md: 2, xl: 3 }} size="small" items={[
            { key: 'v', label: t('Phiên bản'), children: `${prod.name} v${prod.version}` },
            { key: 'e', label: t('Thí nghiệm'), children: <span className="mono">{prod.experiment}</span> },
            { key: 't', label: t('Triển khai lúc'), children: fmtTime(prod.promoted_at) },
            ...Object.entries(prod.metrics).map(([k, v]) => ({ key: k, label: METRIC_LABEL[k] ?? k, children: k.includes('rate') || k.includes('recall') ? `${(v * 100).toFixed(1)}%` : v.toFixed(3) })),
            { key: 'p', label: t('Hậu xử lý'), children: <span className="mono">{JSON.stringify(prod.params.postprocess ?? {})}</span> },
          ]} />
        </Card>
      )}
      <MlflowCard s={mlf} admin={can('admin')} />
      <Alert type="info" showIcon style={{ marginBottom: 16 }}
        message={t('Chỉ số PR-AUC trên tập VAL MCFD (grouped 5-fold CV); tỉ lệ phát hiện / báo nhầm trên test ngoài (Le2i, UP-Fall, URFD) bằng code demo nhiều người.')} />
      <Card>
        <Table rowKey="id" columns={columns} dataSource={data} loading={isLoading} pagination={false} tableLayout="fixed" scroll={{ x: 920 }}
          expandable={{ expandedRowRender: (m) => (
            <Descriptions size="small" column={1} items={[
              { key: 'path', label: t('Gói mô hình'), children: <span className="mono">{m.package_path}</span> },
              { key: 'params', label: t('Tham số'), children: <span className="mono">{JSON.stringify(m.params)}</span> },
              { key: 'metrics', label: t('Chỉ số'), children: <span className="mono">{JSON.stringify(m.metrics)}</span> },
              { key: 'created', label: t('Đăng ký lúc'), children: fmtTime(m.created_at) },
              ...(m.mlflow_run_id ? [{ key: 'run', label: 'MLflow run', children: <span className="mono">{m.mlflow_run_id}</span> }] : []),
            ]} />) }} />
      </Card>
    </>
  )
}
