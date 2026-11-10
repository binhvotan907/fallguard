import {
  AlertFilled, CheckCircleFilled, ClockCircleOutlined, DisconnectOutlined, ExpandOutlined, EyeInvisibleOutlined, HeartOutlined,
  HistoryOutlined, IdcardOutlined, KeyOutlined, LoadingOutlined, PhoneOutlined, PlusOutlined, TeamOutlined, UserAddOutlined, UserOutlined,
} from '@ant-design/icons'
import { App, Button, Card, Col, Empty, Input, Modal, Row, Skeleton, Space, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import { useAction, useCameras, useFamilyHome } from '../api/hooks'
import type { Camera, FamilyCamera, FamilyState } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { CareProfileModal } from '../components/CareProfileModal'
import { InviteModal } from '../components/InviteModal'
import { LiveView } from '../components/LiveView'
import { PageHeader } from '../components/common'
import { fmtTime, fromNow } from '../utils/format'
import { t } from '../i18n'

const STATE: Record<FamilyState, { label: string; color: string; icon: React.ReactNode }> = {
  normal: { label: 'Bình thường', color: 'success', icon: <CheckCircleFilled /> },
  empty: { label: 'Không có ai trong phòng', color: 'default', icon: <UserOutlined /> },
  idle: { label: 'Đang theo dõi', color: 'processing', icon: <HeartOutlined /> },
  suspected: { label: 'Đang kiểm tra cử động', color: 'warning', icon: <LoadingOutlined /> },
  fallen: { label: 'TÉ NGÃ', color: 'error', icon: <AlertFilled /> },
  offline: { label: 'Mất kết nối', color: 'default', icon: <DisconnectOutlined /> },
}

const age = (y: number | null | undefined) => (y ? new Date().getFullYear() - y : null)

function RedeemBox({ compact }: { compact?: boolean }) {
  const [code, setCode] = useState('')
  const redeem = useAction((c: string) => api.post<{ added: string[] }>('/api/invites/redeem', { code: c }), {
    invalidate: [['family'], ['cameras']], onSuccess: () => setCode(''),
  })
  const { message } = App.useApp()
  return (
    <Space.Compact style={{ width: compact ? 300 : '100%', maxWidth: 360 }}>
      <Input prefix={<KeyOutlined />} placeholder={t('Mã mời, ví dụ ABCD-2345')} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
        onPressEnter={() => code && redeem.mutate(code)} />
      <Button type="primary" loading={redeem.isPending} disabled={!code}
        onClick={() => redeem.mutate(code, { onSuccess: (r) => message.success(t('Đã thêm: {n}', { n: r.data.added.join(', ') || t('(đã có sẵn)') })) })}>
        {t('Thêm camera')}
      </Button>
    </Space.Compact>
  )
}

function FamilyCard({ c, cam, onProfile, onInvite, onLive }: {
  c: FamilyCamera; cam?: Camera; onProfile: () => void; onInvite: () => void; onLive: () => void
}) {
  const nav = useNavigate()
  const ack = useAction((id: number) => api.post(`/api/alerts/${id}/acknowledge`), {
    success: t('Đã báo mọi người: bạn đang đến hỗ trợ'), invalidate: [['family'], ['alerts']],
  })
  const st = STATE[c.state]
  const p = c.profile
  const a = c.open_alert
  return (
    <div className={`family-card ${c.state === 'fallen' ? 'alerting' : ''}`}>
      <div style={{ position: 'relative' }}>
        {cam ? <LiveView cam={cam} /> : <div className="live-view" style={{ aspectRatio: '3 / 2' }} />}
        <div className="cam-overlay">
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <Tag color={st.color} icon={st.icon} style={{ margin: 0, fontWeight: 600 }}>{t(st.label)}</Tag>
            {c.privacy_mode && <span className="chip"><EyeInvisibleOutlined /> {t('Riêng tư')}</span>}
          </div>
          <Tooltip title={t('Phóng to')}><Button size="small" type="text" icon={<ExpandOutlined />} onClick={onLive} style={{ color: '#e5e7eb', background: 'rgba(10,12,18,.6)' }} /></Tooltip>
        </div>
      </div>
      <div className="family-body">
        <div className="family-title">
          <div style={{ minWidth: 0 }}>
            <div className="cam-name">{c.name}</div>
            <div className="cam-loc">{c.location ?? t('Chưa ghi vị trí')}</div>
          </div>
          <span className="cell-sub nowrap">
            {c.state === 'offline'
              ? <>{t('mất kết nối')} {c.last_heartbeat_at ? fromNow(c.last_heartbeat_at) : ''}</>
              : c.state === 'normal' && c.n_people != null ? t('{n} người trong khung hình', { n: c.n_people }) : ''}
          </span>
        </div>

        {a && c.state === 'fallen' && (
          <div className="family-alert">
            <AlertFilled />
            <div style={{ minWidth: 0, flex: 1 }}>
              <b>{t('Phát hiện té ngã lúc {h}', { h: fmtTime(a.onset_at).slice(0, 8) })}</b>
              <div style={{ fontSize: 12.5 }}>{a.acknowledged_by ? t('{n} đang đến hỗ trợ', { n: a.acknowledged_by }) : t('Chưa có ai nhận xử lý')}</div>
            </div>
            {!a.acknowledged_by
              ? <Button type="primary" danger loading={ack.isPending} onClick={() => ack.mutate(a.id)}>{t('Tôi đang đến')}</Button>
              : <Button onClick={() => nav(`/alerts/${a.id}`)}>{t('Xem')}</Button>}
          </div>
        )}

        <div className="family-person" onClick={onProfile} role="button">
          <div className="family-avatar">{p?.person_name ? p.person_name.split(' ').pop()?.[0]?.toUpperCase() : <IdcardOutlined />}</div>
          {p?.person_name ? (
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 600 }}>{p.person_name}{age(p.birth_year) ? <span className="cell-sub"> - {t('{n} tuổi', { n: age(p.birth_year)! })}</span> : null}</div>
              <div className="cell-sub cell-ellipsis">{p.phone ? <><PhoneOutlined /> {p.phone}</> : null}{p.address ? ` - ${p.address}` : ''}</div>
            </div>
          ) : (
            <div className="cell-sub">{t('Thêm hồ sơ người được chăm sóc (tên, điện thoại, địa chỉ) để hiện trên màn hình báo động')}</div>
          )}
        </div>

        <div className="family-facts">
          <span><ClockCircleOutlined /> {t('Lần ngã gần nhất')}: <b>{c.last_fall_at ? fromNow(c.last_fall_at) : t('chưa có')}</b></span>
          <span><HistoryOutlined /> {t('7 ngày qua')}: <b>{t('{n} lần', { n: c.falls_7d })}</b></span>
          {c.members.length > 0 && <Tooltip title={c.members.join(', ')}><span><TeamOutlined /> {t('{n} người theo dõi', { n: c.members.length })}</span></Tooltip>}
        </div>

        <div className="family-actions">
          <Button icon={<ExpandOutlined />} onClick={onLive}>{t('Xem trực tiếp')}</Button>
          <Button icon={<HistoryOutlined />} onClick={() => nav(`/alerts?camera=${c.id}`)}>{t('Lịch sử')}</Button>
          <Button icon={<IdcardOutlined />} onClick={onProfile}>{t('Hồ sơ')}</Button>
          <Button icon={<UserAddOutlined />} onClick={onInvite}>{t('Mời người nhà')}</Button>
        </div>
      </div>
    </div>
  )
}

export default function FamilyHomePage() {
  const nav = useNavigate()
  const { user } = useAuth()
  const { data, isLoading, error } = useFamilyHome()
  const { data: cams = [] } = useCameras()
  const [profileOf, setProfileOf] = useState<FamilyCamera | null>(null)
  const [inviteFor, setInviteFor] = useState<FamilyCamera[] | null>(null)
  const [liveOf, setLiveOf] = useState<FamilyCamera | null>(null)
  const byId = new Map(cams.map((c) => [c.id, c]))
  const list = data?.cameras ?? []
  const falling = list.filter((c) => c.state === 'fallen')
  const first = (user?.full_name ?? '').split(' ').pop()

  return (
    <>
      <PageHeader eyebrow={t('Gia đình')} title={t('Xin chào, {n}', { n: first ?? '' })}
        subtitle={t('Theo dõi người thân qua camera - cảnh báo ngay trên web và điện thoại khi có té ngã.')}
        extra={list.length > 0 && <Space wrap>
          <RedeemBox compact />
          <Button icon={<PlusOutlined />} onClick={() => nav('/cameras')}>{t('Thêm camera')}</Button>
          <Button icon={<UserAddOutlined />} onClick={() => setInviteFor(list)}>{t('Mời người nhà')}</Button>
        </Space>} />

      {falling.length > 0 && (
        <div className="family-banner">
          <AlertFilled style={{ fontSize: 22 }} />
          <div><b>{t('Đang có té ngã cần hỗ trợ')}</b> - {falling.map((c) => c.name).join(', ')}</div>
        </div>
      )}

      {error ? <Card><Empty description={errorMessage(error)} /></Card>
        : isLoading ? <Row gutter={[16, 16]}>{[0, 1].map((i) => <Col key={i} xs={24} lg={12}><Card><Skeleton active /></Card></Col>)}</Row>
        : list.length === 0 ? (
          <Card>
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={<>
              <Typography.Title level={5} style={{ marginBottom: 4 }}>{t('Bạn chưa theo dõi camera nào')}</Typography.Title>
              <Typography.Text type="secondary">{t('Thêm camera trong nhà của bạn, hoặc nhập mã mời người nhà gửi để cùng theo dõi.')}</Typography.Text>
            </>}>
              <Space direction="vertical" align="center">
                <Button type="primary" icon={<PlusOutlined />} onClick={() => nav('/cameras')}>{t('Thêm camera')}</Button>
                <RedeemBox />
              </Space>
            </Empty>
          </Card>
        ) : (
          <Row gutter={[16, 16]}>
            {list.map((c) => (
              <Col key={c.id} xs={24} lg={12} xxl={8}>
                <FamilyCard c={c} cam={byId.get(c.id)} onProfile={() => setProfileOf(c)} onInvite={() => setInviteFor([c])} onLive={() => setLiveOf(c)} />
              </Col>
            ))}
          </Row>
        )}

      {list.length > 0 && (
        <Card size="small" style={{ marginTop: 16 }}>
          <Typography.Text type="secondary" style={{ fontSize: 13 }}>
            <HeartOutlined /> {t('Để không bỏ lỡ cảnh báo: cài app FallGuard trên điện thoại và cho phép thông báo. Khi có té ngã, mọi người nhà nhận chuông báo động; nếu sau 2 phút chưa ai bấm "Tôi đang đến", hệ thống sẽ báo lại.')}
          </Typography.Text>
        </Card>
      )}

      <CareProfileModal cameraId={profileOf?.id ?? null} cameraName={profileOf?.name} onClose={() => setProfileOf(null)} />
      <InviteModal cameras={inviteFor} onClose={() => setInviteFor(null)} />
      <Modal open={!!liveOf} onCancel={() => setLiveOf(null)} footer={null} width={960} title={liveOf?.name} destroyOnHidden>
        {liveOf && byId.get(liveOf.id) && <LiveView cam={byId.get(liveOf.id)!} />}
      </Modal>
    </>
  )
}
