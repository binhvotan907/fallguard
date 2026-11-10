import { Ionicons } from '@expo/vector-icons'
import { useQuery } from '@tanstack/react-query'
import Constants from 'expo-constants'
import { router } from 'expo-router'
import { useState } from 'react'
import { Alert as RNAlert, Pressable, ScrollView, Switch, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { RedeemBox } from '../../components/FamilyHome'
import { InviteSheet } from '../../components/InviteSheet'
import { Button, Card, Dot, ScreenHeader, SectionTitle, Segmented, Sheet, T, useToast, type IconName } from '../../components/ui'
import { get, patch } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { ROLE } from '../../lib/format'
import { usePrefs, type Lang, type ThemePref } from '../../lib/prefs'
import { useRealtime } from '../../lib/realtime'
import { FONT, useTheme } from '../../lib/theme'
import type { Overview } from '../../lib/types'

function Row({ icon, title, sub, right, last, tint, onPress }: { icon: IconName; title: string; sub?: string; right?: React.ReactNode; last?: boolean; tint?: string; onPress?: () => void }) {
  const t = useTheme()
  return (
    <Pressable onPress={onPress} disabled={!onPress} style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, borderBottomWidth: last ? 0 : 1, borderBottomColor: t.border }}>
      <View style={{ width: 32, height: 32, borderRadius: 9, backgroundColor: tint ? `${tint}22` : t.surface3, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name={icon} size={17} color={tint ?? t.muted} />
      </View>
      <View style={{ flex: 1 }}>
        <T v="label">{title}</T>
        {sub ? <T v="small" color="faint">{sub}</T> : null}
      </View>
      {right}
    </Pressable>
  )
}

export default function Settings() {
  const t = useTheme()
  const { t: tr, lang, setLang, themePref, setThemePref } = usePrefs()
  const insets = useSafeAreaInsets()
  const toast = useToast()
  const { user, server, logout, refresh } = useAuth()
  const { state, pushStatus } = useRealtime()
  const [busy, setBusy] = useState(false)
  const [inviteOpen, setInviteOpen] = useState(false)
  const [redeemOpen, setRedeemOpen] = useState(false)
  const { data: ov } = useQuery({ queryKey: ['overview'], queryFn: () => get<Overview>('/api/stats/overview') })
  if (!user) return null

  const toggle = async (k: 'notify_push' | 'notify_suspected', v: boolean) => {
    setBusy(true)
    try {
      await patch('/api/auth/me', { [k]: v })
      await refresh()
      toast(tr('Đã lưu cài đặt'))
    } catch (e) {
      toast((e as Error).message, 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <ScrollView style={{ backgroundColor: t.bg }} contentContainerStyle={{ padding: 18, paddingTop: insets.top + 12, paddingBottom: 40 }}>
      <ScreenHeader title={tr('Cài đặt')} />
      <Card style={{ marginTop: 16, flexDirection: 'row', alignItems: 'center', gap: 14 }}>
        <View style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: t.primary, alignItems: 'center', justifyContent: 'center' }}>
          <T style={{ fontFamily: FONT.bold, fontSize: 22, color: '#fff' }}>{(user.full_name.split(' ').pop()?.[0] ?? '?').toUpperCase()}</T>
        </View>
        <View style={{ flex: 1 }}>
          <T v="h2" numberOfLines={1}>{user.full_name}</T>
          <T v="small" color="faint" numberOfLines={1}>{user.email}</T>
          <View style={{ alignSelf: 'flex-start', marginTop: 6, paddingHorizontal: 8, height: 22, borderRadius: 6, justifyContent: 'center', backgroundColor: t.primarySoft }}>
            <T v="small" color="primary" style={{ fontFamily: FONT.semibold }}>{tr(ROLE[user.role])}</T>
          </View>
        </View>
      </Card>

      <SectionTitle title={tr('Người nhà')} />
      <Card style={{ paddingVertical: 4 }}>
        <Row icon="person-add" tint={t.success} title={tr('Mời người nhà theo dõi')} sub={tr('Tạo mã mời cho camera bạn đang theo dõi')}
          right={<Ionicons name="chevron-forward" size={18} color={t.faint} />} onPress={() => setInviteOpen(true)} />
        <Row icon="key" tint={t.primary} title={tr('Nhập mã mời')} sub={tr('Thêm camera vào tài khoản này')}
          right={<Ionicons name="chevron-forward" size={18} color={t.faint} />} onPress={() => setRedeemOpen(true)} last />
      </Card>
      <InviteSheet visible={inviteOpen} onClose={() => setInviteOpen(false)} />
      <Sheet visible={redeemOpen} title={tr('Nhập mã mời')} onClose={() => setRedeemOpen(false)}>
        <RedeemBox onDone={() => setRedeemOpen(false)} />
      </Sheet>

      <SectionTitle title={tr('Giao diện')} />
      <Card style={{ gap: 14 }}>
        <View style={{ gap: 8 }}>
          <T v="label" color="text2">{tr('Chế độ hiển thị')}</T>
          <Segmented<ThemePref> value={themePref} onChange={setThemePref} options={[
            { key: 'system', label: tr('Hệ thống'), icon: 'phone-portrait-outline' }, { key: 'light', label: tr('Sáng'), icon: 'sunny-outline' }, { key: 'dark', label: tr('Tối'), icon: 'moon-outline' },
          ]} />
        </View>
        <View style={{ gap: 8 }}>
          <T v="label" color="text2">{tr('Ngôn ngữ')}</T>
          <Segmented<Lang> value={lang} onChange={setLang} options={[{ key: 'vi', label: 'Tiếng Việt' }, { key: 'en', label: 'English' }]} />
        </View>
      </Card>

      <SectionTitle title={tr('Thông báo')} />
      <Card style={{ paddingVertical: 4 }}>
        <Row icon="notifications" tint={t.danger} title={tr('Nhận cảnh báo té ngã')} sub={tr('Báo động và thông báo khi phát hiện té ngã')}
          right={<Switch value={user.notify_push} disabled={busy} onValueChange={(v) => void toggle('notify_push', v)} trackColor={{ true: t.primary }} />} />
        <Row icon="warning" tint={t.warning} title={tr('Báo cả khi “nghi ngã”')} sub={tr('Sớm hơn 1,5 giây nhưng có thể là báo nhầm')}
          right={<Switch value={user.notify_suspected} disabled={busy} onValueChange={(v) => void toggle('notify_suspected', v)} trackColor={{ true: t.primary }} />} />
        <Row icon="phone-portrait" tint={t.primary} title={tr('Thông báo trên máy này')} sub={tr(pushStatus.key, pushStatus.vars)} last />
      </Card>

      {(user.role === 'admin' || user.role === 'operator') && (
        <>
          <SectionTitle title="MLOps" />
          <Card style={{ paddingVertical: 4 }} onPress={() => router.push('/video-tests')}>
            <Row icon="film" tint={t.violet} title={tr('Kiểm thử video')} sub={tr('Tải video té ngã / sinh hoạt lên để kiểm tra mô hình')}
              right={<Ionicons name="chevron-forward" size={18} color={t.faint} />} last />
          </Card>
        </>
      )}

      <SectionTitle title={tr('Kết nối')} />
      <Card style={{ paddingVertical: 4 }}>
        <Row icon="server" tint={t.cyan} title={tr('Máy chủ')} sub={server} />
        <Row icon="pulse" tint={t.success} title={tr('Kênh realtime')} sub={state === 'open' ? tr('Đang nhận sự kiện tức thì') : tr('Đang kết nối lại...')}
          right={<Dot color={state === 'open' ? t.success : t.warning} live />} last />
      </Card>

      <SectionTitle title={tr('Thông tin')} />
      <Card style={{ paddingVertical: 4 }}>
        <Row icon="information-circle" title={tr('Phiên bản ứng dụng')} sub={`FallGuard ${Constants.expoConfig?.version ?? '1.0.0'}`} />
        <Row icon="hardware-chip" title={tr('Mô hình đang chạy')} sub={ov?.model_version ?? '-'} />
        <Row icon="school" title={tr('Khóa luận tốt nghiệp')} sub={tr('Ngành Khoa học dữ liệu - Trường Đại học Công nghiệp TP.HCM')} last />
      </Card>

      <Button title={tr('Đăng xuất')} icon="log-out-outline" color={t.danger} style={{ marginTop: 26 }}
        onPress={() => RNAlert.alert(tr('Đăng xuất'), tr('Bạn sẽ không nhận cảnh báo trên máy này cho tới khi đăng nhập lại.'), [
          { text: tr('Hủy'), style: 'cancel' }, { text: tr('Đăng xuất'), style: 'destructive', onPress: () => void logout() },
        ])} />
    </ScrollView>
  )
}
