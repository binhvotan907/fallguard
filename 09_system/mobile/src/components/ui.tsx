import { Ionicons } from '@expo/vector-icons'
import * as Haptics from 'expo-haptics'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ComponentProps, type ReactNode } from 'react'
import {
  ActivityIndicator, Animated, Easing, KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, Text, TextInput, View,
  type StyleProp, type TextProps, type TextStyle, type ViewStyle,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg'
import { STATUS } from '../lib/format'
import { useT } from '../lib/prefs'
import { FONT, useTheme, type Theme } from '../lib/theme'
import type { AlertStatus } from '../lib/types'

export type IconName = ComponentProps<typeof Ionicons>['name']
export type Tone = 'danger' | 'warning' | 'primary' | 'success' | 'muted'

type Variant = 'display' | 'title' | 'h2' | 'h3' | 'body' | 'label' | 'small' | 'tiny' | 'num'
const V: Record<Variant, TextStyle> = {
  display: { fontFamily: FONT.bold, fontSize: 32, letterSpacing: -0.9, lineHeight: 38 },
  title: { fontFamily: FONT.bold, fontSize: 26, letterSpacing: -0.6, lineHeight: 32 },
  h2: { fontFamily: FONT.bold, fontSize: 19, letterSpacing: -0.3 },
  h3: { fontFamily: FONT.semibold, fontSize: 15.5, letterSpacing: -0.1 },
  body: { fontFamily: FONT.regular, fontSize: 15, lineHeight: 21 },
  label: { fontFamily: FONT.semibold, fontSize: 13.5 },
  small: { fontFamily: FONT.regular, fontSize: 12.5, lineHeight: 17 },
  tiny: { fontFamily: FONT.semibold, fontSize: 11, letterSpacing: 0.7, textTransform: 'uppercase' },
  num: { fontFamily: FONT.bold, fontSize: 28, letterSpacing: -0.8 },
}

export function T({ v = 'body', color, style, ...p }: TextProps & { v?: Variant; color?: keyof Theme | string }) {
  const t = useTheme()
  const c = color ? ((t as Record<string, unknown>)[color] as string | undefined) ?? color : t.text
  return <Text {...p} style={[V[v], { color: c }, style]} />
}

export function Card({ children, style, onPress }: { children: ReactNode; style?: StyleProp<ViewStyle>; onPress?: () => void }) {
  const t = useTheme()
  const shadow = t.dark ? null : styles.shadow
  const body = <View style={[styles.card, shadow, { backgroundColor: t.surface, borderColor: t.border }, style]}>{children}</View>
  if (!onPress) return body
  return <Pressable onPress={onPress} style={({ pressed }) => ({ opacity: pressed ? 0.88 : 1, transform: [{ scale: pressed ? 0.985 : 1 }] })}>{body}</Pressable>
}

export function Dot({ color, live, size = 8 }: { color: string; live?: boolean; size?: number }) {
  const a = useRef(new Animated.Value(0)).current
  useEffect(() => {
    if (!live) return
    const loop = Animated.loop(Animated.timing(a, { toValue: 1, duration: 1800, easing: Easing.out(Easing.quad), useNativeDriver: true }))
    loop.start()
    return () => loop.stop()
  }, [live, a])
  return (
    <View style={{ width: size, height: size }}>
      {live && (
        <Animated.View style={{ position: 'absolute', width: size, height: size, borderRadius: size, borderWidth: 1.5, borderColor: color,
          opacity: a.interpolate({ inputRange: [0, 1], outputRange: [0.8, 0] }), transform: [{ scale: a.interpolate({ inputRange: [0, 1], outputRange: [0.8, 2.4] }) }] }} />
      )}
      <View style={{ width: size, height: size, borderRadius: size, backgroundColor: color }} />
    </View>
  )
}

export function toneColors(t: Theme, tone: Tone) {
  return { danger: [t.danger, t.dangerSoft], warning: [t.warning, t.warningSoft], primary: [t.primary, t.primarySoft], success: [t.success, t.successSoft], muted: [t.muted, t.surface3] }[tone] as [string, string]
}

export function StatusPill({ status }: { status: AlertStatus }) {
  const t = useTheme()
  const tr = useT()
  const s = STATUS[status]
  const [fg, bg] = toneColors(t, s.tone)
  return (
    <View style={[styles.pill, { backgroundColor: bg }]}>
      <Dot color={fg} size={6} live={status === 'confirmed' || status === 'suspected'} />
      <Text style={{ fontFamily: FONT.semibold, fontSize: 12, color: fg }}>{tr(s.label)}</Text>
    </View>
  )
}

export function Button({ title, onPress, kind = 'default', icon, loading, disabled, style, color, size = 'md' }: {
  title: string; onPress: () => void; kind?: 'primary' | 'danger' | 'default' | 'ghost'; icon?: IconName; loading?: boolean; disabled?: boolean
  style?: StyleProp<ViewStyle>; color?: string; size?: 'md' | 'sm'
}) {
  const t = useTheme()
  const bg = kind === 'primary' ? t.primary : kind === 'danger' ? t.danger : kind === 'ghost' ? 'transparent' : t.surface
  const fg = color ?? (kind === 'primary' || kind === 'danger' ? '#fff' : t.text)
  return (
    <Pressable disabled={disabled || loading} onPress={() => { void Haptics.selectionAsync(); onPress() }} accessibilityRole="button" accessibilityLabel={title}
      style={({ pressed }) => [styles.btn, size === 'sm' && { height: 38, borderRadius: 10, paddingHorizontal: 12 },
        { backgroundColor: bg, borderColor: kind === 'default' ? t.borderStrong : 'transparent', opacity: disabled ? 0.45 : pressed ? 0.85 : 1, transform: [{ scale: pressed ? 0.97 : 1 }] }, style]}>
      {loading ? <ActivityIndicator color={fg} /> : icon ? <Ionicons name={icon} size={size === 'sm' ? 16 : 18} color={fg} /> : null}
      <Text style={{ fontFamily: FONT.semibold, fontSize: size === 'sm' ? 13.5 : 15, color: fg }} numberOfLines={1}>{title}</Text>
    </Pressable>
  )
}

export function FadeIn({ children, delay = 0, style }: { children: ReactNode; delay?: number; style?: StyleProp<ViewStyle> }) {
  const a = useRef(new Animated.Value(0)).current
  useEffect(() => {
    Animated.timing(a, { toValue: 1, duration: 420, delay, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start()
  }, [a, delay])
  return <Animated.View style={[{ opacity: a, transform: [{ translateY: a.interpolate({ inputRange: [0, 1], outputRange: [14, 0] }) }] }, style]}>{children}</Animated.View>
}

/** Khối xám nhấp nháy khi đang tải. */
export function Skeleton({ h = 14, w = '100%', r = 8, style }: { h?: number; w?: number | `${number}%`; r?: number; style?: StyleProp<ViewStyle> }) {
  const t = useTheme()
  const a = useRef(new Animated.Value(0.4)).current
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(a, { toValue: 1, duration: 650, useNativeDriver: true }), Animated.timing(a, { toValue: 0.4, duration: 650, useNativeDriver: true }),
    ]))
    loop.start()
    return () => loop.stop()
  }, [a])
  return <Animated.View style={[{ height: h, width: w, borderRadius: r, backgroundColor: t.surface3, opacity: a }, style]} />
}

export function Kpi({ icon, label, value, sub, tone = 'primary', alert, onPress, loading }: {
  icon: IconName; label: string; value: string | number; sub?: string; tone?: Tone; alert?: boolean; onPress?: () => void; loading?: boolean
}) {
  const t = useTheme()
  const [fg, bg] = toneColors(t, tone)
  return (
    <Card onPress={onPress} style={[{ padding: 14, gap: 6 }, alert && { borderColor: t.danger, backgroundColor: t.dangerSoft }]}>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
        <T v="small" color="muted" style={{ fontFamily: FONT.medium, flex: 1 }} numberOfLines={1}>{label}</T>
        <View style={[styles.kpiIcon, { backgroundColor: bg }]}><Ionicons name={icon} size={15} color={fg} /></View>
      </View>
      {loading ? <Skeleton h={28} w="55%" /> : <T v="num" color={alert ? t.danger : 'text'} numberOfLines={1}>{value}</T>}
      {sub ? <T v="small" color="faint" numberOfLines={1}>{sub}</T> : null}
    </Card>
  )
}

export function ProbBar({ p }: { p: number | null }) {
  const t = useTheme()
  if (p == null) return <T v="small" color="faint">-</T>
  const c = p >= 0.85 ? t.danger : p >= 0.65 ? t.warning : t.faint
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <View style={{ flex: 1, height: 6, borderRadius: 6, backgroundColor: t.surface3, overflow: 'hidden' }}>
        <View style={{ width: `${Math.round(p * 100)}%`, height: '100%', backgroundColor: c, borderRadius: 6 }} />
      </View>
      <T v="label">{Math.round(p * 100)}%</T>
    </View>
  )
}

export function Empty({ icon, title, sub, tone = 'success', action }: { icon: IconName; title: string; sub?: string; tone?: Tone; action?: ReactNode }) {
  const t = useTheme()
  const [fg, bg] = toneColors(t, tone)
  return (
    <View style={{ alignItems: 'center', paddingVertical: 32, gap: 8 }}>
      <View style={[styles.emptyIcon, { backgroundColor: bg }]}><Ionicons name={icon} size={24} color={fg} /></View>
      <T v="h3" style={{ textAlign: 'center' }}>{title}</T>
      {sub ? <T v="small" color="faint" style={{ textAlign: 'center', paddingHorizontal: 24 }}>{sub}</T> : null}
      {action}
    </View>
  )
}

/** Trạng thái lỗi có nút thử lại. */
export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  const tr = useT()
  return <Empty icon="cloud-offline-outline" tone="danger" title={tr('Không tải được dữ liệu')} sub={message}
    action={<Button title={tr('Thử lại')} icon="refresh" size="sm" onPress={onRetry} style={{ marginTop: 8 }} />} />
}

export function SectionTitle({ title, right }: { title: string; right?: ReactNode }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 24, marginBottom: 10 }}>
      <T v="tiny" color="faint">{title}</T>
      {right}
    </View>
  )
}

/** Ô chọn phân đoạn, nền trượt theo lựa chọn. */
export function Segmented<K extends string>({ value, options, onChange }: { value: K; options: { key: K; label: string; icon?: IconName }[]; onChange: (k: K) => void }) {
  const t = useTheme()
  const [w, setW] = useState(0)
  const idx = Math.max(0, options.findIndex((o) => o.key === value))
  const x = useRef(new Animated.Value(idx)).current
  useEffect(() => {
    Animated.spring(x, { toValue: idx, useNativeDriver: true, stiffness: 320, damping: 30, mass: 0.8 }).start()
  }, [idx, x])
  const seg = w / options.length
  return (
    <View onLayout={(e) => setW(e.nativeEvent.layout.width - 6)} style={{ flexDirection: 'row', backgroundColor: t.surface3, borderRadius: 11, padding: 3 }}>
      {seg > 0 && (
        <Animated.View style={{ position: 'absolute', top: 3, left: 3, bottom: 3, width: seg, borderRadius: 9, backgroundColor: t.dark ? t.borderStrong : t.surface,
          transform: [{ translateX: x.interpolate({ inputRange: [0, 1], outputRange: [0, seg] }) }], ...(t.dark ? {} : styles.shadow) }} />
      )}
      {options.map((o) => {
        const active = o.key === value
        return (
          <Pressable key={o.key} onPress={() => { void Haptics.selectionAsync(); onChange(o.key) }} accessibilityRole="button"
            style={{ flex: 1, height: 34, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 6 }}>
            {o.icon && <Ionicons name={o.icon} size={15} color={active ? t.text : t.faint} />}
            <Text style={{ fontFamily: FONT.semibold, fontSize: 13, color: active ? t.text : t.muted }} numberOfLines={1}>{o.label}</Text>
          </Pressable>
        )
      })}
    </View>
  )
}

/** Tiêu đề màn hình kiểu iOS (tiêu đề lớn + nút phụ bên phải). */
export function ScreenHeader({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 12 }}>
      <View style={{ flex: 1 }}>
        <T v="title" numberOfLines={1}>{title}</T>
        {sub ? <T v="small" color="faint" style={{ marginTop: 2 }} numberOfLines={1}>{sub}</T> : null}
      </View>
      {right}
    </View>
  )
}

/** Biểu đồ cột nhỏ (cột cao nhất tô đậm). */
export function MiniBars({ data, labels, color, height = 90 }: { data: number[]; labels: string[]; color: string; height?: number }) {
  const t = useTheme()
  const [w, setW] = useState(0)
  const max = Math.max(1, ...data)
  const gap = 8
  const bw = data.length ? (w - gap * (data.length - 1)) / data.length : 0
  return (
    <View onLayout={(e) => setW(e.nativeEvent.layout.width)}>
      {w > 0 && (
        <Svg width={w} height={height}>
          <Defs>
            <LinearGradient id="bar" x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor={color} stopOpacity="1" /><Stop offset="1" stopColor={color} stopOpacity="0.45" /></LinearGradient>
          </Defs>
          {data.map((v, i) => {
            const h = Math.max(3, (v / max) * (height - 4))
            return <Rect key={i} x={i * (bw + gap)} y={height - h} width={bw} height={h} rx={5} fill={v ? 'url(#bar)' : t.surface3} />
          })}
        </Svg>
      )}
      <View style={{ flexDirection: 'row', marginTop: 6 }}>
        {labels.map((l, i) => <T key={i} v="small" color="faint" style={{ flex: 1, textAlign: 'center', fontSize: 11 }}>{l}</T>)}
      </View>
    </View>
  )
}

/** Khung nhập dưới đáy (bottom sheet). */
export function Sheet({ visible, title, children, onClose }: { visible: boolean; title: string; children: ReactNode; onClose: () => void }) {
  const t = useTheme()
  const insets = useSafeAreaInsets()
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={{ flex: 1, backgroundColor: 'rgba(0,0,0,.4)' }} onPress={onClose} />
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={{ backgroundColor: t.surface, borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, paddingBottom: insets.bottom + 16, gap: 14 }}>
          <View style={{ alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: t.borderStrong, marginTop: -8 }} />
          <T v="h2">{title}</T>
          {children}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  )
}

export function Input({ value, onChange, placeholder, multiline }: { value: string; onChange: (v: string) => void; placeholder?: string; multiline?: boolean }) {
  const t = useTheme()
  const [focus, setFocus] = useState(false)
  return (
    <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor={t.faint} multiline={multiline}
      onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
      style={{ minHeight: multiline ? 88 : 46, borderRadius: 12, borderWidth: 1.5, borderColor: focus ? t.primary : t.borderStrong, paddingHorizontal: 14,
        paddingTop: multiline ? 12 : 0, color: t.text, fontFamily: FONT.regular, fontSize: 15, textAlignVertical: multiline ? 'top' : 'center', backgroundColor: t.surface }} />
  )
}

// ---------------------------------------------------------------- toast
interface ToastMsg { id: number; text: string; tone: Tone }
const ToastCtx = createContext<(text: string, tone?: Tone) => void>(() => {})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<ToastMsg | null>(null)
  const show = useCallback((text: string, tone: Tone = 'success') => setMsg({ id: Date.now(), text, tone }), [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {msg && <Toast key={msg.id} msg={msg} onDone={() => setMsg(null)} />}
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)

function Toast({ msg, onDone }: { msg: ToastMsg; onDone: () => void }) {
  const t = useTheme()
  const insets = useSafeAreaInsets()
  const a = useRef(new Animated.Value(0)).current
  useEffect(() => {
    void Haptics.notificationAsync(msg.tone === 'danger' ? Haptics.NotificationFeedbackType.Error : Haptics.NotificationFeedbackType.Success)
    Animated.sequence([
      Animated.spring(a, { toValue: 1, useNativeDriver: true, stiffness: 260, damping: 22 }),
      Animated.delay(2200),
      Animated.timing(a, { toValue: 0, duration: 220, useNativeDriver: true }),
    ]).start(onDone)
  }, [a, msg, onDone])
  const [fg] = toneColors(t, msg.tone)
  return (
    <Animated.View pointerEvents="none" style={{ position: 'absolute', left: 16, right: 16, top: insets.top + 8, opacity: a,
      transform: [{ translateY: a.interpolate({ inputRange: [0, 1], outputRange: [-30, 0] }) }] }}>
      <View style={[styles.toast, { backgroundColor: t.dark ? t.surface3 : '#111827' }]}>
        <Ionicons name={msg.tone === 'danger' ? 'close-circle' : 'checkmark-circle'} size={20} color={fg} />
        <Text style={{ flex: 1, color: '#fff', fontFamily: FONT.medium, fontSize: 14 }}>{msg.text}</Text>
      </View>
    </Animated.View>
  )
}

export const styles = StyleSheet.create({
  card: { borderRadius: 16, borderWidth: StyleSheet.hairlineWidth * 2, padding: 16 },
  shadow: { shadowColor: '#0f172a', shadowOpacity: 0.06, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, elevation: 1 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 9, height: 24, borderRadius: 999, alignSelf: 'flex-start' },
  btn: { height: 48, borderRadius: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 16, borderWidth: 1 },
  kpiIcon: { width: 28, height: 28, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  emptyIcon: { width: 52, height: 52, borderRadius: 16, alignItems: 'center', justifyContent: 'center', marginBottom: 4 },
  toast: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 12, borderRadius: 14,
    shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 16, shadowOffset: { width: 0, height: 8 } },
})
