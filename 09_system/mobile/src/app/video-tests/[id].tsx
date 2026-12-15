import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { router, Stack, useLocalSearchParams } from 'expo-router'
import { useVideoPlayer, VideoView } from 'expo-video'
import { useMemo, useState } from 'react'
import { ActivityIndicator, Pressable, ScrollView, View } from 'react-native'
import { RNAlert } from '../../lib/alert'
import Svg, { Line, Polyline, Rect } from 'react-native-svg'
import { Button, Card, SectionTitle, Segmented, T, useToast } from '../../components/ui'
import { authUrl, del, get, patch, post } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useT } from '../../lib/prefs'
import { FONT, useTheme } from '../../lib/theme'
import type { VideoLabel, VideoTest } from '../../lib/types'
import { fmtSec, LABEL, ResultPill } from '../../components/videoTest'

const EV = { suspected: 'Nghi ngã', confirmed: 'Xác nhận té ngã', cancelled: 'Tự hủy', cleared: 'Đã đứng dậy' } as const

function ProbChart({ series, thr, events, onSeek }: { series: [number, number | null][]; thr: number; events: { t: number; kind: string }[]; onSeek: (t: number) => void }) {
  const t = useTheme()
  const [w, setW] = useState(0)
  const h = 120
  const end = series.length ? series[series.length - 1][0] : 1
  const x = (tt: number) => (tt / Math.max(end, 0.1)) * w
  const y = (p: number) => h - p * (h - 8) - 4
  const segs = useMemo(() => {   // tách đoạn khi không có người (null)
    const out: string[] = []
    let cur: string[] = []
    for (const [tt, p] of series) {
      if (p == null) { if (cur.length > 1) out.push(cur.join(' ')); cur = []; continue }
      cur.push(`${x(tt).toFixed(1)},${y(p).toFixed(1)}`)
    }
    if (cur.length > 1) out.push(cur.join(' '))
    return out
  }, [series, w]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Pressable onLayout={(e) => setW(e.nativeEvent.layout.width)} onPress={(e) => w && onSeek((e.nativeEvent.locationX / w) * end)}>
      {w > 0 && (
        <Svg width={w} height={h}>
          <Rect x={0} y={0} width={w} height={h} fill={t.surface2} rx={8} />
          {events.filter((e) => e.kind !== 'cleared').map((e, i) => (
            <Line key={i} x1={x(e.t)} x2={x(e.t)} y1={0} y2={h} stroke={e.kind === 'confirmed' ? t.danger : e.kind === 'suspected' ? t.warning : t.faint} strokeDasharray="3 3" strokeWidth={1.5} />
          ))}
          <Line x1={0} x2={w} y1={y(thr)} y2={y(thr)} stroke={t.danger} strokeDasharray="5 4" strokeWidth={1} />
          {segs.map((pts, i) => <Polyline key={i} points={pts} fill="none" stroke={t.primary} strokeWidth={2} />)}
        </Svg>
      )}
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 }}>
        <T v="small" color="faint">0 s</T><T v="small" color="faint">{fmtSec(end)}</T>
      </View>
    </Pressable>
  )
}

export default function VideoTestScreen() {
  const t = useTheme()
  const tr = useT()
  const toast = useToast()
  const qc = useQueryClient()
  const { user } = useAuth()
  const admin = user?.role === 'admin'
  const id = Number(useLocalSearchParams<{ id: string }>().id)
  const q = useQuery({ queryKey: ['video-tests', id], queryFn: () => get<VideoTest>(`/api/video-tests/${id}`),
    refetchInterval: (qq) => qq.state.data && (qq.state.data.status === 'queued' || qq.state.data.status === 'processing') ? 2500 : false })
  const player = useVideoPlayer({ uri: authUrl(`/api/video-tests/${id}/video`) }, (p) => { p.loop = false })
  const seek = (tt: number) => { player.currentTime = Math.max(0, tt); player.play() }
  const v = q.data
  if (!v) return <View style={{ flex: 1, backgroundColor: t.bg, justifyContent: 'center' }}><ActivityIndicator color={t.primary} /></View>
  const r = v.result ?? {}
  const done = v.status === 'done' && !!r.series
  const refresh = () => void qc.invalidateQueries({ queryKey: ['video-tests'] })

  return (
    <ScrollView style={{ backgroundColor: t.bg }} contentContainerStyle={{ padding: 18, paddingBottom: 40 }}>
      <Stack.Screen options={{ title: v.name }} />
      <VideoView player={player} style={{ width: '100%', aspectRatio: 16 / 9, borderRadius: 14, backgroundColor: '#0b0d12' }} nativeControls contentFit="contain" />
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
        <ResultPill v={v} />
        {v.correct != null && (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
            <Ionicons name={v.correct ? 'checkmark-circle' : 'close-circle'} size={18} color={v.correct ? t.success : t.danger} />
            <T v="small" style={{ fontFamily: FONT.semibold, color: v.correct ? t.success : t.danger }}>{v.correct ? tr('Đúng với nhãn') : tr('Sai so với nhãn')}</T>
          </View>
        )}
      </View>
      {v.status === 'failed' && <Card style={{ marginTop: 12, borderColor: t.danger }}><T v="small" color="danger">{v.error}</T></Card>}
      {(v.status === 'queued' || v.status === 'processing') && (
        <Card style={{ marginTop: 12 }}><T v="small" color="muted">{v.status === 'queued' ? tr('Đang chờ worker nhận video') : tr('Worker đang xử lý: {p}%', { p: Math.round(v.progress * 100) })}</T></Card>
      )}

      {done && (
        <>
          <SectionTitle title={tr('Xác suất ngã theo thời gian')} />
          <Card><ProbChart series={r.series!} thr={r.threshold ?? 0.65} events={r.events ?? []} onSeek={(tt) => seek(tt)} />
            <T v="small" color="faint" style={{ marginTop: 6 }}>{tr('chạm vào biểu đồ để tua video')}</T></Card>
          <SectionTitle title={tr('Sự kiện')} />
          <Card style={{ paddingVertical: 4 }}>
            {(r.events ?? []).length === 0 ? <T v="small" color="faint" style={{ paddingVertical: 12 }}>{tr('Không có sự kiện nào - mô hình không nghi ngã')}</T>
              : (r.events ?? []).map((e, i, arr) => {
                const c = e.kind === 'confirmed' ? t.danger : e.kind === 'suspected' ? t.warning : e.kind === 'cleared' ? t.success : t.faint
                return (
                  <Pressable key={i} onPress={() => seek(Math.max(0, (e.kind === 'confirmed' ? e.onset_t ?? e.t : e.t) - 2))}
                    style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 11, borderBottomWidth: i === arr.length - 1 ? 0 : 1, borderBottomColor: t.border }}>
                    <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: c }} />
                    <T v="label" style={{ flex: 1 }}>{tr(EV[e.kind])}</T>
                    <T v="small" color="muted">{fmtSec(e.t)} - {tr('người #{n}', { n: e.track })}</T>
                    <Ionicons name="play-circle-outline" size={18} color={t.faint} />
                  </Pressable>
                )
              })}
          </Card>
        </>
      )}

      <SectionTitle title={tr('Thông tin')} />
      <Card style={{ gap: 12 }}>
        {admin && (
          <View style={{ gap: 6 }}>
            <T v="small" color="faint">{tr('Nhãn')}</T>
            <Segmented<VideoLabel> value={v.label} onChange={(l) => void patch(`/api/video-tests/${v.id}`, { label: l }).then(refresh).catch((e) => toast((e as Error).message, 'danger'))}
              options={[{ key: 'fall', label: tr('Té ngã') }, { key: 'adl', label: tr('Sinh hoạt') }, { key: 'unknown', label: tr('Chưa rõ') }]} />
          </View>
        )}
        {!admin && <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Nhãn')}</T><T v="label">{tr(LABEL[v.label])}</T></View>}
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Thời lượng')}</T><T v="label">{fmtSec(v.duration_s)}</T></View>
        {done && <>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Phân tích')}</T><T v="label">{tr('{n} khung ({f} khung/giây)', { n: r.frames_processed ?? 0, f: r.analysis_fps ?? 0 })}</T></View>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Tốc độ xử lý')}</T><T v="label">×{r.speed_x}</T></View>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12 }}><T v="small" color="faint">{tr('Mô hình')}</T><T v="label" style={{ flexShrink: 1, textAlign: 'right' }}>{v.model_version}</T></View>
        </>}
      </Card>

      {admin && (
        <View style={{ flexDirection: 'row', gap: 10, marginTop: 20 }}>
          <Button title={tr('Chạy lại')} icon="refresh" style={{ flex: 1 }} disabled={v.status === 'queued' || v.status === 'processing'}
            onPress={() => void post(`/api/video-tests/${v.id}/rerun`).then(() => { toast(tr('Đã đưa vào hàng đợi')); refresh() }).catch((e) => toast((e as Error).message, 'danger'))} />
          <Button title={tr('Xóa')} icon="trash-outline" color={t.danger} style={{ flex: 1 }}
            onPress={() => RNAlert.alert(tr('Xóa video này?'), v.name, [{ text: tr('Hủy'), style: 'cancel' }, { text: tr('Xóa'), style: 'destructive',
              onPress: () => void del(`/api/video-tests/${v.id}`).then(() => { refresh(); router.back() }).catch((e) => toast((e as Error).message, 'danger')) }])} />
        </View>
      )}
    </ScrollView>
  )
}
