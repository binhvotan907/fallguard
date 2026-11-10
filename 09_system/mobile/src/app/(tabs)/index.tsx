import { Ionicons } from '@expo/vector-icons'
import { useQuery } from '@tanstack/react-query'
import { router } from 'expo-router'
import { useState } from 'react'
import { Pressable, RefreshControl, ScrollView, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { ConnectionBanner } from '../../components/ConnectionBanner'
import { FamilyHome } from '../../components/FamilyHome'
import { AlertRow, CameraStatusText } from '../../components/rows'
import { Card, Dot, Empty, ErrorState, FadeIn, Kpi, MiniBars, SectionTitle, Skeleton, T } from '../../components/ui'
import { get } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { duration } from '../../lib/format'
import { usePrefs } from '../../lib/prefs'
import { useRealtime } from '../../lib/realtime'
import { useTheme } from '../../lib/theme'
import type { Alert, Camera, Overview, Page } from '../../lib/types'

interface Daily { day: string; confirmed: number; cancelled: number }

function greeting(tr: (s: string) => string) {
  const h = new Date().getHours()
  return tr(h < 11 ? 'Chào buổi sáng' : h < 14 ? 'Chào buổi trưa' : h < 18 ? 'Chào buổi chiều' : 'Chào buổi tối')
}

function RowSkeleton() {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 }}>
      <Skeleton h={38} w={38} r={11} />
      <View style={{ flex: 1, gap: 6 }}><Skeleton h={13} w="60%" /><Skeleton h={11} w="40%" /></View>
    </View>
  )
}

export default function Home() {
  const { user } = useAuth()
  return user?.role === 'viewer' ? <FamilyHome /> : <Dashboard />
}

function Dashboard() {
  const t = useTheme()
  const { t: tr, lang } = usePrefs()
  const insets = useSafeAreaInsets()
  const { user } = useAuth()
  const { state } = useRealtime()
  const [refreshing, setRefreshing] = useState(false)
  const ov = useQuery({ queryKey: ['overview'], queryFn: () => get<Overview>('/api/stats/overview'), refetchInterval: 30000 })
  const open = useQuery({ queryKey: ['alerts', 'open'], queryFn: () => get<Page<Alert>>('/api/alerts?status=confirmed&status=acknowledged&status=suspected&size=5') })
  const cams = useQuery({ queryKey: ['cameras'], queryFn: () => get<Camera[]>('/api/cameras'), refetchInterval: 15000 })
  const daily = useQuery({ queryKey: ['daily', 7], queryFn: () => get<Daily[]>('/api/stats/daily?days=7') })

  const refresh = async () => {
    setRefreshing(true)
    await Promise.all([ov.refetch(), open.refetch(), cams.refetch(), daily.refetch()])
    setRefreshing(false)
  }
  const o = ov.data
  const unhandled = open.data?.items.filter((a) => a.status === 'confirmed').length ?? 0
  const offline = (cams.data ?? []).filter((c) => c.enabled && c.status !== 'online').length
  const banner = unhandled
    ? { bg: t.danger, fg: '#fff', icon: 'alert-circle' as const, text: tr('{n} cú ngã đang chờ xử lý', { n: unhandled }), to: '/alerts' as const }
    : offline
      ? { bg: t.warningSoft, fg: t.warning, icon: 'warning' as const, text: tr('{n} camera mất kết nối', { n: offline }), to: '/cameras' as const }
      : { bg: t.successSoft, fg: t.success, icon: 'shield-checkmark' as const, text: tr('Mọi thứ đều ổn'), to: null }
  const days = daily.data ?? []
  const weekday = (d: string) => new Date(d).toLocaleDateString(lang === 'vi' ? 'vi-VN' : 'en-US', { weekday: 'short' })

  return (
    <ScrollView style={{ backgroundColor: t.bg }} contentContainerStyle={{ padding: 18, paddingTop: insets.top + 12, paddingBottom: 32 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} tintColor={t.primary} />}>
      <FadeIn>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          <View style={{ flex: 1 }}>
            <T v="small" color="faint">{greeting(tr)}</T>
            <T v="title" numberOfLines={1}>{user?.full_name}</T>
          </View>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, height: 30, borderRadius: 999, backgroundColor: t.surface, borderWidth: 1, borderColor: t.border }}>
            <Dot color={state === 'open' ? t.success : t.warning} live />
            <T v="small" color="muted">{state === 'open' ? 'Live' : tr('Đang kết nối')}</T>
          </View>
        </View>
        <ConnectionBanner />
      </FadeIn>

      {ov.isError ? <ErrorState message={(ov.error as Error).message} onRetry={() => void refresh()} /> : (
        <>
          <FadeIn delay={60}>
            <Pressable disabled={!banner.to} onPress={() => banner.to && router.push(banner.to)}
              style={({ pressed }) => ({ marginTop: 16, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16, borderRadius: 16, backgroundColor: banner.bg, opacity: pressed ? 0.9 : 1 })}>
              <View style={{ width: 40, height: 40, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: unhandled ? 'rgba(255,255,255,.2)' : t.surface }}>
                <Ionicons name={banner.icon} size={22} color={unhandled ? '#fff' : banner.fg} />
              </View>
              <View style={{ flex: 1 }}>
                <T v="h3" color={banner.fg}>{banner.text}</T>
                <T v="small" color={unhandled ? 'rgba(255,255,255,.85)' : 'muted'}>
                  {o ? tr('{a}/{b} camera trực tuyến - {c} té ngã hôm nay', { a: o.cameras_online, b: o.cameras_total, c: o.alerts_today }) : tr('Đang tải...')}
                </T>
              </View>
              {banner.to && <Ionicons name="chevron-forward" size={20} color={banner.fg} />}
            </Pressable>
          </FadeIn>

          <View style={{ flexDirection: 'row', gap: 12, marginTop: 12 }}>
            <FadeIn delay={110} style={{ flex: 1 }}><Kpi icon="alert-circle" tone="danger" label={tr('Cảnh báo mở')} value={o?.open_alerts ?? 0} sub={tr('chưa hoàn tất')} alert={!!o?.open_alerts} loading={!o} onPress={() => router.push('/alerts')} /></FadeIn>
            <FadeIn delay={150} style={{ flex: 1 }}><Kpi icon="flash" tone="warning" label={tr('Hôm nay')} value={o?.alerts_today ?? 0} sub={tr('té ngã đã xác nhận')} loading={!o} /></FadeIn>
          </View>
          <View style={{ flexDirection: 'row', gap: 12, marginTop: 12 }}>
            <FadeIn delay={190} style={{ flex: 1 }}><Kpi icon="time" tone="primary" label={tr('Phản hồi')} value={duration(tr, o?.median_ack_seconds_7d)} sub={tr('trung vị 7 ngày')} loading={!o} /></FadeIn>
            <FadeIn delay={230} style={{ flex: 1 }}><Kpi icon="videocam" tone="success" label={tr('Camera')} value={o ? `${o.cameras_online}/${o.cameras_total}` : '-'} sub={tr('trực tuyến')} loading={!o} onPress={() => router.push('/cameras')} /></FadeIn>
          </View>

          <FadeIn delay={270}>
            <SectionTitle title={tr('Té ngã 7 ngày qua')} right={<T v="small" color="faint">{tr('{n} cú ngã', { n: days.reduce((a, d) => a + d.confirmed, 0) })}</T>} />
            <Card>
              {daily.isLoading ? <Skeleton h={110} /> : <MiniBars data={days.map((d) => d.confirmed)} labels={days.map((d) => weekday(d.day))} color={t.primary} />}
            </Card>
          </FadeIn>

          <FadeIn delay={310}>
            <SectionTitle title={tr('Cần xử lý')} right={<Pressable onPress={() => router.push('/alerts')} hitSlop={8}><T v="label" color="primary">{tr('Xem tất cả')}</T></Pressable>} />
            <Card style={{ paddingVertical: 4 }}>
              {open.isLoading ? <><RowSkeleton /><RowSkeleton /></>
                : open.data?.items.length
                  ? open.data.items.map((a, i, arr) => <AlertRow key={a.id} a={a} last={i === arr.length - 1} />)
                  : <Empty icon="checkmark-done" title={tr('Không có cảnh báo cần xử lý')} sub={tr('Bạn sẽ nhận báo động ngay khi phát hiện té ngã.')} />}
            </Card>
          </FadeIn>

          <FadeIn delay={350}>
            <SectionTitle title={tr('Camera')} />
            <Card style={{ paddingVertical: 4 }}>
              {cams.isLoading ? <RowSkeleton /> : (cams.data ?? []).map((c, i, arr) => (
                <Pressable key={c.id} onPress={() => router.push(`/camera/${c.id}`)}
                  style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, opacity: pressed ? 0.7 : 1, borderBottomWidth: i === arr.length - 1 ? 0 : 1, borderBottomColor: t.border })}>
                  <View style={{ width: 38, height: 38, borderRadius: 11, backgroundColor: c.open_alerts ? t.dangerSoft : t.surface3, alignItems: 'center', justifyContent: 'center' }}>
                    <Ionicons name="videocam" size={18} color={c.open_alerts ? t.danger : t.muted} />
                  </View>
                  <View style={{ flex: 1, gap: 3 }}>
                    <T v="h3" numberOfLines={1}>{c.name}</T>
                    <CameraStatusText c={c} />
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={t.faint} />
                </Pressable>
              ))}
              {!cams.isLoading && !cams.data?.length && <Empty icon="videocam-outline" tone="muted" title={tr('Chưa có camera')} sub={tr('Quản trị viên thêm camera trên trang web.')} />}
            </Card>
          </FadeIn>
        </>
      )}
    </ScrollView>
  )
}
