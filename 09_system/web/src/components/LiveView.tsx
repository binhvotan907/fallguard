import { DisconnectOutlined, LoadingOutlined, PoweroffOutlined, WarningOutlined } from '@ant-design/icons'
import { useEffect, useState } from 'react'
import { authUrl } from '../api/client'
import type { Camera } from '../api/types'
import { t, tMsg } from '../i18n'

/** Ảnh trực tiếp MJPEG từ API (worker chỉ gửi khung hình khi có người xem). */
export function LiveView({ cam }: { cam: Camera }) {
  const [err, setErr] = useState(false)
  const [nonce, setNonce] = useState(0)
  const online = cam.enabled && cam.status === 'online'

  useEffect(() => {
    if (!err) return
    const h = window.setTimeout(() => { setErr(false); setNonce((n) => n + 1) }, 3000)
    return () => window.clearTimeout(h)
  }, [err])

  const [icon, text] = !cam.enabled ? [<PoweroffOutlined />, t('Camera đã tắt')]
    : cam.status === 'error' ? [<WarningOutlined />, tMsg(cam.status_message) || t('Camera gặp lỗi')]
      : cam.status === 'offline' ? [<DisconnectOutlined />, t('Mất kết nối với worker')] : [<LoadingOutlined />, t('Đang nhận hình...')]

  return (
    <div className="live-view" style={{ aspectRatio: '3 / 2' }}>
      {online && !err
        ? <img key={nonce} src={authUrl(`/api/cameras/${cam.id}/live?n=${nonce}`)} alt={cam.name} onError={() => setErr(true)} />
        : <div className="live-placeholder">{icon}<span>{text}</span></div>}
    </div>
  )
}
