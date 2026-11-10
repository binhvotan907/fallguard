import { Ionicons } from '@expo/vector-icons'
import { useQuery } from '@tanstack/react-query'
import { router } from 'expo-router'
import { FlatList, RefreshControl, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { CameraStatusText } from '../../components/rows'
import { Button, Card, Empty, ErrorState, FadeIn, ScreenHeader, Skeleton, T } from '../../components/ui'
import { get } from '../../lib/api'
import { useT } from '../../lib/prefs'
import { useTheme } from '../../lib/theme'
import type { Camera } from '../../lib/types'

export default function Cameras() {
  const t = useTheme()
  const tr = useT()
  const insets = useSafeAreaInsets()
  const cams = useQuery({ queryKey: ['cameras'], queryFn: () => get<Camera[]>('/api/cameras'), refetchInterval: 15000 })
  const list = cams.data ?? []
  const online = list.filter((c) => c.enabled && c.status === 'online').length

  return (
    <FlatList
      style={{ backgroundColor: t.bg }}
      contentContainerStyle={{ padding: 18, paddingTop: insets.top + 12, gap: 12, paddingBottom: 30, flexGrow: 1 }}
      data={list}
      keyExtractor={(c) => String(c.id)}
      refreshControl={<RefreshControl refreshing={cams.isRefetching} onRefresh={() => void cams.refetch()} tintColor={t.primary} />}
      ListHeaderComponent={<View style={{ marginBottom: 4 }}><ScreenHeader title={tr('Camera')} sub={tr('{a}/{b} camera trực tuyến - chạm để xem trực tiếp', { a: online, b: list.length })}
        right={<Button title={tr('Thêm')} icon="add" size="sm" kind="primary" onPress={() => router.push('/camera-edit')} />} /></View>}
      ListEmptyComponent={cams.isLoading
        ? <View style={{ gap: 12 }}>{[0, 1, 2].map((i) => <Skeleton key={i} h={84} r={16} />)}</View>
        : cams.isError ? <ErrorState message={(cams.error as Error).message} onRetry={() => void cams.refetch()} />
          : <Empty icon="videocam-outline" tone="muted" title={tr('Chưa có camera')} sub={tr('Thêm camera trong nhà của bạn, hoặc nhập mã mời người nhà gửi để cùng theo dõi.')}
            action={<Button title={tr('Thêm camera')} icon="add" kind="primary" style={{ marginTop: 8 }} onPress={() => router.push('/camera-edit')} />} />}
      renderItem={({ item: c, index }) => (
        <FadeIn delay={index * 60}>
          <Card onPress={() => router.push(`/camera/${c.id}`)} style={[{ flexDirection: 'row', alignItems: 'center', gap: 14 }, c.open_alerts > 0 && { borderColor: t.danger }]}>
            <View style={{ width: 52, height: 52, borderRadius: 14, backgroundColor: c.open_alerts ? t.dangerSoft : t.primarySoft, alignItems: 'center', justifyContent: 'center' }}>
              <Ionicons name={c.open_alerts ? 'alert-circle' : 'videocam'} size={24} color={c.open_alerts ? t.danger : t.primary} />
            </View>
            <View style={{ flex: 1, gap: 3 }}>
              <T v="h3" numberOfLines={1}>{c.name}</T>
              <T v="small" color="faint" numberOfLines={1}>{c.location ?? tr('Chưa ghi vị trí')}</T>
              <CameraStatusText c={c} />
            </View>
            <View style={{ alignItems: 'flex-end', gap: 6 }}>
              {c.privacy_mode && <Ionicons name="eye-off-outline" size={16} color={t.faint} />}
              {!c.can_manage && <Ionicons name="people-outline" size={16} color={t.faint} />}
              <Ionicons name="chevron-forward" size={18} color={t.faint} />
            </View>
          </Card>
        </FadeIn>
      )}
    />
  )
}
