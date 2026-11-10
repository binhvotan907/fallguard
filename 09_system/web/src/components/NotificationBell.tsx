import { AlertFilled, BellOutlined, CheckCircleFilled } from '@ant-design/icons'
import { Badge, Button, Popover, Tooltip } from 'antd'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAlerts, useOverview } from '../api/hooks'
import { fromNow } from '../utils/format'
import { StatusTag } from './common'
import { t } from '../i18n'

/** Chuông thông báo: danh sách cảnh báo gần nhất (cập nhật realtime qua WebSocket). */
export function NotificationBell() {
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const { data: ov } = useOverview()
  const { data } = useAlerts({ size: 8 })
  const go = (path: string) => { setOpen(false); nav(path) }

  const content = (
    <div className="notif">
      <div className="notif-head">
        <span>{t('Thông báo')}</span>
        <Button type="link" size="small" onClick={() => go('/alerts')}>{t('Xem tất cả')}</Button>
      </div>
      <div className="notif-list">
        {data?.items.length ? data.items.map((a) => (
          <div key={a.id} className="row-item" onClick={() => go(`/alerts/${a.id}`)}>
            <div className={`row-icon ${a.status === 'confirmed' ? 'red' : a.status === 'suspected' ? 'orange' : a.status === 'resolved' ? 'green' : 'blue'}`}><AlertFilled /></div>
            <div className="row-main">
              <div className="row-title">{a.status === 'suspected' ? t('Nghi té ngã') : t('Phát hiện té ngã')} - {a.camera.name}</div>
              <div className="row-sub">{a.camera.location ? `${a.camera.location} - ` : ''}{fromNow(a.onset_at)}</div>
            </div>
            <StatusTag status={a.status} />
          </div>
        )) : <div className="empty-soft"><div className="ico"><CheckCircleFilled /></div>{t('Chưa có thông báo nào')}</div>}
      </div>
    </div>
  )

  return (
    <Popover content={content} trigger="click" open={open} onOpenChange={setOpen} placement="bottomRight" arrow={false}>
      <Tooltip title={open ? '' : t('Thông báo')}>
        <Badge count={ov?.open_alerts ?? 0} size="small" offset={[-6, 6]}>
          <Button type="text" className="top-btn" icon={<BellOutlined />} />
        </Badge>
      </Tooltip>
    </Popover>
  )
}
