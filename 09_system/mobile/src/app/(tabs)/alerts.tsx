import { useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ActivityIndicator, FlatList, RefreshControl, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { ConnectionBanner } from '../../components/ConnectionBanner'
import { AlertRow } from '../../components/rows'
import { Empty, ErrorState, ScreenHeader, Segmented, Skeleton } from '../../components/ui'
import { get } from '../../lib/api'
import { useT } from '../../lib/prefs'
import { useTheme } from '../../lib/theme'
import type { Alert, Page } from '../../lib/types'

const TABS = [
  { key: 'open', label: 'Cần xử lý', q: 'status=confirmed&status=acknowledged&status=suspected' },
  { key: 'all', label: 'Tất cả', q: '' },
  { key: 'resolved', label: 'Đã xử lý', q: 'status=resolved' },
  { key: 'cancelled', label: 'Tự hủy', q: 'status=cancelled' },
] as const
type TabKey = (typeof TABS)[number]['key']

export default function Alerts() {
  const t = useTheme()
  const tr = useT()
  const insets = useSafeAreaInsets()
  const [tab, setTab] = useState<TabKey>('open')
  const q = TABS.find((x) => x.key === tab)!.q
  const list = useInfiniteQuery({
    queryKey: ['alerts', 'list', tab],
    initialPageParam: 1,
    queryFn: ({ pageParam }) => get<Page<Alert>>(`/api/alerts?${q}${q ? '&' : ''}page=${pageParam}&size=20`),
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),
  })
  const items = list.data?.pages.flatMap((p) => p.items) ?? []
  const total = list.data?.pages[0]?.total

  return (
    <View style={{ flex: 1, backgroundColor: t.bg, paddingTop: insets.top + 12 }}>
      <View style={{ paddingHorizontal: 18, gap: 14 }}>
        <ScreenHeader title={tr('Cảnh báo')} sub={total != null ? tr('{n} cảnh báo', { n: total }) : tr('Đang tải...')} />
        <Segmented value={tab} onChange={setTab} options={TABS.map((x) => ({ key: x.key, label: tr(x.label) }))} />
        <ConnectionBanner />
      </View>
      <FlatList
        data={items}
        keyExtractor={(a) => String(a.id)}
        contentContainerStyle={{ paddingHorizontal: 18, paddingTop: 6, paddingBottom: 30, flexGrow: 1 }}
        renderItem={({ item, index }) => <AlertRow a={item} last={index === items.length - 1} />}
        onEndReached={() => list.hasNextPage && !list.isFetchingNextPage && void list.fetchNextPage()}
        onEndReachedThreshold={0.4}
        refreshControl={<RefreshControl refreshing={list.isRefetching && !list.isFetchingNextPage} onRefresh={() => void list.refetch()} tintColor={t.primary} />}
        ListEmptyComponent={
          list.isLoading ? (
            <View style={{ gap: 18, paddingTop: 14 }}>
              {[0, 1, 2, 3, 4].map((i) => (
                <View key={i} style={{ flexDirection: 'row', gap: 12, alignItems: 'center' }}>
                  <Skeleton h={38} w={38} r={11} />
                  <View style={{ flex: 1, gap: 6 }}><Skeleton h={13} w="55%" /><Skeleton h={11} w="35%" /></View>
                </View>
              ))}
            </View>
          ) : list.isError ? <ErrorState message={(list.error as Error).message} onRetry={() => void list.refetch()} />
            : <Empty icon="checkmark-done" title={tab === 'open' ? tr('Không có cảnh báo cần xử lý') : tr('Chưa có cảnh báo')} />
        }
        ListFooterComponent={list.isFetchingNextPage ? <ActivityIndicator style={{ marginVertical: 16 }} color={t.primary} /> : undefined}
      />
    </View>
  )
}
