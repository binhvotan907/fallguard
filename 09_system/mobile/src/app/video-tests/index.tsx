import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import * as ImagePicker from 'expo-image-picker'
import { router, Stack } from 'expo-router'
import { useState } from 'react'
import { Pressable, RefreshControl, ScrollView, View } from 'react-native'
import { Button, Card, Empty, FadeIn, Kpi, Segmented, Sheet, Skeleton, T, useToast } from '../../components/ui'
import { get, upload } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { fromNow } from '../../lib/format'
import { useT } from '../../lib/prefs'
import { FONT, useTheme } from '../../lib/theme'
import type { VideoLabel, VideoSummary, VideoTest } from '../../lib/types'
import { fmtSec, LABEL, pct, ResultPill } from '../../components/videoTest'

interface Picked { uri: string; name: string; type: string; size?: number; duration?: number; file?: Blob }

export default function VideoTestsScreen() {
  const t = useTheme()
  const tr = useT()
  const toast = useToast()
  const qc = useQueryClient()
  const { user } = useAuth()
  const admin = user?.role === 'admin'
  const [filter, setFilter] = useState<'all' | VideoLabel>('all')
  const [sheet, setSheet] = useState(false)
  const [picked, setPicked] = useState<Picked[]>([])
  const [label, setLabel] = useState<VideoLabel>('fall')
  const [prog, setProg] = useState<Record<number, number>>({})
  const [busy, setBusy] = useState(false)
  const list = useQuery({ queryKey: ['video-tests', 'list'], queryFn: () => get<VideoTest[]>('/api/video-tests'),
    refetchInterval: (q) => (q.state.data ?? []).some((v) => v.status === 'queued' || v.status === 'processing') ? 3000 : 20000 })
  const sum = useQuery({ queryKey: ['video-tests', 'summary'], queryFn: () => get<VideoSummary>('/api/video-tests/summary'), refetchInterval: 10000 })
  const s = sum.data
  const rows = (list.data ?? []).filter((v) => filter === 'all' || v.label === filter)

  const pick = async () => {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync()
    if (!perm.granted) { toast(tr('Cần quyền truy cập thư viện ảnh để chọn video'), 'danger'); return }
    const r = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ['videos'], allowsMultipleSelection: true, selectionLimit: 10, quality: 1,
      // iOS: xuất H.264 (thay vì HEVC) để máy chủ / trình duyệt nào cũng đọc được
      preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
    })
    if (r.canceled) return
    setPicked(r.assets.map((a, i) => ({
      uri: a.uri, name: a.fileName ?? `video_${Date.now()}_${i}.mp4`, type: a.mimeType ?? 'video/mp4', size: a.fileSize ?? undefined,
      duration: a.duration ? a.duration / 1000 : undefined, file: (a as { file?: Blob }).file,
    })))
  }

  const send = async () => {
    setBusy(true)
    let ok = 0
    for (let i = 0; i < picked.length; i++) {
      try {
        await upload('/api/video-tests', picked[i], { label, analysis_fps: '10' }, (p) => setProg((x) => ({ ...x, [i]: p })))
        ok++
      } catch (e) {
        toast(`${picked[i].name}: ${tr((e as Error).message)}`, 'danger')
      }
    }
    setBusy(false)
    if (ok) toast(tr('Đã tải {n} video lên - worker sẽ xử lý lần lượt', { n: ok }))
    setPicked([]); setProg({}); setSheet(false)
    void qc.invalidateQueries({ queryKey: ['video-tests'] })
  }

  return (
    <View style={{ flex: 1, backgroundColor: t.bg }}>
      <Stack.Screen options={{ title: tr('Kiểm thử video'), headerRight: admin ? () => (
        <Pressable onPress={() => setSheet(true)} hitSlop={10} accessibilityLabel={tr('Tải video lên')}><Ionicons name="cloud-upload-outline" size={22} color={t.primary} /></Pressable>) : undefined }} />
      <ScrollView contentContainerStyle={{ padding: 18, paddingBottom: 40, gap: 12 }}
        refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => { void list.refetch(); void sum.refetch() }} tintColor={t.primary} />}>
        <T v="small" color="muted">{tr('Tải video té ngã và sinh hoạt bình thường lên để chạy đúng mô hình đang triển khai, xem từng sự kiện và đo độ chính xác.')}</T>
        <View style={{ flexDirection: 'row', gap: 12 }}>
          <View style={{ flex: 1 }}><Kpi icon="checkmark-circle" tone="success" label={tr('Phát hiện té ngã')} loading={!s} value={s ? pct(s.falls_detected, s.falls_total) : '-'}
            sub={s ? `${s.falls_detected}/${s.falls_total} video` : undefined} /></View>
          <View style={{ flex: 1 }}><Kpi icon="warning" tone="warning" label={tr('Báo nhầm khi sinh hoạt')} loading={!s} value={s ? pct(s.adl_alarmed, s.adl_total) : '-'}
            sub={s ? (s.false_alarms_per_hour != null ? tr('{r} lần / giờ', { r: s.false_alarms_per_hour }) : `${s.adl_alarmed}/${s.adl_total} video`) : undefined} /></View>
        </View>
        <Segmented<'all' | VideoLabel> value={filter} onChange={setFilter} options={[
          { key: 'all', label: tr('Tất cả') }, { key: 'fall', label: tr('Té ngã') }, { key: 'adl', label: tr('Sinh hoạt') },
        ]} />
        {list.isLoading ? [0, 1, 2].map((i) => <Skeleton key={i} h={72} r={14} />)
          : rows.length === 0 ? (
            <Empty icon="film-outline" tone="primary" title={tr('Chưa có video kiểm thử')}
              sub={admin ? tr('Bấm biểu tượng tải lên ở góc trên để chọn video từ thư viện.') : undefined}
              action={admin ? <Button title={tr('Tải video lên')} icon="cloud-upload-outline" kind="primary" size="sm" onPress={() => setSheet(true)} style={{ marginTop: 8 }} /> : undefined} />
          ) : rows.map((v, i) => (
            <FadeIn key={v.id} delay={Math.min(i, 8) * 40}>
              <Card onPress={() => router.push(`/video-tests/${v.id}`)} style={{ gap: 8 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <View style={{ width: 36, height: 36, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: v.label === 'fall' ? t.dangerSoft : t.primarySoft }}>
                    <Ionicons name={v.label === 'fall' ? 'body' : 'walk'} size={18} color={v.label === 'fall' ? t.danger : t.primary} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <T v="label" numberOfLines={1}>{v.name}</T>
                    <T v="small" color="faint">{tr(LABEL[v.label])} - {fmtSec(v.duration_s)} - {fromNow(tr, v.created_at)}</T>
                  </View>
                  {v.correct != null && <Ionicons name={v.correct ? 'checkmark-circle' : 'close-circle'} size={22} color={v.correct ? t.success : t.danger} />}
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <ResultPill v={v} />
                  {v.first_confirmed_t != null && <T v="small" color="muted">{tr('cảnh báo lúc {s}', { s: fmtSec(v.first_confirmed_t) })}</T>}
                </View>
              </Card>
            </FadeIn>
          ))}
      </ScrollView>

      <Sheet visible={sheet} title={tr('Tải video kiểm thử')} onClose={() => !busy && setSheet(false)}>
        <Button title={picked.length ? tr('Đã chọn {n} video - chọn lại', { n: picked.length }) : tr('Chọn video từ thư viện')} icon="images-outline" onPress={() => void pick()} disabled={busy} />
        {picked.map((p, i) => (
          <View key={i} style={{ gap: 4 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
              <T v="small" numberOfLines={1} style={{ flex: 1 }}>{p.name}</T>
              <T v="small" color="faint">{p.duration ? fmtSec(p.duration) : ''}{p.size ? ` - ${(p.size / 1048576).toFixed(1)} MB` : ''}</T>
            </View>
            {prog[i] != null && (
              <View style={{ height: 4, borderRadius: 4, backgroundColor: t.surface3, overflow: 'hidden' }}>
                <View style={{ width: `${Math.round(prog[i] * 100)}%`, height: '100%', backgroundColor: t.primary }} />
              </View>
            )}
          </View>
        ))}
        <T v="label">{tr('Nhãn của các video này')}</T>
        <Segmented<VideoLabel> value={label} onChange={setLabel} options={[
          { key: 'fall', label: tr('Có té ngã') }, { key: 'adl', label: tr('Sinh hoạt') }, { key: 'unknown', label: tr('Chưa rõ') },
        ]} />
        <T v="small" color="faint">{tr('Nên quay ngang, thấy toàn thân. Video chỉ lưu trên máy chủ của bạn, kết quả không tạo cảnh báo thật.')}</T>
        <Button title={tr('Tải lên {n} video', { n: picked.length })} kind="primary" icon="cloud-upload" loading={busy} disabled={!picked.length} onPress={() => void send()} />
      </Sheet>
    </View>
  )
}
