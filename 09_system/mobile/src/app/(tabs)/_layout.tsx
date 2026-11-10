import { Ionicons } from '@expo/vector-icons'
import { useQuery } from '@tanstack/react-query'
import * as Haptics from 'expo-haptics'
import { Tabs } from 'expo-router'
import { get } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useT } from '../../lib/prefs'
import { FONT, useTheme } from '../../lib/theme'
import type { Overview } from '../../lib/types'

export default function TabsLayout() {
  const t = useTheme()
  const tr = useT()
  const { user } = useAuth()
  const { data: ov } = useQuery({ queryKey: ['overview'], queryFn: () => get<Overview>('/api/stats/overview'), refetchInterval: 30000 })
  const icon = (on: React.ComponentProps<typeof Ionicons>['name'], off: React.ComponentProps<typeof Ionicons>['name']) =>
    ({ color, focused }: { color: unknown; focused: boolean }) => <Ionicons name={focused ? on : off} size={23} color={color as string} />
  return (
    <Tabs
      screenListeners={{ tabPress: () => void Haptics.selectionAsync() }}
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: t.primary,
        tabBarInactiveTintColor: t.faint,
        tabBarStyle: { backgroundColor: t.surface, borderTopColor: t.border },
        tabBarLabelStyle: { fontFamily: FONT.medium, fontSize: 11 },
        sceneStyle: { backgroundColor: t.bg },
        animation: 'shift',
      }}>
      <Tabs.Screen name="index" options={{ title: user?.role === 'viewer' ? tr('Trang chủ') : tr('Tổng quan'), tabBarIcon: user?.role === 'viewer' ? icon('home', 'home-outline') : icon('grid', 'grid-outline') }} />
      <Tabs.Screen name="alerts" options={{
        title: tr('Cảnh báo'), tabBarBadge: ov?.open_alerts ? ov.open_alerts : undefined,
        tabBarBadgeStyle: { backgroundColor: t.danger, fontFamily: FONT.bold, fontSize: 11 }, tabBarIcon: icon('notifications', 'notifications-outline'),
      }} />
      <Tabs.Screen name="cameras" options={{ title: tr('Camera'), tabBarIcon: icon('videocam', 'videocam-outline') }} />
      <Tabs.Screen name="account" options={{ title: tr('Cài đặt'), tabBarIcon: icon('settings', 'settings-outline') }} />
    </Tabs>
  )
}
