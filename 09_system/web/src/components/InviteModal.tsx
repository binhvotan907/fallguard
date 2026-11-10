import { CopyOutlined, StopOutlined, UserAddOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { App, Button, Empty, InputNumber, Modal, QRCode, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { api } from '../api/client'
import { useAction } from '../api/hooks'
import type { Invite } from '../api/types'
import { fmtTime } from '../utils/format'
import { t } from '../i18n'

const STATE: Record<Invite['state'], { label: string; color: string }> = {
  active: { label: 'Còn hiệu lực', color: 'green' },
  expired: { label: 'Hết hạn', color: 'default' },
  used_up: { label: 'Hết lượt', color: 'default' },
  revoked: { label: 'Đã thu hồi', color: 'red' },
}

export const inviteLink = (i: Invite) => i.link ?? `${window.location.origin}${i.link_path}`

/** Mời người nhà theo dõi camera: tạo mã (và QR) để họ tự tạo tài khoản trên web / app. */
export function InviteModal({ cameras, onClose }: { cameras: { id: number; name: string }[] | null; onClose: () => void }) {
  const { message } = App.useApp()
  const ids = cameras?.map((c) => c.id) ?? []
  const [maxUses, setMaxUses] = useState(5)
  const [days, setDays] = useState(7)
  const [created, setCreated] = useState<Invite | null>(null)
  const list = useQuery({ queryKey: ['invites'], enabled: !!cameras, queryFn: async () => (await api.get<Invite[]>('/api/invites')).data })
  const create = useAction(() => api.post<Invite>('/api/invites', { camera_ids: ids, max_uses: maxUses, days }), {
    invalidate: [['invites']], onSuccess: (r) => setCreated((r as { data: Invite }).data),
  })
  const revoke = useAction((id: number) => api.delete(`/api/invites/${id}`), { success: t('Đã thu hồi mã mời'), invalidate: [['invites']] })
  const copy = (s: string) => { void navigator.clipboard?.writeText(s); message.success(t('Đã sao chép')) }
  const mine = (list.data ?? []).filter((i) => i.cameras.some((c) => ids.includes(c.id)))
  const close = () => { setCreated(null); onClose() }

  return (
    <Modal open={!!cameras} onCancel={close} footer={null} width={560} destroyOnHidden
      title={<><UserAddOutlined /> {t('Mời người nhà theo dõi')}</>}>
      <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
        {t('Người được mời mở web hoặc app FallGuard, chọn "Tạo tài khoản bằng mã mời" và nhập mã (hoặc quét QR). Họ sẽ thấy camera và nhận cảnh báo té ngã ngay.')}
      </Typography.Paragraph>
      <div style={{ marginBottom: 12 }}>
        {t('Camera')}: {cameras?.map((c) => <Tag key={c.id} color="blue">{c.name}</Tag>)}
      </div>
      {created ? (
        <div className="invite-box">
          <QRCode value={inviteLink(created)} size={148} bordered={false} />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>{t('Mã mời')}</div>
            <div className="invite-code">{created.code}</div>
            <div style={{ fontSize: 12.5, color: 'var(--muted)', marginBottom: 8 }}>
              {t('Dùng được {n} lần, hết hạn {d}', { n: created.max_uses, d: fmtTime(created.expires_at).slice(9) || fmtTime(created.expires_at) })}
            </div>
            <Space wrap>
              <Button icon={<CopyOutlined />} onClick={() => copy(created.code)}>{t('Sao chép mã')}</Button>
              <Button icon={<CopyOutlined />} onClick={() => copy(inviteLink(created))}>{t('Sao chép link')}</Button>
            </Space>
          </div>
        </div>
      ) : (
        <Space wrap align="center" style={{ marginBottom: 8 }}>
          {t('Số người dùng được')} <InputNumber min={1} max={50} value={maxUses} onChange={(v) => setMaxUses(v ?? 5)} style={{ width: 70 }} />
          {t('Hiệu lực (ngày)')} <InputNumber min={1} max={90} value={days} onChange={(v) => setDays(v ?? 7)} style={{ width: 70 }} />
          <Button type="primary" icon={<UserAddOutlined />} loading={create.isPending} onClick={() => create.mutate(undefined)}>{t('Tạo mã mời')}</Button>
        </Space>
      )}
      <Typography.Title level={5} style={{ marginTop: 20 }}>{t('Mã đã tạo')}</Typography.Title>
      {mine.length === 0 ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('Chưa có mã mời nào')} /> : (
        <div className="invite-list">
          {mine.map((i) => (
            <div key={i.id} className="invite-row">
              <span className="mono" style={{ fontWeight: 600 }}>{i.code}</span>
              <Tag color={STATE[i.state].color}>{t(STATE[i.state].label)}</Tag>
              <span style={{ color: 'var(--muted)', fontSize: 12.5 }}>{t('{u}/{m} lượt', { u: i.uses, m: i.max_uses })}</span>
              <span style={{ marginLeft: 'auto' }}>
                {i.state === 'active' && <>
                  <Button size="small" type="text" icon={<CopyOutlined />} onClick={() => copy(inviteLink(i))} />
                  <Button size="small" type="text" danger icon={<StopOutlined />} onClick={() => revoke.mutate(i.id)}>{t('Thu hồi')}</Button>
                </>}
              </span>
            </div>
          ))}
        </div>
      )}
    </Modal>
  )
}
