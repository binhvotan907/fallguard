import { Ionicons } from '@expo/vector-icons'
import { router } from 'expo-router'
import { useEffect, useRef, useState } from 'react'
import { Animated, Easing, Image, Modal, StyleSheet, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { authUrl, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fromNow, hhmm, where } from '../lib/format'
import { useT } from '../lib/prefs'
import { useRealtime } from '../lib/realtime'
import { FONT } from '../lib/theme'
import { Button, T } from './ui'

/** Màn hình báo động toàn màn hình khi có té ngã đã xác nhận mà chưa ai nhận xử lý. */
export function AlarmOverlay() {
  const { alarms, dismiss } = useRealtime()
  const insets = useSafeAreaInsets()
  const tr = useT()
  const a = alarms[0]
  const { user } = useAuth()
  const pulse = useRef(new Animated.Value(0)).current
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!a) return
    const loop = Animated.loop(Animated.timing(pulse, { toValue: 1, duration: 1400, easing: Easing.out(Easing.quad), useNativeDriver: true }))
    loop.start()
    return () => loop.stop()
  }, [a, pulse])

  if (!a) return null
  const ring = (delay: number) => ({
    opacity: pulse.interpolate({ inputRange: [0, 1], outputRange: [0.6, 0] }),
    transform: [{ scale: pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 2.2 + delay] }) }],
  })

  const ack = async () => {
    setBusy(true)
    try {
      await post(`/api/alerts/${a.id}/acknowledge`)
      dismiss(a.id)
      router.push(`/alert/${a.id}`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal visible animationType="fade" statusBarTranslucent presentationStyle="overFullScreen" transparent>
      <View style={[s.wrap, { paddingTop: insets.top + 24, paddingBottom: insets.bottom + 20 }]}>
        <View style={{ alignItems: 'center', gap: 18 }}>
          <View style={s.iconBox}>
            <Animated.View style={[s.ring, ring(0)]} />
            <Animated.View style={[s.ring, ring(0.6)]} />
            <View style={s.icon}><Ionicons name="alert" size={44} color="#e11d48" /></View>
          </View>
          <T style={s.title}>{tr('PHÁT HIỆN TÉ NGÃ')}</T>
          <T style={s.sub}>{where(a)}</T>
          <View style={s.meta}>
            <View style={s.metaCell}><T style={s.metaL}>{tr('Xác nhận lúc')}</T><T style={s.metaV}>{hhmm(a.confirmed_at)}</T></View>
            <View style={[s.metaCell, s.metaMid]}><T style={s.metaL}>{tr('Thời gian')}</T><T style={s.metaV}>{fromNow(tr, a.confirmed_at)}</T></View>
            <View style={s.metaCell}><T style={s.metaL}>{tr('Độ tin cậy')}</T><T style={s.metaV}>{a.probability != null ? `${Math.round(a.probability * 100)}%` : '-'}</T></View>
          </View>
          {a.has_snapshot && <Image source={{ uri: authUrl(`/api/alerts/${a.id}/snapshot`) }} style={s.snap} resizeMode="contain" />}
          {alarms.length > 1 && <T style={s.more}>{tr('+{n} cảnh báo khác đang chờ', { n: alarms.length - 1 })}</T>}
        </View>
        <View style={{ gap: 10 }}>
          <Button title={user?.role === 'viewer' ? tr('Tôi đang đến') : tr('Nhận xử lý')} icon={user?.role === 'viewer' ? 'walk' : 'checkmark-circle'} onPress={() => void ack()} loading={busy} style={s.ackBtn} color="#be123c" />
          <Button title={tr('Xem chi tiết')} kind="ghost" onPress={() => { dismiss(a.id); router.push(`/alert/${a.id}`) }} color="#fff" style={{ borderColor: 'rgba(255,255,255,.4)', borderWidth: 1 }} />
        </View>
      </View>
    </Modal>
  )
}

const s = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: '#be123c', paddingHorizontal: 22, justifyContent: 'space-between' },
  iconBox: { width: 120, height: 120, alignItems: 'center', justifyContent: 'center', marginTop: 20 },
  ring: { position: 'absolute', width: 96, height: 96, borderRadius: 48, borderWidth: 3, borderColor: '#fff' },
  icon: { width: 96, height: 96, borderRadius: 48, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  title: { fontFamily: FONT.extrabold, fontSize: 28, color: '#fff', letterSpacing: 0.5 },
  sub: { fontFamily: FONT.medium, fontSize: 16, color: 'rgba(255,255,255,.9)', textAlign: 'center' },
  meta: { flexDirection: 'row', backgroundColor: 'rgba(0,0,0,.18)', borderRadius: 14, alignSelf: 'stretch' },
  metaCell: { flex: 1, padding: 12, alignItems: 'center' },
  metaMid: { borderLeftWidth: 1, borderRightWidth: 1, borderColor: 'rgba(255,255,255,.15)' },
  metaL: { fontFamily: FONT.regular, fontSize: 12, color: 'rgba(255,255,255,.75)' },
  metaV: { fontFamily: FONT.bold, fontSize: 15, color: '#fff', marginTop: 2 },
  snap: { width: '100%', aspectRatio: 1.5, borderRadius: 12, backgroundColor: '#0b0d12' },
  more: { fontFamily: FONT.semibold, color: '#fff' },
  ackBtn: { backgroundColor: '#fff', borderColor: '#fff' },
})
