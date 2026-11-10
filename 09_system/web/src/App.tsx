import { Button, Result } from 'antd'
import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import type { Role } from './api/types'
import { useAuth } from './auth/AuthContext'
import { AppLayout } from './layout/AppLayout'
import { Splash } from './components/Splash'
import { t } from './i18n'

const AlertDetailPage = lazy(() => import('./pages/AlertDetail'))
const AlertsPage = lazy(() => import('./pages/Alerts'))
const AuditPage = lazy(() => import('./pages/Audit'))
const CamerasPage = lazy(() => import('./pages/Cameras'))
const DashboardPage = lazy(() => import('./pages/Dashboard'))
const FamilyHomePage = lazy(() => import('./pages/FamilyHome'))
const RegisterPage = lazy(() => import('./pages/Register'))
const LivePage = lazy(() => import('./pages/Live'))
const LoginPage = lazy(() => import('./pages/Login'))
const ModelsPage = lazy(() => import('./pages/Models'))
const MonitoringPage = lazy(() => import('./pages/Monitoring'))
const RetrainPage = lazy(() => import('./pages/Retrain'))
const VideoTestsPage = lazy(() => import('./pages/VideoTests'))
const VideoTestDetailPage = lazy(() => import('./pages/VideoTestDetail'))
const SettingsPage = lazy(() => import('./pages/Settings'))
const UsersPage = lazy(() => import('./pages/Users'))

function Guard({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, can } = useAuth()
  const nav = useNavigate()
  if (!user) return <Navigate to="/login" replace />
  if (roles && !can(...roles))
    return <Result status="403" title={t('Không có quyền truy cập')} subTitle={t('Trang này dành cho quản trị viên / nhân viên giám sát.')}
      extra={<Button type="primary" onClick={() => nav('/')}>{t('Về trang tổng quan')}</Button>} />
  return <>{children}</>
}

export default function App() {
  const { user, loading, can } = useAuth()
  if (loading) return <Splash />
  return (
    <Suspense fallback={<Splash full={!user} />}>
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/register" element={user ? <Navigate to="/" replace /> : <RegisterPage />} />
      <Route element={<Guard><AppLayout /></Guard>}>
        <Route index element={can('viewer') ? <FamilyHomePage /> : <DashboardPage />} />
        <Route path="family" element={<FamilyHomePage />} />
        <Route path="live" element={<LivePage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="alerts/:id" element={<AlertDetailPage />} />
        <Route path="cameras" element={<CamerasPage />} />
        <Route path="monitoring" element={<Guard roles={['admin', 'operator']}><MonitoringPage /></Guard>} />
        <Route path="models" element={<Guard roles={['admin', 'operator']}><ModelsPage /></Guard>} />
        <Route path="video-tests" element={<Guard roles={['admin', 'operator']}><VideoTestsPage /></Guard>} />
        <Route path="video-tests/:id" element={<Guard roles={['admin', 'operator']}><VideoTestDetailPage /></Guard>} />
        <Route path="retrain" element={<Guard roles={['admin', 'operator']}><RetrainPage /></Guard>} />
        <Route path="users" element={<Guard roles={['admin']}><UsersPage /></Guard>} />
        <Route path="audit" element={<Guard roles={['admin']}><AuditPage /></Guard>} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Result status="404" title={t('Không tìm thấy trang')} />} />
      </Route>
    </Routes>
    </Suspense>
  )
}
