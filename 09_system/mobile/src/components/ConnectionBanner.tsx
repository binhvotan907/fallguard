import { Ionicons } from '@expo/vector-icons'
import { useEffect, useRef, useState } from 'react'
import { Animated } from 'react-native'
import { useT } from '../lib/prefs'
import { useRealtime } from '../lib/realtime'
import { FONT, useTheme } from '../lib/theme'

/** Thanh báo mất kết nối realtime (chỉ hiện khi mất kết nối quá 3 giây để tránh nháy khi vừa mở app). */
export function ConnectionBanner() {
  const { state } = useRealtime()
  const t = useTheme()
  const tr = useT()
  const [show, setShow] = useState(false)
  const h = useRef(new Animated.Value(0)).current
  useEffect(() => {
    if (state === 'open') { setShow(false); return }
    const timer = setTimeout(() => setShow(true), 3000)
    return () => clearTimeout(timer)
  }, [state])
  useEffect(() => {
    Animated.timing(h, { toValue: show ? 1 : 0, duration: 250, useNativeDriver: false }).start()
  }, [show, h])
  return (
    <Animated.View style={{ overflow: 'hidden', height: h.interpolate({ inputRange: [0, 1], outputRange: [0, 36] }), backgroundColor: t.warningSoft,
      flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 10, marginTop: h.interpolate({ inputRange: [0, 1], outputRange: [0, 12] }) }}>
      <Ionicons name="cloud-offline-outline" size={16} color={t.warning} />
      <Animated.Text style={{ color: t.warning, fontFamily: FONT.semibold, fontSize: 13 }}>{tr('Mất kết nối realtime - đang thử lại...')}</Animated.Text>
    </Animated.View>
  )
}
