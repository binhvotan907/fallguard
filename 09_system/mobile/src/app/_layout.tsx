import {
  MonaSans_400Regular, MonaSans_500Medium, MonaSans_600SemiBold, MonaSans_700Bold, MonaSans_800ExtraBold, useFonts,
} from '@expo-google-fonts/mona-sans'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Stack } from 'expo-router'
import * as SplashScreen from 'expo-splash-screen'
import { StatusBar } from 'expo-status-bar'
import { useEffect } from 'react'
import { SafeAreaProvider } from 'react-native-safe-area-context'
import { AlarmOverlay } from '../components/AlarmOverlay'
import { ToastProvider } from '../components/ui'
import { AuthProvider, useAuth } from '../lib/auth'
import { PrefsProvider, usePrefs } from '../lib/prefs'
import { RealtimeProvider } from '../lib/realtime'
import { FONT, useTheme } from '../lib/theme'

void SplashScreen.preventAutoHideAsync()

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, retry: 1 } } })

function Root() {
  const t = useTheme()
  const { t: tr, ready: prefsReady } = usePrefs()
  const { ready, user } = useAuth()
  useEffect(() => {
    if (ready && prefsReady) void SplashScreen.hideAsync()
  }, [ready, prefsReady])
  if (!ready || !prefsReady) return null
  return (
    <>
      <StatusBar style={t.dark ? 'light' : 'dark'} />
      <Stack screenOptions={{
        headerStyle: { backgroundColor: t.bg }, headerShadowVisible: false, headerTintColor: t.primary,
        headerTitleStyle: { fontFamily: FONT.semibold, color: t.text }, headerBackTitle: tr('Quay lại'), contentStyle: { backgroundColor: t.bg },
        animation: 'slide_from_right',
      }}>
        <Stack.Protected guard={!user}>
          <Stack.Screen name="login" options={{ headerShown: false, animation: 'fade' }} />
          <Stack.Screen name="register" options={{ headerShown: false }} />
        </Stack.Protected>
        <Stack.Protected guard={!!user}>
          <Stack.Screen name="(tabs)" options={{ headerShown: false, animation: 'fade' }} />
          <Stack.Screen name="alert/[id]" options={{ title: tr('Chi tiết cảnh báo') }} />
          <Stack.Screen name="camera/[id]" options={{ title: tr('Camera') }} />
          <Stack.Screen name="camera-edit" options={{ title: tr('Thêm camera') }} />
          <Stack.Screen name="profile/[id]" options={{ title: tr('Hồ sơ người được chăm sóc') }} />
          <Stack.Screen name="video-tests/index" options={{ title: tr('Kiểm thử video') }} />
          <Stack.Screen name="video-tests/[id]" options={{ title: tr('Kiểm thử video') }} />
        </Stack.Protected>
      </Stack>
      {user && <AlarmOverlay />}
    </>
  )
}

export default function Layout() {
  const [loaded] = useFonts({ MonaSans_400Regular, MonaSans_500Medium, MonaSans_600SemiBold, MonaSans_700Bold, MonaSans_800ExtraBold })
  if (!loaded) return null
  return (
    <PrefsProvider>
      <SafeAreaProvider>
        <QueryClientProvider client={qc}>
          <AuthProvider>
            <RealtimeProvider>
              <ToastProvider>
                <Root />
              </ToastProvider>
            </RealtimeProvider>
          </AuthProvider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </PrefsProvider>
  )
}
