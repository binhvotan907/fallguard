import {
  AlertOutlined, AuditOutlined, BulbOutlined, CloseOutlined, GlobalOutlined, DashboardOutlined, DeploymentUnitOutlined, DesktopOutlined, LineChartOutlined, LogoutOutlined,
  SearchOutlined, SettingOutlined, TeamOutlined, VideoCameraOutlined,
} from '@ant-design/icons'
import { Modal } from 'antd'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAlerts, useCameras } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { useThemeMode } from '../theme'
import { fromNow, STATUS } from '../utils/format'
import { t, useI18n } from '../i18n'

interface Item { group: string; icon: ReactNode; label: string; hint?: string; keywords?: string; run: () => void }

const norm = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').toLowerCase()

/** Bảng lệnh Ctrl+K: chuyển trang, tìm camera / cảnh báo, đổi giao diện. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const nav = useNavigate()
  const { can, logout } = useAuth()
  const { toggle, mode } = useThemeMode()
  const { lang, toggle: toggleLang } = useI18n()
  const { data: cams = [] } = useCameras()
  const { data: alerts } = useAlerts({ size: 8, include_cancelled: false })
  const [q, setQ] = useState('')
  const [active, setActive] = useState(0)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open) {
      setQ('')
      setActive(0)
      window.setTimeout(() => input.current?.focus(), 30)
    }
  }, [open])

  const go = (path: string) => () => nav(path)
  const items = useMemo<Item[]>(() => {
    const pages: Item[] = [
      { group: t('Trang'), icon: <DashboardOutlined />, label: t('Tổng quan'), run: go('/') },
      { group: t('Trang'), icon: <DesktopOutlined />, label: t('Giám sát trực tiếp'), run: go('/live') },
      { group: t('Trang'), icon: <AlertOutlined />, label: t('Cảnh báo'), keywords: 'canh bao te nga', run: go('/alerts') },
      { group: t('Trang'), icon: <AlertOutlined />, label: t('Cảnh báo đang mở'), run: go('/alerts?open=1') },
      { group: t('Trang'), icon: <VideoCameraOutlined />, label: t('Camera'), run: go('/cameras') },
      ...(can('admin') ? [
        { group: t('Trang'), icon: <LineChartOutlined />, label: t('Giám sát mô hình'), keywords: 'monitoring drift', run: go('/monitoring') },
        { group: t('Trang'), icon: <DeploymentUnitOutlined />, label: t('Phiên bản mô hình'), keywords: 'model registry rollback', run: go('/models') },
      ] : []),
      ...(can('admin') ? [
        { group: t('Trang'), icon: <TeamOutlined />, label: t('Người dùng'), run: go('/users') },
        { group: t('Trang'), icon: <AuditOutlined />, label: t('Nhật ký hệ thống'), keywords: 'audit log', run: go('/audit') },
      ] : []),
      { group: t('Trang'), icon: <SettingOutlined />, label: t('Tài khoản'), keywords: 'mat khau thong bao', run: go('/settings') },
    ]
    const camItems: Item[] = cams.map((c) => ({ group: t('Camera'), icon: <VideoCameraOutlined />, label: c.name, hint: c.location ?? undefined, run: go('/live') }))
    const alertItems: Item[] = (alerts?.items ?? []).map((a) => ({
      group: t('Cảnh báo gần đây'), icon: <AlertOutlined />, label: `#${a.id} - ${a.camera.name}`, hint: `${STATUS[a.status].label} - ${fromNow(a.onset_at)}`,
      run: go(`/alerts/${a.id}`),
    }))
    const actions: Item[] = [
      { group: t('Thao tác'), icon: <BulbOutlined />, label: mode === 'dark' ? t('Chuyển giao diện sáng') : t('Chuyển giao diện tối'), keywords: 'theme dark light', run: toggle },
      { group: t('Thao tác'), icon: <GlobalOutlined />, label: lang === 'vi' ? 'Switch to English' : 'Chuyển sang tiếng Việt', keywords: 'ngon ngu language english tieng viet', run: toggleLang },
      { group: t('Thao tác'), icon: <LogoutOutlined />, label: t('Đăng xuất'), run: logout },
    ]
    return [...pages, ...camItems, ...alertItems, ...actions]
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cams, alerts, mode, can, lang])

  const filtered = useMemo(() => {
    const k = norm(q.trim())
    return k ? items.filter((i) => norm(`${i.label} ${i.hint ?? ''} ${i.keywords ?? ''} ${i.group}`).includes(k)) : items
  }, [items, q])

  const run = (i: Item | undefined) => {
    if (!i) return
    onClose()
    i.run()
  }

  let lastGroup = ''
  return (
    <Modal open={open} onCancel={onClose} footer={null} closable={false} width={560} className="cmdk" styles={{ body: { padding: 0 } }} style={{ top: '14vh' }} destroyOnHidden>
      <div className="cmdk-input">
        <SearchOutlined style={{ color: 'var(--faint)', fontSize: 16 }} />
        <input ref={input} value={q} placeholder={t('Tìm trang, camera, cảnh báo...')} onChange={(e) => { setQ(e.target.value); setActive(0) }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, filtered.length - 1)) }
            if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
            if (e.key === 'Enter') run(filtered[active])
          }} />
        <button type="button" className="cmdk-close" onClick={onClose} aria-label={t('Đóng')} title={t('Đóng')}><CloseOutlined /></button>
      </div>
      <div className="cmdk-list">
        {!filtered.length && <div className="empty-soft">{t('Không tìm thấy kết quả cho “')}{q}”</div>}
        {filtered.map((i, idx) => {
          const head = i.group !== lastGroup ? <div className="cmdk-group">{i.group}</div> : null
          lastGroup = i.group
          return (
            <div key={`${i.group}-${i.label}`}>
              {head}
              <div className={`cmdk-item ${idx === active ? 'active' : ''}`} onMouseEnter={() => setActive(idx)} onClick={() => run(i)}>
                {i.icon}<span>{i.label}</span>{i.hint && <span className="hint">{i.hint}</span>}
              </div>
            </div>
          )
        })}
      </div>
      <div className="cmdk-foot"><span><kbd>↑</kbd> <kbd>↓</kbd> {t('di chuyển')}</span><span><kbd>Enter</kbd> {t('mở')}</span><span><kbd>Ctrl</kbd> <kbd>K</kbd> {t('mở / đóng')}</span></div>
    </Modal>
  )
}
