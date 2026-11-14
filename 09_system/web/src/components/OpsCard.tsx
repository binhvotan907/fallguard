import { CheckCircleFilled, CloseCircleFilled, InfoCircleFilled, WarningFilled } from '@ant-design/icons'
import { Badge, Button, Card, Empty, Popconfirm, Segmented, Space, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction, useOps } from '../api/hooks'
import type { OpsEvent } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { t } from '../i18n'
import { fmtShort, fromNow } from '../utils/format'

const SEV = {
  critical: { color: 'var(--danger)', tag: 'error', icon: <CloseCircleFilled />, label: 'Nghiêm trọng' },
  warning: { color: 'var(--warning)', tag: 'warning', icon: <WarningFilled />, label: 'Cảnh báo' },
  info: { color: 'var(--primary)', tag: 'processing', icon: <InfoCircleFilled />, label: 'Thông tin' },
} as const

/** Sự cố vận hành cho quản trị viên: camera mất kết nối, drift kéo dài, MLflow mất kết nối, kết quả tái huấn luyện. */
export function OpsCard() {
  const [mode, setMode] = useState<'open' | 'all'>('open')
  const { data, isLoading } = useOps(mode === 'open')
  const { can } = useAuth()
  const resolve = useAction((id: number) => api.post(`/api/ops/events/${id}/resolve`), { success: t('Đã đóng sự cố'), invalidate: [['ops']] })
  // sự cố "chất lượng giảm sau khi đổi mô hình": quay lại phiên bản chạy trước đó (sự cố tự đóng khi đổi mô hình)
  const rollback = useAction((versionId: number) => api.post(`/api/models/${versionId}/promote`),
    { success: t('Đã quay lại phiên bản trước'), invalidate: [['ops'], ['models']] })
  const open = data?.open
  const nOpen = (open?.critical ?? 0) + (open?.warning ?? 0)

  const title = (
    <Space size={8}>
      {t('Sự cố vận hành')}
      {nOpen > 0 ? <Badge count={nOpen} color={open?.critical ? 'var(--danger)' : 'var(--warning)'} /> : <Tag color="success" icon={<CheckCircleFilled />}>{t('Không có sự cố')}</Tag>}
    </Space>
  )
  const extra = <Segmented size="small" value={mode} onChange={(v) => setMode(v as 'open' | 'all')}
    options={[{ label: t('Đang mở'), value: 'open' }, { label: t('Lịch sử'), value: 'all' }]} />

  return (
    <Card title={title} extra={extra} loading={isLoading}>
      {!data?.items.length ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={mode === 'open' ? t('Hệ thống đang chạy bình thường: camera kết nối đủ, không drift, MLflow kết nối được.') : t('Chưa có sự kiện')} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {data.items.map((e: OpsEvent) => {
            const s = SEV[e.severity] ?? SEV.info
            return (
              <div key={e.id} style={{ display: 'flex', gap: 12, alignItems: 'flex-start', padding: '10px 12px', borderRadius: 10,
                background: 'var(--surface-2)', borderLeft: `4px solid ${e.resolved_at ? 'var(--border)' : s.color}`, opacity: e.resolved_at ? 0.75 : 1 }}>
                <span style={{ color: e.resolved_at ? 'var(--muted)' : s.color, fontSize: 18, lineHeight: '22px' }}>{s.icon}</span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                    <Typography.Text strong>{t(e.title)}</Typography.Text>
                    <Tag color={s.tag} style={{ marginInlineEnd: 0 }}>{t(s.label)}</Tag>
                    {e.resolved_at && <Tag color="success" style={{ marginInlineEnd: 0 }}>{t('Đã đóng')}</Tag>}
                  </div>
                  {e.message && <Typography.Paragraph type="secondary" style={{ margin: '2px 0 0', fontSize: 12.5 }}>{t(e.message)}</Typography.Paragraph>}
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    <Tooltip title={fmtShort(e.at)}>{fromNow(e.at)}</Tooltip>
                    {e.resolved_at && <> - {t('đóng')} {fromNow(e.resolved_at)}{e.resolved_note ? `: ${t(e.resolved_note)}` : ''}</>}
                  </Typography.Text>
                </div>
                {!e.resolved_at && can('admin') && (
                  <Space direction="vertical" size={6} style={{ alignItems: 'flex-end' }}>
                    {e.kind === 'model_degraded' && typeof e.data.prev_version_id === 'number' && (
                      <Popconfirm title={`${t('Quay lại mô hình')} v${e.data.prev_version}?`}
                        description={t('Worker sẽ nạp lại mô hình trong lần kiểm tra cấu hình kế tiếp.')}
                        okText={t('Quay lại')} cancelText={t('Hủy')} onConfirm={() => rollback.mutate(e.data.prev_version_id as number)}>
                        <Button size="small" type="primary" loading={rollback.isPending}>{t('Quay lại')} v{String(e.data.prev_version)}</Button>
                      </Popconfirm>
                    )}
                    <Button size="small" onClick={() => resolve.mutate(e.id)} loading={resolve.isPending && resolve.variables === e.id}>{t('Đóng')}</Button>
                  </Space>
                )}
              </div>
            )
          })}
        </div>
      )}
    </Card>
  )
}
