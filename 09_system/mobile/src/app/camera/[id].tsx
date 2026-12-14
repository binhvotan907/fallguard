import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createElement, useState } from 'react'
import { router, Stack, useLocalSearchParams } from 'expo-router'
import { ActivityIndicator, Platform, ScrollView, View } from 'react-native'
import { WebView } from 'react-native-webview'
import { CameraStatusText } from '../../components/rows'
import { Button, Card, Input, SectionTitle, Segmented, Sheet, T, useToast } from '../../components/ui'
import { authUrl, get, post } from '../../lib/api'
import { useT } from '../../lib/prefs'
import { useTheme } from '../../lib/theme'
import type { Camera } from '../../lib/types'

/** Trang HTML tối giản hiển thị luồng MJPEG (Image của React Native không phát được MJPEG). */
function liveHtml(src: string, waiting: string, failed: string) {
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<style>html,body{margin:0;height:100%;background:#0b0d12;display:flex;align-items:center;justify-content:center;overflow:hidden}
img{width:100%;height:100%;object-fit:contain}.m{color:#6b7280;font:14px -apple-system,system-ui;position:absolute}</style></head>
<body><div class="m" id="m">${waiting}</div><img src="${src}" onload="document.getElementById('m').remove()"
onerror="this.style.display='none';document.getElementById('m').textContent='${failed}'"></body></html>`
}

export default function CameraScreen() {
  const t = useTheme()
  const tr = useT()
  const id = Number(useLocalSearchParams<{ id: string }>().id)
  const { data: c } = useQuery({ queryKey: ['camera', id], queryFn: () => get<Camera>(`/api/cameras/${id}`), refetchInterval: 10000 })
  const qc = useQueryClient()
  const toast = useToast()
  const [missOpen, setMissOpen] = useState(false)
  const [ago, setAgo] = useState<'10' | '30' | '60'>('30')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const reportMissed = async () => {
    setBusy(true)
    try {
      const start = new Date(Date.now() - Number(ago) * 1000)
      await post('/api/alerts/missed', { camera_id: id, start_at: start.toISOString(), end_at: new Date(start.getTime() + 3000).toISOString(), note: note.trim() || null })
      toast(tr('Đã ghi nhận bỏ sót - đoạn keypoint sẽ được lưu làm dữ liệu tái huấn luyện'))
      setMissOpen(false); setNote('')
      void qc.invalidateQueries({ queryKey: ['alerts'] })
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
    } finally { setBusy(false) }
  }
  if (!c) return <View style={{ flex: 1, backgroundColor: t.bg, justifyContent: 'center' }}><ActivityIndicator color={t.primary} /></View>
  const online = c.enabled && c.status === 'online'

  return (
    <ScrollView style={{ backgroundColor: t.bg }} contentContainerStyle={{ padding: 18, paddingBottom: 30 }}>
      <Stack.Screen options={{ title: c.name }} />
      <View style={{ borderRadius: 16, overflow: 'hidden', aspectRatio: 1.5, backgroundColor: '#0b0d12', borderWidth: c.open_alerts ? 2 : 0, borderColor: t.danger }}>
        {online ? (
          Platform.OS === 'web'
            // bản xem trước trên trình duyệt: react-native-webview không chạy trên web → dùng iframe của trình duyệt
            ? createElement('iframe', { srcDoc: liveHtml(authUrl(`/api/cameras/${c.id}/live`), tr('Đang nhận hình...'), tr('Không nhận được hình - camera chưa kết nối')),
                style: { border: 0, width: '100%', height: '100%', backgroundColor: '#0b0d12' }, title: 'live' })
            : <WebView source={{ html: liveHtml(authUrl(`/api/cameras/${c.id}/live`), tr('Đang nhận hình...'), tr('Không nhận được hình - camera chưa kết nối')), baseUrl: '' }} style={{ backgroundColor: '#0b0d12' }}
                scrollEnabled={false} originWhitelist={['*']} mixedContentMode="always" allowsInlineMediaPlayback />
        ) : (
          <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 8 }}>
            <Ionicons name={c.enabled ? 'cloud-offline-outline' : 'power'} size={28} color="#6b7280" />
            <T v="small" color="#9ca3af">{!c.enabled ? tr('Camera đã tắt') : tr(c.status_message ?? 'Mất kết nối với worker')}</T>
          </View>
        )}
        {online && (
          <View style={{ position: 'absolute', top: 10, left: 10, flexDirection: 'row', gap: 6 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: 'rgba(10,12,18,.65)', paddingHorizontal: 8, height: 24, borderRadius: 6 }}>
              <View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: '#ef4444' }} />
              <T v="small" color="#e5e7eb">LIVE</T>
            </View>
            {c.privacy_mode && (
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: 'rgba(10,12,18,.65)', paddingHorizontal: 8, height: 24, borderRadius: 6 }}>
                <Ionicons name="eye-off" size={12} color="#e5e7eb" /><T v="small" color="#e5e7eb">{tr('Riêng tư')}</T>
              </View>
            )}
          </View>
        )}
      </View>

      {c.open_alerts > 0 && (
        <Button title={tr('{n} cảnh báo té ngã đang mở', { n: c.open_alerts })} kind="danger" icon="alert-circle" style={{ marginTop: 14 }} onPress={() => router.push('/alerts')} />
      )}

      <SectionTitle title={tr('Thông tin')} />
      <Card style={{ gap: 12 }}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Trạng thái')}</T><CameraStatusText c={c} /></View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Vị trí')}</T><T v="label">{c.location ?? '-'}</T></View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Xác nhận tư thế')}</T><T v="label">{c.confirm_seconds > 0 ? tr('{s} giây - quy tắc {r}', { s: c.confirm_seconds, r: c.confirm_rule.toUpperCase() }) : tr('Báo ngay')}</T></View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T v="small" color="faint">{tr('Chế độ riêng tư')}</T><T v="label">{c.privacy_mode ? tr('Bật (chỉ khung xương)') : tr('Tắt')}</T></View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 12 }}><T v="small" color="faint">{tr('Mô hình')}</T><T v="label" style={{ flexShrink: 1, textAlign: 'right' }}>{c.model_version ?? '-'}</T></View>
      </Card>

      {c.can_manage
        ? <Button title={tr('Sửa camera')} icon="create-outline" style={{ marginTop: 14 }} onPress={() => router.push({ pathname: '/camera-edit', params: { id: String(c.id) } })} />
        : <T v="small" color="faint" style={{ marginTop: 14, textAlign: 'center' }}>{tr('Được chia sẻ - chỉ xem')}</T>}

      <Button title={tr('Báo bỏ sót')} icon="eye-off-outline" style={{ marginTop: 18 }} onPress={() => setMissOpen(true)} />
      <T v="small" color="faint" style={{ marginTop: 8, textAlign: 'center' }}>{tr('Có người ngã nhưng không có cảnh báo? Báo ngay để hệ thống học lại.')}</T>

      <Sheet visible={missOpen} title={tr('Báo bỏ sót té ngã')} onClose={() => setMissOpen(false)}>
        <T v="small" color="muted">{tr('Dùng khi có người ngã nhưng hệ thống không cảnh báo. Camera chỉ giữ keypoint khoảng 90 giây gần nhất, nên hãy báo ngay sau khi phát hiện.')}</T>
        <T v="label">{tr('Người đó ngã cách đây khoảng')}</T>
        <Segmented value={ago} onChange={setAgo} options={[{ key: '10', label: tr('{n} giây', { n: 10 }) }, { key: '30', label: tr('{n} giây', { n: 30 }) }, { key: '60', label: tr('1 phút') }]} />
        <Input value={note} onChange={setNote} placeholder={tr('Ví dụ: ngã ở góc phòng, bị bàn che một phần')} multiline />
        <Button title={tr('Gửi báo cáo')} kind="primary" icon="send" loading={busy} onPress={() => void reportMissed()} />
      </Sheet>
    </ScrollView>
  )
}
