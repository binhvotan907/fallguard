import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Stack, useLocalSearchParams } from 'expo-router'
import { useState } from 'react'
import { Image, KeyboardAvoidingView, Platform, Pressable, ScrollView, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import {
  Button, Card, ErrorState, FadeIn, Input, ProbBar, SectionTitle, Sheet, Skeleton, StatusPill, T, useToast, type IconName,
} from '../../components/ui'
import { authUrl, get, post } from '../../lib/api'
import { EVENT_KIND, fmtTime, hhmm } from '../../lib/format'
import { useT } from '../../lib/prefs'
import { useRealtime } from '../../lib/realtime'
import { useTheme } from '../../lib/theme'
import type { AlertDetail } from '../../lib/types'

type StepState = 'done' | 'current' | 'todo' | 'skipped'

function Step({ icon, label, time, state, danger, last }: { icon: IconName; label: string; time: string; state: StepState; danger?: boolean; last?: boolean }) {
  const t = useTheme()
  const tr = useT()
  const c = state === 'done' ? t.success : state === 'current' ? (danger ? t.danger : t.primary) : t.borderStrong
  return (
    <View style={{ flexDirection: 'row', gap: 12 }}>
      <View style={{ alignItems: 'center' }}>
        <View style={{ width: 28, height: 28, borderRadius: 14, borderWidth: 2, borderColor: c, backgroundColor: state === 'done' ? c : t.surface,
          alignItems: 'center', justifyContent: 'center', borderStyle: state === 'skipped' ? 'dashed' : 'solid' }}>
          <Ionicons name={state === 'done' ? 'checkmark' : icon} size={14} color={state === 'done' ? '#fff' : c} />
        </View>
        {!last && <View style={{ width: 2, flex: 1, minHeight: 18, backgroundColor: state === 'done' ? t.success : t.border }} />}
      </View>
      <View style={{ paddingBottom: last ? 0 : 14, flex: 1 }}>
        <T v="label" color={state === 'todo' || state === 'skipped' ? 'faint' : 'text'}>{label}</T>
        <T v="small" color={state === 'current' && danger ? t.danger : 'faint'}>{state === 'skipped' ? tr('Bỏ qua') : time || (state === 'current' ? tr('Đang chờ...') : '')}</T>
      </View>
    </View>
  )
}

export default function AlertScreen() {
  const t = useTheme()
  const tr = useT()
  const toast = useToast()
  const insets = useSafeAreaInsets()
  const id = Number(useLocalSearchParams<{ id: string }>().id)
  const qc = useQueryClient()
  const { dismiss } = useRealtime()
  const q = useQuery({ queryKey: ['alert', id], queryFn: () => get<AlertDetail>(`/api/alerts/${id}`) })
  const a = q.data
  const [busy, setBusy] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [resolveOpen, setResolveOpen] = useState(false)
  const [resolveNote, setResolveNote] = useState('')

  const act = async (key: string, path: string, body: unknown, done: string) => {
    setBusy(key)
    try {
      await post(path, body)
      dismiss(id)
      await q.refetch()
      void qc.invalidateQueries({ queryKey: ['alerts'] })
      void qc.invalidateQueries({ queryKey: ['overview'] })
      toast(done)
      return true
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
      return false
    } finally {
      setBusy(null)
    }
  }

  if (q.isError) return <View style={{ flex: 1, backgroundColor: t.bg }}><ErrorState message={(q.error as Error).message} onRetry={() => void q.refetch()} /></View>
  if (!a) {
    return (
      <View style={{ flex: 1, backgroundColor: t.bg, padding: 18, gap: 12 }}>
        <Skeleton h={24} w={110} r={12} /><Skeleton h={30} w="70%" /><Skeleton h={14} w="50%" /><Skeleton h={180} r={16} style={{ marginTop: 12 }} /><Skeleton h={140} r={16} />
      </View>
    )
  }

  const cancelled = a.status === 'cancelled'
  const open = a.status === 'confirmed' || a.status === 'acknowledged' || a.status === 'suspected'
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: t.bg }} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={90}>
      <Stack.Screen options={{ title: tr('Cảnh báo #{id}', { id: a.id }) }} />
      <ScrollView contentContainerStyle={{ padding: 18, paddingBottom: 30 }}>
        <FadeIn>
          <StatusPill status={a.status} />
          <T v="title" style={{ marginTop: 10 }}>{a.camera.name}</T>
          <T v="body" color="muted">{a.camera.location ?? tr('Chưa ghi vị trí')} - {fmtTime(a.onset_at)}</T>
        </FadeIn>

        {a.status === 'confirmed' && (
          <FadeIn delay={60}>
            <View style={{ marginTop: 14, flexDirection: 'row', gap: 10, padding: 12, borderRadius: 12, backgroundColor: t.dangerSoft }}>
              <Ionicons name="alert-circle" size={20} color={t.danger} />
              <T v="small" color="text2" style={{ flex: 1 }}>{tr('Chưa có ai nhận xử lý. Hãy kiểm tra người bị ngã rồi bấm “Nhận xử lý”.')}</T>
            </View>
          </FadeIn>
        )}

        <FadeIn delay={100}>
          <SectionTitle title={tr('Tiến trình xử lý')} />
          <Card>
            <Step icon="warning" label={tr('Nghi ngã')} time={hhmm(a.onset_at)} state="done" />
            {cancelled
              ? <Step icon="remove" label={tr('Tự hủy (người đó đã đứng / ngồi dậy)')} time={hhmm(a.cancelled_at)} state="done" last />
              : <>
                <Step icon="alert" label={tr('Xác nhận té ngã')} time={hhmm(a.confirmed_at)} state={a.confirmed_at ? 'done' : 'current'} />
                <Step icon="person" label={tr('Nhận xử lý')} time={a.acknowledged_at ? `${hhmm(a.acknowledged_at)} - ${a.acknowledged_by?.full_name ?? ''}` : ''}
                  state={a.acknowledged_at ? 'done' : a.status === 'confirmed' ? 'current' : a.resolution === 'stood_up' ? 'skipped' : 'todo'} danger={a.status === 'confirmed'} />
                <Step icon="checkmark" label={a.resolution === 'stood_up' ? tr('Người ngã tự đứng dậy') : a.resolution === 'missed' ? tr('Báo bỏ sót') : tr('Hoàn tất')} time={hhmm(a.resolved_at)}
                  state={a.resolved_at ? 'done' : a.status === 'acknowledged' ? 'current' : 'todo'} last />
              </>}
          </Card>
        </FadeIn>

        {a.has_snapshot && (
          <FadeIn delay={150}>
            <SectionTitle title={tr('Hình lúc xác nhận')} />
            <Image source={{ uri: authUrl(`/api/alerts/${a.id}/snapshot`) }} style={{ width: '100%', aspectRatio: 1.5, borderRadius: 16, backgroundColor: '#0b0d12' }} resizeMode="contain" />
          </FadeIn>
        )}

        <FadeIn delay={200}>
          <SectionTitle title={tr('Đánh giá')} />
          <Card style={{ gap: 12 }}>
            <View style={{ gap: 6 }}>
              <T v="small" color="faint">{tr('Độ tin cậy của mô hình')}</T>
              <ProbBar p={a.probability} />
            </View>
            <T v="small" color="muted">{tr('Cảnh báo này đúng hay nhầm? Phản hồi giúp đo độ chính xác và tái huấn luyện mô hình.')}</T>
            <View style={{ flexDirection: 'row', gap: 10 }}>
              <Button title={tr('Té ngã thật')} icon="flame" kind={a.verdict === 'true_fall' ? 'danger' : 'default'} style={{ flex: 1 }} loading={busy === 'true_fall'}
                onPress={() => void act('true_fall', `/api/alerts/${a.id}/verdict`, { verdict: 'true_fall' }, tr('Đã lưu đánh giá'))} />
              <Button title={tr('Báo nhầm')} icon="close-circle" kind={a.verdict === 'false_alarm' ? 'primary' : 'default'} style={{ flex: 1 }} loading={busy === 'false_alarm'}
                onPress={() => void act('false_alarm', `/api/alerts/${a.id}/verdict`, { verdict: 'false_alarm' }, tr('Đã lưu đánh giá'))} />
            </View>
          </Card>
        </FadeIn>

        <FadeIn delay={250}>
          <SectionTitle title={tr('Diễn biến')} />
          <Card style={{ gap: 14 }}>
            {a.events.map((e, i) => (
              <View key={e.id} style={{ flexDirection: 'row', gap: 12 }}>
                <View style={{ alignItems: 'center', width: 10 }}>
                  <View style={{ width: 10, height: 10, borderRadius: 5, marginTop: 4,
                    backgroundColor: e.kind === 'confirmed' ? t.danger : e.kind === 'resolved' ? t.success : e.kind === 'suspected' ? t.warning : e.kind === 'cancelled' ? t.faint : t.primary }} />
                  {i < a.events.length - 1 && <View style={{ width: 1.5, flex: 1, backgroundColor: t.border, marginTop: 4 }} />}
                </View>
                <View style={{ flex: 1, paddingBottom: 2 }}>
                  <T v="label">{tr(EVENT_KIND[e.kind] ?? e.kind)}{e.user ? ` - ${e.user.full_name}` : ''}</T>
                  {e.message ? <T v="small" color="muted">{tr(e.message)}</T> : null}
                  <T v="small" color="faint">{fmtTime(e.at)}</T>
                </View>
              </View>
            ))}
            <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
              <View style={{ flex: 1 }}><Input value={note} onChange={setNote} placeholder={tr('Thêm ghi chú...')} /></View>
              <Pressable disabled={!note.trim() || busy === 'note'} onPress={() => void act('note', `/api/alerts/${a.id}/notes`, { message: note.trim() }, tr('Đã thêm ghi chú')).then((ok) => ok && setNote(''))}
                style={{ width: 46, height: 46, borderRadius: 12, backgroundColor: note.trim() ? t.primary : t.surface3, alignItems: 'center', justifyContent: 'center' }}>
                <Ionicons name="send" size={18} color={note.trim() ? '#fff' : t.faint} />
              </Pressable>
            </View>
          </Card>
        </FadeIn>
      </ScrollView>

      {open && (
        <View style={{ flexDirection: 'row', gap: 10, padding: 14, paddingBottom: insets.bottom + 10, backgroundColor: t.surface, borderTopWidth: 1, borderTopColor: t.border }}>
          {a.status === 'confirmed' && (
            <Button title={tr('Nhận xử lý')} kind="danger" icon="hand-left" style={{ flex: 1 }} loading={busy === 'ack'}
              onPress={() => void act('ack', `/api/alerts/${a.id}/acknowledge`, {}, tr('Đã nhận xử lý - những người khác sẽ thấy bạn đang hỗ trợ'))} />
          )}
          <Button title={tr('Đánh dấu đã xử lý')} kind={a.status === 'confirmed' ? 'default' : 'primary'} icon="checkmark-done" style={{ flex: 1 }} onPress={() => setResolveOpen(true)} />
        </View>
      )}

      <Sheet visible={resolveOpen} title={tr('Hoàn tất xử lý')} onClose={() => setResolveOpen(false)}>
        <T v="small" color="muted">{tr('Hệ thống sẽ bỏ trạng thái “đã ngã” của người này trên camera.')}</T>
        <Input value={resolveNote} onChange={setResolveNote} placeholder={tr('Ghi chú (vd: đã đỡ dậy, không bị thương)')} multiline />
        <Button title={tr('Xác nhận hoàn tất')} kind="primary" icon="checkmark-done" loading={busy === 'resolve'}
          onPress={() => void act('resolve', `/api/alerts/${a.id}/resolve`, { note: resolveNote.trim() || null }, tr('Đã đánh dấu xử lý xong')).then((ok) => { if (ok) { setResolveOpen(false); setResolveNote('') } })} />
      </Sheet>
    </KeyboardAvoidingView>
  )
}
