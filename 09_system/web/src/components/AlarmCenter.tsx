import { AlertFilled, CheckOutlined, EyeOutlined, MutedOutlined, SoundOutlined } from '@ant-design/icons'
import { Button, Modal } from 'antd'
import { useNavigate } from 'react-router-dom'
import { api, authUrl } from '../api/client'
import { useAction } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { useRealtime } from '../realtime/RealtimeProvider'
import { fmtTime, fromNow } from '../utils/format'
import { t } from '../i18n'

/** Popup báo động khi có té ngã đã xác nhận mà chưa ai nhận xử lý. */
export function AlarmCenter() {
  const { alarms, dismiss, muted, setMuted } = useRealtime()
  const nav = useNavigate()
  const a = alarms[0]
  const { can } = useAuth()
  const ack = useAction((id: number) => api.post(`/api/alerts/${id}/acknowledge`), {
    success: t('Đã nhận xử lý cảnh báo'),
    invalidate: [['alerts'], ['overview'], ['family']],
  })
  if (!a) return null
  return (
    <Modal open centered closable={false} maskClosable={false} footer={null} width={540} className="alarm-modal"
      styles={{ mask: { background: 'rgba(76, 5, 25, 0.55)', backdropFilter: 'blur(3px)' } }}>
      <div className="alarm-top">
        <div className="alarm-icon-wrap"><AlertFilled /></div>
        <div style={{ minWidth: 0 }}>
          <div className="alarm-title">{t('Phát hiện té ngã')}</div>
          <div className="alarm-sub">{a.camera.name}{a.camera.location ? ` - ${a.camera.location}` : ''}</div>
        </div>
        {alarms.length > 1 && <span className="chip" style={{ marginLeft: 'auto', background: 'rgba(0,0,0,.25)' }}>+{alarms.length - 1} {t('cảnh báo khác')}</span>}
      </div>
      <div className="alarm-body">
        {a.has_snapshot && <img className="alarm-snap" src={authUrl(`/api/alerts/${a.id}/snapshot`)} alt={t('Hình lúc xác nhận té ngã')} />}
        <div className="alarm-meta">
          <div><div className="l">{t('Xác nhận lúc')}</div><div className="v">{fmtTime(a.confirmed_at).slice(0, 8)}</div></div>
          <div><div className="l">{t('Thời gian trôi qua')}</div><div className="v">{fromNow(a.confirmed_at)}</div></div>
          <div><div className="l">{t('Độ tin cậy')}</div><div className="v">{a.probability != null ? `${(a.probability * 100).toFixed(0)}%` : '-'}</div></div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'space-between' }}>
          <Button icon={muted ? <SoundOutlined /> : <MutedOutlined />} onClick={() => setMuted(!muted)}>{muted ? t('Bật chuông') : t('Tắt chuông')}</Button>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <Button icon={<EyeOutlined />} onClick={() => { dismiss(a.id); nav(`/alerts/${a.id}`) }}>{t('Xem chi tiết')}</Button>
            <Button type="primary" danger icon={<CheckOutlined />} loading={ack.isPending}
              onClick={() => ack.mutate(a.id, { onSuccess: () => { dismiss(a.id); nav(`/alerts/${a.id}`) } })}>
              {can('viewer') ? t('Tôi đang đến') : t('Nhận xử lý')}
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  )
}
