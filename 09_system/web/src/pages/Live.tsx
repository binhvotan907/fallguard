import { AlertFilled, AppstoreOutlined, BorderOutlined, EyeInvisibleOutlined, ExpandOutlined, TableOutlined, TeamOutlined } from '@ant-design/icons'
import { Button, Col, Empty, Modal, Row, Segmented, Tooltip } from 'antd'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useCameras } from '../api/hooks'
import type { Camera } from '../api/types'
import { CameraStatus, PageHeader } from '../components/common'
import { LiveView } from '../components/LiveView'
import { t } from '../i18n'

function Tile({ c, onExpand }: { c: Camera; onExpand: () => void }) {
  const nav = useNavigate()
  const online = c.enabled && c.status === 'online'
  return (
    <div className={`cam-tile ${c.open_alerts ? 'alerting' : ''}`}>
      <div style={{ position: 'relative' }}>
        <LiveView cam={c} />
        <div className="cam-overlay">
          <div style={{ display: 'flex', gap: 6 }}>
            {online && <span className="chip rec">LIVE</span>}
            {c.privacy_mode && <span className="chip"><EyeInvisibleOutlined /> {t('Riêng tư')}</span>}
            {c.open_alerts > 0 && <span className="chip danger"><AlertFilled /> {t('Té ngã')}</span>}
          </div>
          <Tooltip title={t('Phóng to')}><Button size="small" type="text" icon={<ExpandOutlined />} onClick={onExpand} style={{ color: '#e5e7eb', background: 'rgba(10,12,18,.6)' }} /></Tooltip>
        </div>
      </div>
      <div className="cam-bar">
        <div style={{ minWidth: 0 }}>
          <div className="cam-name">{c.name}</div>
          <div className="cam-loc">{c.location ?? t('Chưa ghi vị trí')}{c.viewers > 0 && <> - <TeamOutlined /> {c.viewers}</>}</div>
        </div>
        {c.open_alerts > 0
          ? <Button size="small" type="primary" danger onClick={() => nav(`/alerts?open=1&camera=${c.id}`)}>{t('Xem cảnh báo')}</Button>
          : <CameraStatus cam={c} />}
      </div>
    </div>
  )
}

export default function LivePage() {
  const { data: cams = [], isLoading } = useCameras()
  const [cols, setCols] = useState(2)
  const [focus, setFocus] = useState<Camera | null>(null)
  const nav = useNavigate()
  const enabled = cams.filter((c) => c.enabled)
  const online = enabled.filter((c) => c.status === 'online').length

  return (
    <>
      <PageHeader eyebrow={t('{a}/{b} camera trực tuyến', { a: online, b: enabled.length })} title={t('Giám sát trực tiếp')}
        subtitle={t('Hình ảnh trực tiếp kèm khung xương do mô hình phát hiện. Camera ở chế độ riêng tư chỉ hiển thị khung xương.')}
        extra={<Segmented value={cols} onChange={(v) => setCols(v as number)} options={[
          { value: 1, icon: <BorderOutlined /> }, { value: 2, icon: <AppstoreOutlined /> }, { value: 3, icon: <TableOutlined /> },
        ]} />} />
      {!isLoading && !enabled.length && (
        <Empty description={t('Chưa có camera nào đang bật')}><Button type="primary" onClick={() => nav('/cameras')}>{t('Thêm camera')}</Button></Empty>
      )}
      <Row gutter={[16, 16]}>
        {enabled.map((c) => (
          <Col key={c.id} xs={24} md={cols === 1 ? 24 : 12} xl={24 / cols}>
            <Tile c={c} onExpand={() => setFocus(c)} />
          </Col>
        ))}
      </Row>
      <Modal open={!!focus} onCancel={() => setFocus(null)} footer={null} width="min(1200px, 96vw)" title={focus?.name} destroyOnHidden centered>
        {focus && <div style={{ borderRadius: 8, overflow: 'hidden' }}><LiveView cam={focus} /></div>}
      </Modal>
    </>
  )
}
