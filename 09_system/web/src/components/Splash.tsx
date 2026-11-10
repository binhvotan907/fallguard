import { SafetyCertificateFilled } from '@ant-design/icons'

/** Màn hình chờ có thương hiệu (khi tải phiên đăng nhập / tải trang). */
export function Splash({ full = true }: { full?: boolean }) {
  return (
    <div className={`splash ${full ? 'full' : ''}`}>
      <div className="splash-logo"><SafetyCertificateFilled /></div>
      {full && <div className="splash-name">FallGuard</div>}
      <div className="splash-bar"><span /></div>
    </div>
  )
}
