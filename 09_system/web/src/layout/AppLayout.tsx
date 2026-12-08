import {
  HomeOutlined,
  AlertOutlined, AuditOutlined, DashboardOutlined, DeploymentUnitOutlined, ExperimentOutlined, PlaySquareOutlined, DesktopOutlined, LineChartOutlined, LogoutOutlined, MenuFoldOutlined,
  GlobalOutlined, MenuOutlined, MenuUnfoldOutlined, MoonOutlined, QuestionCircleOutlined, SafetyCertificateFilled, SearchOutlined, SettingOutlined, SunOutlined,
  TeamOutlined, VideoCameraOutlined,
} from '@ant-design/icons'
import { useIsFetching } from '@tanstack/react-query'
import { Avatar, Button, Drawer, Dropdown, Grid, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useOverview } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { AlarmCenter } from '../components/AlarmCenter'
import { CommandPalette } from '../components/CommandPalette'
import { Dot } from '../components/common'
import { EASE } from '../components/motion'
import { LangSwitch } from '../components/LangSwitch'
import { NotificationBell } from '../components/NotificationBell'
import { useRealtime } from '../realtime/RealtimeProvider'
import { useThemeMode } from '../theme'
import { ROLE } from '../utils/format'
import { t, useI18n } from '../i18n'

const COLLAPSE_KEY = 'fallguard.sider.collapsed'
export const APP_VERSION = '1.0.0'

interface NavItem { path: string; icon: ReactNode; label: string; badge?: number }
interface NavGroup { title: string; items: NavItem[] }

const TITLES: Record<string, [string, string]> = {
  '/': ['Giám sát', 'Tổng quan'], '/live': ['Giám sát', 'Giám sát trực tiếp'], '/alerts': ['Giám sát', 'Cảnh báo'], '/cameras': ['Giám sát', 'Camera'],
  '/monitoring': ['MLOps', 'Giám sát mô hình'], '/models': ['MLOps', 'Phiên bản mô hình'], '/retrain': ['MLOps', 'Tái huấn luyện'], '/video-tests': ['MLOps', 'Kiểm thử video'], '/users': ['Quản trị', 'Thành viên gia đình'],
  '/audit': ['Quản trị', 'Nhật ký hệ thống'], '/settings': ['Cá nhân', 'Tài khoản'], '/family': ['Giám sát', 'Người nhà'],
}

function readCollapsed() {
  try { return localStorage.getItem(COLLAPSE_KEY) === '1' } catch { return false }
}

/** Thanh tiến trình mảnh trên cùng khi đang tải dữ liệu. */
function TopProgress() {
  const fetching = useIsFetching()
  return (
    <AnimatePresence>
      {fetching > 0 && (
        <motion.div className="top-progress" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { delay: 0.2 } }}>
          <span />
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function Nav({ groups, selected, collapsed, onGo, layoutId }: { groups: NavGroup[]; selected: string; collapsed: boolean; onGo: (p: string) => void; layoutId: string }) {
  return (
    <nav className="nav">
      {groups.map((g) => (
        <div key={g.title} className="nav-group">
          {collapsed ? <div className="nav-sep" /> : <div className="nav-title">{g.title}</div>}
          {g.items.map((it) => {
            const active = selected === it.path
            const btn = (
              <button key={it.path} className={`nav-item ${active ? 'active' : ''}`} onClick={() => onGo(it.path)}>
                {active && <motion.span layoutId={layoutId} className="nav-active" transition={{ type: 'spring', stiffness: 520, damping: 40 }} />}
                <span className="nav-icon">{it.icon}</span>
                {!collapsed && <span className="nav-label">{it.label}</span>}
                {!!it.badge && (collapsed ? <span className="nav-dot" /> : (
                  <motion.span className="nav-badge" key={it.badge} initial={{ scale: 0.4 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 600, damping: 18 }}>{it.badge}</motion.span>
                ))}
              </button>
            )
            return collapsed ? <Tooltip key={it.path} title={it.label} placement="right">{btn}</Tooltip> : btn
          })}
        </div>
      ))}
    </nav>
  )
}

export function AppLayout() {
  const { user, logout, can } = useAuth()
  const { state } = useRealtime()
  const { mode, toggle } = useThemeMode()
  const { lang, toggle: toggleLang } = useI18n()
  const nav = useNavigate()
  const loc = useLocation()
  const screens = Grid.useBreakpoint()
  const mobile = !screens.lg
  const [drawer, setDrawer] = useState(false)
  const [collapsed, setCollapsedState] = useState(readCollapsed)
  const [cmdk, setCmdk] = useState(false)
  const { data: ov } = useOverview()
  const family = can('viewer')   // thành viên gia đình: ẩn thông tin kỹ thuật (môi trường, realtime, tìm kiếm, API, phiên bản mô hình)

  const setCollapsed = useCallback((v: boolean) => {
    setCollapsedState(v)
    try { localStorage.setItem(COLLAPSE_KEY, v ? '1' : '0') } catch { /* bỏ qua */ }
  }, [])

  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission()
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      const typing = /input|textarea|select/i.test(el?.tagName ?? '') || el?.isContentEditable
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setCmdk((v) => !v) }
      else if (e.key === '[' && !typing && !mobile) setCollapsed(!collapsed)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [collapsed, mobile, setCollapsed])

  const groups: NavGroup[] = can('viewer') ? [
    {
      title: t('Gia đình'), items: [
        { path: '/', icon: <HomeOutlined />, label: t('Trang chủ'), badge: ov?.open_alerts ?? 0 },
        { path: '/live', icon: <DesktopOutlined />, label: t('Xem trực tiếp') },
        { path: '/alerts', icon: <AlertOutlined />, label: t('Lịch sử cảnh báo') },
        { path: '/cameras', icon: <VideoCameraOutlined />, label: t('Camera của tôi') },
      ],
    },
  ] : [
    {
      title: t('Giám sát'), items: [
        { path: '/', icon: <DashboardOutlined />, label: t('Tổng quan') },
        { path: '/live', icon: <DesktopOutlined />, label: t('Giám sát trực tiếp') },
        { path: '/alerts', icon: <AlertOutlined />, label: t('Cảnh báo'), badge: ov?.open_alerts ?? 0 },
        { path: '/cameras', icon: <VideoCameraOutlined />, label: t('Camera') },
        { path: '/family', icon: <HomeOutlined />, label: t('Người nhà') },
      ],
    },
    ...(can('admin') ? [{ title: 'MLOps', items: [
      { path: '/monitoring', icon: <LineChartOutlined />, label: t('Giám sát mô hình') },
      { path: '/models', icon: <DeploymentUnitOutlined />, label: t('Phiên bản mô hình') },
      { path: '/video-tests', icon: <PlaySquareOutlined />, label: t('Kiểm thử video') },
      { path: '/retrain', icon: <ExperimentOutlined />, label: t('Tái huấn luyện') },
    ] }] : []),
    ...(can('admin') ? [{ title: t('Quản trị'), items: [
      { path: '/users', icon: <TeamOutlined />, label: t('Thành viên') },
      { path: '/audit', icon: <AuditOutlined />, label: t('Nhật ký hệ thống') },
    ] }] : []),
  ]
  const selected = '/' + (loc.pathname.split('/')[1] ?? '')
  const viewerTitle: Record<string, [string, string]> = { '/': ['Gia đình', 'Trang chủ'], '/cameras': ['Gia đình', 'Camera của tôi'], '/live': ['Gia đình', 'Xem trực tiếp'], '/alerts': ['Gia đình', 'Lịch sử cảnh báo'] }
  const [section, title] = ((can('viewer') ? viewerTitle[selected] ?? TITLES[selected] : TITLES[selected]) ?? ['', '']).map((x) => t(x))
  const go = (k: string) => { nav(k); setDrawer(false) }
  const initials = (user?.full_name.split(' ').pop()?.[0] ?? '?').toUpperCase()
  const isCollapsed = collapsed && !mobile
  const rt = state === 'open' ? 'ok' : state === 'connecting' ? 'warn' : 'err'

  const userMenu: MenuProps = {
    items: [
      { key: 'who', disabled: true, label: <div style={{ lineHeight: 1.3 }}><b style={{ color: 'var(--text)' }}>{user?.full_name}</b><div style={{ fontSize: 12 }}>{user?.email}</div></div> },
      { type: 'divider' },
      { key: 'settings', icon: <SettingOutlined />, label: t('Cài đặt tài khoản'), onClick: () => go('/settings') },
      { key: 'theme', icon: mode === 'dark' ? <SunOutlined /> : <MoonOutlined />, label: mode === 'dark' ? t('Giao diện sáng') : t('Giao diện tối'), onClick: toggle },
      { key: 'lang', icon: <GlobalOutlined />, label: lang === 'vi' ? 'English' : 'Tiếng Việt', onClick: toggleLang },
      { type: 'divider' },
      { key: 'logout', icon: <LogoutOutlined />, danger: true, label: t('Đăng xuất'), onClick: logout },
    ],
  }

  const siderBody = (drawerMode: boolean) => (
    <>
      <div className="sider-head">
        <motion.div className="logo" onClick={() => go('/')} whileHover={{ rotate: -8, scale: 1.06 }} whileTap={{ scale: 0.94 }}>
          <SafetyCertificateFilled style={{ fontSize: 16 }} />
        </motion.div>
        {!isCollapsed && (
          <motion.div className="brand-text" initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.25 }}>
            <div className="brand-name">FallGuard {!family && <span className="env-badge">PROD</span>}</div>
            <div className="brand-sub">{t('Hệ thống giám sát té ngã')}</div>
          </motion.div>
        )}
        {!isCollapsed && !drawerMode && (
          <Tooltip title={<>{t('Thu gọn')} <kbd>[</kbd></>} placement="right">
            <Button type="text" size="small" className="collapse-btn" icon={<MenuFoldOutlined />} onClick={() => setCollapsed(true)} />
          </Tooltip>
        )}
      </div>
      {isCollapsed && (
        <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 10 }}>
          <Tooltip title={<>{t('Mở rộng')} <kbd>[</kbd></>} placement="right">
            <Button type="text" size="small" className="collapse-btn" style={{ margin: 0 }} icon={<MenuUnfoldOutlined />} onClick={() => setCollapsed(false)} />
          </Tooltip>
        </div>
      )}
      <Nav groups={groups} selected={selected} collapsed={isCollapsed} onGo={go} layoutId={drawerMode ? 'nav-active-d' : 'nav-active'} />
      <div className="sider-foot">
        {!isCollapsed ? (
          <div className="status-mini">
            <Dot kind={rt} live />
            <div style={{ minWidth: 0 }}>
              <b>{state === 'open' ? t('Hoạt động bình thường') : t('Đang kết nối lại')}</b>
              <div>{ov ? t('{a}/{b} camera trực tuyến', { a: ov.cameras_online, b: ov.cameras_total }) : '-'}</div>
            </div>
          </div>
        ) : (
          <Tooltip title={state === 'open' ? t('Hoạt động bình thường') : t('Đang kết nối lại')} placement="right">
            <div style={{ display: 'flex', justifyContent: 'center', padding: '8px 0 10px' }}><Dot kind={rt} live /></div>
          </Tooltip>
        )}
        <Dropdown menu={userMenu} trigger={['click']} placement="topLeft">
          <div className="user-row">
            <Avatar className="avatar" size={30}>{initials}</Avatar>
            {!isCollapsed && (
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="name">{user?.full_name}</div>
                <div className="role">{user ? ROLE[user.role].label : ''}</div>
              </div>
            )}
          </div>
        </Dropdown>
      </div>
    </>
  )

  return (
    <div className="shell">
      <TopProgress />
      {!mobile && (
        <motion.aside className={`sider ${isCollapsed ? 'collapsed' : ''}`} animate={{ width: isCollapsed ? 64 : 248 }} transition={{ duration: 0.28, ease: EASE }}>
          {siderBody(false)}
        </motion.aside>
      )}
      <Drawer open={mobile && drawer} onClose={() => setDrawer(false)} placement="left" width={272}
        styles={{ body: { padding: 0, display: 'flex', flexDirection: 'column', background: 'var(--sider)' }, header: { display: 'none' } }}>
        {siderBody(true)}
      </Drawer>
      <div className="main">
        <header className="topbar">
          {mobile && <Button type="text" className="top-btn" icon={<MenuOutlined />} onClick={() => setDrawer(true)} />}
          <div className="crumbs">
            {!mobile && <><span>{section}</span><span className="sep">/</span></>}
            <AnimatePresence mode="wait">
              <motion.b key={title} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }}>{title}</motion.b>
            </AnimatePresence>
          </div>
          {family ? <div style={{ flex: 1 }} /> : (
            <div className="search-trigger" onClick={() => setCmdk(true)} role="button">
              <SearchOutlined /><span className="grow">{t('Tìm kiếm...')}</span><kbd>Ctrl K</kbd>
            </div>)}
          <div className="top-actions">
            {!family && (
              <Tooltip title={state === 'open' ? t('Đang nhận sự kiện realtime') : t('Mất kết nối realtime - đang thử lại')}>
                <span className="rt-pill"><Dot kind={rt} live />{state === 'open' ? 'Realtime' : t('Đang kết nối')}</span>
              </Tooltip>)}
            <NotificationBell />
            <LangSwitch />
            <Tooltip title={mode === 'dark' ? t('Giao diện sáng') : t('Giao diện tối')}>
              <Button type="text" className="top-btn" onClick={toggle}
                icon={<AnimatePresence mode="wait" initial={false}>
                  <motion.span key={mode} style={{ display: 'inline-flex' }} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.2 }}>
                    {mode === 'dark' ? <SunOutlined /> : <MoonOutlined />}
                  </motion.span>
                </AnimatePresence>} />
            </Tooltip>
            {!mobile && !family && (
              <Tooltip title={t('Tài liệu API')}>
                <Button type="text" className="top-btn" icon={<QuestionCircleOutlined />} href="/docs" target="_blank" />
              </Tooltip>
            )}
          </div>
        </header>
        <main className="content">
          <motion.div key={loc.pathname} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.32, ease: EASE }}>
            <Outlet />
          </motion.div>
        </main>
        <footer className="app-footer">
          <span>FallGuard v{APP_VERSION}{!family && <> {t('- Khóa luận tốt nghiệp IUH')}</>}</span>
          {!family && <span>{ov?.model_version ?? ''}</span>}
        </footer>
      </div>
      <CommandPalette open={cmdk} onClose={() => setCmdk(false)} />
      <AlarmCenter />
    </div>
  )
}
