import { Ionicons } from '@expo/vector-icons'
import { router } from 'expo-router'
import { Pressable, View } from 'react-native'
import { fromNow } from '../lib/format'
import { useT } from '../lib/prefs'
import { useTheme } from '../lib/theme'
import type { Alert, Camera } from '../lib/types'
import { Dot, StatusPill, T, toneColors } from './ui'

export function AlertRow({ a, last }: { a: Alert; last?: boolean }) {
  const t = useTheme()
  const tr = useT()
  const tone = a.status === 'confirmed' ? 'danger' : a.status === 'suspected' ? 'warning' : a.status === 'acknowledged' ? 'primary' : a.status === 'resolved' ? 'success' : 'muted'
  const [fg, bg] = toneColors(t, tone)
  return (
    <Pressable onPress={() => router.push(`/alert/${a.id}`)}
      style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, backgroundColor: pressed ? t.surface2 : 'transparent',
        borderBottomWidth: last ? 0 : 1, borderBottomColor: t.border })}>
      <View style={{ width: 38, height: 38, borderRadius: 11, backgroundColor: bg, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name={a.status === 'cancelled' ? 'remove-circle' : a.status === 'resolved' ? 'checkmark-circle' : 'alert-circle'} size={20} color={fg} />
      </View>
      <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
        <T v="h3" numberOfLines={1}>{a.camera.name}</T>
        <T v="small" color="faint" numberOfLines={1}>{a.camera.location ? `${a.camera.location} - ` : ''}{fromNow(tr, a.onset_at)}</T>
      </View>
      <StatusPill status={a.status} />
    </Pressable>
  )
}

export function cameraTone(c: Camera, tr: (s: string) => string): ['ok' | 'err' | 'off', string] {
  if (!c.enabled) return ['off', tr('Đã tắt')]
  if (c.status === 'online') return ['ok', `${tr('Trực tuyến')}${c.fps ? ` - ${c.fps.toFixed(1)} FPS` : ''}`]
  if (c.status === 'error') return ['err', tr('Lỗi')]
  return ['off', tr('Mất kết nối')]
}

export function CameraStatusText({ c }: { c: Camera }) {
  const t = useTheme()
  const tr = useT()
  const [k, text] = cameraTone(c, tr)
  const color = k === 'ok' ? t.success : k === 'err' ? t.danger : t.faint
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 7 }}>
      <Dot color={color} live={k === 'ok'} />
      <T v="small" color={k === 'ok' ? 'text2' : color}>{text}</T>
    </View>
  )
}
