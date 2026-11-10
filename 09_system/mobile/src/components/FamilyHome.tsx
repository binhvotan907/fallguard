import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { router } from 'expo-router'
import { useState } from 'react'
import { Linking, Pressable, RefreshControl, ScrollView, StyleSheet, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fromNow, hhmm } from '../lib/format'
import { useT } from '../lib/prefs'
import { FONT, useTheme, type Theme } from '../lib/theme'
import type { FamilyCamera, FamilyHome as Home, FamilyState } from '../lib/types'
import { ConnectionBanner } from './ConnectionBanner'
import { Button, Card, Dot, Empty, ErrorState, FadeIn, Input, Skeleton, T, useToast, type IconName } from './ui'

const STATE: Record<FamilyState, { label: string; icon: IconName; tone: (t: Theme) => [string, string] }> = {
  normal: { label: 'Bình thường', icon: 'checkmark-circle', tone: (t) => [t.success, t.successSoft] },
  empty: { label: 'Không có ai trong phòng', icon: 'person-outline', tone: (t) => [t.muted, t.surface2] },
  idle: { label: 'Đang theo dõi', icon: 'heart-outline', tone: (t) => [t.primary, t.primarySoft] },
  suspected: { label: 'Đang kiểm tra cử động', icon: 'pulse', tone: (t) => [t.warning, t.warningSoft] },
  fallen: { label: 'TÉ NGÃ', icon: 'alert-circle', tone: (t) => [t.danger, t.dangerSoft] },
  offline: { label: 'Mất kết nối', icon: 'cloud-offline-outline', tone: (t) => [t.muted, t.surface2] },
}

const age = (y: number | null | undefined) => (y ? new Date().getFullYear() - y : null)
const call = (n: string) => void Linking.openURL(`tel:${n.replace(/\s+/g, '')}`)

export function RedeemBox({ onDone }: { onDone?: () => void }) {
  const tr = useT()
  const qc = useQueryClient()
  const toast = useToast()
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try {
      const r = await post<{ added: string[] }>('/api/invites/redeem', { code })
      toast(tr('Đã thêm: {n}', { n: r.added.join(', ') || tr('(đã có sẵn)') }))
      setCode('')
      void qc.invalidateQueries()
      onDone?.()
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
    } finally {
      setBusy(false)
    }
  }
  return (
    <View style={{ gap: 10, alignSelf: 'stretch' }}>
      <Input value={code} onChange={(v) => setCode(v.toUpperCase())} placeholder={tr('Mã mời, ví dụ ABCD-2345')} />
      <Button title={tr('Thêm camera')} kind="primary" icon="key-outline" onPress={() => void go()} loading={busy} disabled={!code} />
    </View>
  )
}

function FamilyCard({ c }: { c: FamilyCamera }) {
  const t = useTheme()
  const tr = useT()
  const qc = useQueryClient()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const st = STATE[c.state]
  const [fg, bg] = st.tone(t)
  const p = c.profile
  const a = c.open_alert
  const ack = async () => {
    if (!a) return
    setBusy(true)
    try {
      await post(`/api/alerts/${a.id}/acknowledge`)
      toast(tr('Đã báo mọi người: bạn đang đến hỗ trợ'))
      void qc.invalidateQueries({ queryKey: ['family'] })
    } catch (e) {
      toast((e as Error).message, 'danger')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card style={[{ gap: 12 }, c.state === 'fallen' && { borderColor: t.danger, borderWidth: 2 }]}>
      <View style={s.row}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <T v="h3" numberOfLines={1}>{c.name}</T>
          <T v="small" color="muted" numberOfLines={1}>{c.location ?? tr('Chưa ghi vị trí')}</T>
        </View>
        <View style={[s.pill, { backgroundColor: bg }]}>
          <Ionicons name={st.icon} size={14} color={fg} />
          <T v="small" color={fg} style={{ fontFamily: FONT.semibold }}>{tr(st.label)}</T>
        </View>
      </View>

      {a && c.state === 'fallen' && (
        <View style={[s.alert, { backgroundColor: t.dangerSoft, borderColor: t.danger }]}>
          <View style={s.row}>
            <Ionicons name="alert-circle" size={22} color={t.danger} />
            <View style={{ flex: 1 }}>
              <T v="label" color={t.danger}>{tr('Phát hiện té ngã lúc {h}', { h: hhmm(a.onset_at) })}</T>
              <T v="small" color={t.danger}>{a.acknowledged_by ? tr('{n} đang đến hỗ trợ', { n: a.acknowledged_by }) : tr('Chưa có ai nhận xử lý')}</T>
            </View>
          </View>
          {!a.acknowledged_by
            ? <Button title={tr('Tôi đang đến')} icon="walk" kind="primary" color="#be123c" onPress={() => void ack()} loading={busy} />
            : <Button title={tr('Xem cảnh báo')} kind="ghost" onPress={() => router.push(`/alert/${a.id}`)} />}
        </View>
      )}

      <Pressable onPress={() => router.push(`/profile/${c.id}`)} style={[s.person, { backgroundColor: t.surface2 }]}>
        <View style={[s.avatar, { backgroundColor: t.primarySoft }]}>
          {p?.person_name
            ? <T v="label" color="primary" style={{ fontFamily: FONT.bold, fontSize: 16 }}>{p.person_name.split(' ').pop()?.[0]?.toUpperCase()}</T>
            : <Ionicons name="id-card-outline" size={18} color={t.primary} />}
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          {p?.person_name ? <>
            <T v="label">{p.person_name}{age(p.birth_year) ? <T v="small" color="muted">{` - ${tr('{n} tuổi', { n: age(p.birth_year)! })}`}</T> : null}</T>
            {p.address ? <T v="small" color="muted" numberOfLines={1}>{p.address}</T> : null}
          </> : <T v="small" color="muted">{tr('Thêm hồ sơ người được chăm sóc để hiện trên màn hình báo động')}</T>}
        </View>
        {p?.phone ? <Ionicons name="call" size={20} color={t.success} onPress={() => call(p.phone!)} /> : <Ionicons name="chevron-forward" size={18} color={t.faint} />}
      </Pressable>

      <View style={s.facts}>
        <T v="small" color="muted"><Ionicons name="time-outline" size={12} /> {tr('Lần ngã gần nhất')}: <T v="small" style={{ fontFamily: FONT.semibold }}>{c.last_fall_at ? fromNow(tr, c.last_fall_at) : tr('chưa có')}</T></T>
        <T v="small" color="muted"><Ionicons name="calendar-outline" size={12} /> {tr('7 ngày qua')}: <T v="small" style={{ fontFamily: FONT.semibold }}>{tr('{n} lần', { n: c.falls_7d })}</T></T>
        <T v="small" color="muted"><Ionicons name="people-outline" size={12} /> {tr('{n} người theo dõi', { n: c.members.length })}</T>
      </View>

      <View style={s.actions}>
        <Button title={p?.emergency_number ? tr('Trực tiếp') : tr('Xem trực tiếp')} icon="videocam-outline" size="sm" onPress={() => router.push(`/camera/${c.id}`)} style={{ flex: 1 }} />
        <Button title={tr('Hồ sơ')} icon="id-card-outline" size="sm" onPress={() => router.push(`/profile/${c.id}`)} style={{ flex: 1 }} />
        {p?.emergency_number ? <Button title={p.emergency_number} icon="medkit-outline" size="sm" onPress={() => call(p.emergency_number)} color={t.danger} /> : null}
      </View>
    </Card>
  )
}

export function FamilyHome() {
  const t = useTheme()
  const tr = useT()
  const insets = useSafeAreaInsets()
  const { user } = useAuth()
  const [refreshing, setRefreshing] = useState(false)
  const q = useQuery({ queryKey: ['family'], queryFn: () => get<Home>('/api/family/home'), refetchInterval: 10000 })
  const list = q.data?.cameras ?? []
  const falling = list.filter((c) => c.state === 'fallen')
  const refresh = async () => { setRefreshing(true); await q.refetch(); setRefreshing(false) }

  return (
    <ScrollView style={{ flex: 1, backgroundColor: t.bg }} contentContainerStyle={{ padding: 16, paddingTop: insets.top + 12, gap: 14, paddingBottom: 32 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} tintColor={t.primary} />}>
      <FadeIn>
        <T v="small" color="muted">{tr('Gia đình')}</T>
        <T v="display">{tr('Xin chào, {n}', { n: user?.full_name.split(' ').pop() ?? '' })}</T>
        <T v="body" color="muted" style={{ marginTop: 4 }}>{tr('Theo dõi người thân qua camera, cảnh báo ngay khi có té ngã.')}</T>
      </FadeIn>
      <ConnectionBanner />
      {falling.length > 0 && (
        <View style={[s.banner, { backgroundColor: t.danger }]}>
          <Dot color="#fff" live />
          <T v="label" color="#fff" style={{ flex: 1 }}>{tr('Đang có té ngã cần hỗ trợ')}: {falling.map((c) => c.name).join(', ')}</T>
        </View>
      )}
      {q.error ? <ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} />
        : q.isLoading ? <Card style={{ gap: 10 }}><Skeleton h={18} w="50%" /><Skeleton h={60} /><Skeleton h={14} w="70%" /></Card>
        : list.length === 0 ? (
          <Card style={{ gap: 14, alignItems: 'center' }}>
            <Empty icon="videocam-outline" tone="primary" title={tr('Bạn chưa theo dõi camera nào')}
              sub={tr('Nhập mã mời do người lắp đặt hoặc người nhà gửi để bắt đầu theo dõi.')} />
            <RedeemBox />
          </Card>
        ) : list.map((c, i) => <FadeIn key={c.id} delay={i * 60}><FamilyCard c={c} /></FadeIn>)}
      {list.length > 0 && (
        <T v="small" color="faint" style={{ textAlign: 'center', paddingHorizontal: 12 }}>
          {tr('Khi có té ngã, mọi người nhà nhận báo động. Nếu sau 2 phút chưa ai bấm "Tôi đang đến", hệ thống sẽ báo lại.')}
        </T>
      )}
    </ScrollView>
  )
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999 },
  alert: { borderWidth: 1, borderRadius: 12, padding: 12, gap: 10 },
  person: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 12 },
  avatar: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  facts: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  actions: { flexDirection: 'row', gap: 8 },
  banner: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, borderRadius: 12 },
})
