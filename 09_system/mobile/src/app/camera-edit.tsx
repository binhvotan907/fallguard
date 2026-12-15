import { useQuery, useQueryClient } from '@tanstack/react-query'
import { router, Stack, useLocalSearchParams } from 'expo-router'
import { useEffect, useState } from 'react'
import { KeyboardAvoidingView, Platform, ScrollView, Switch, View } from 'react-native'
import { RNAlert } from '../lib/alert'
import { Field } from '../components/Field'
import { Button, Card, Input, T, useToast } from '../components/ui'
import { del, get, patch, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/prefs'
import { useTheme } from '../lib/theme'
import type { Camera } from '../lib/types'

/** Thêm / sửa camera. Thành viên gia đình tự thêm camera trong nhà mình (RTSP của camera IP hoặc webcam máy chủ);
 * ngưỡng và cách xác nhận của mô hình chỉ quản trị viên chỉnh trên web. */
export default function CameraEditScreen() {
  const t = useTheme()
  const tr = useT()
  const { user } = useAuth()
  const qc = useQueryClient()
  const toast = useToast()
  const param = useLocalSearchParams<{ id?: string }>().id
  const id = param ? Number(param) : null
  const { data: cam } = useQuery({ queryKey: ['camera', id], queryFn: () => get<Camera>(`/api/cameras/${id}`), enabled: id !== null })
  const [name, setName] = useState('')
  const [location, setLocation] = useState('')
  const [source, setSource] = useState('')
  const [enabled, setEnabled] = useState(true)
  const [privacy, setPrivacy] = useState(true)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!cam) return
    setName(cam.name)
    setLocation(cam.location ?? '')
    setSource(cam.source_url ?? '')
    setEnabled(cam.enabled)
    setPrivacy(cam.privacy_mode)
  }, [cam])

  const refresh = () => {
    for (const k of ['cameras', 'camera', 'family', 'overview']) void qc.invalidateQueries({ queryKey: [k] })
  }

  const save = async () => {
    if (!name.trim() || !source.trim()) { toast(tr('Nhập tên và nguồn video'), 'danger'); return }
    setBusy(true)
    try {
      const body = { name: name.trim(), location: location.trim() || null, source_url: source.trim(), enabled, privacy_mode: privacy }
      if (id === null) await post('/api/cameras', body)
      else await patch(`/api/cameras/${id}`, body)
      toast(tr('Đã lưu camera'))
      refresh()
      router.back()
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
    } finally { setBusy(false) }
  }

  const remove = () => RNAlert.alert(tr('Xóa camera này?'), tr('Toàn bộ lịch sử cảnh báo của camera cũng bị xóa.'), [
    { text: tr('Hủy'), style: 'cancel' },
    { text: tr('Xóa'), style: 'destructive', onPress: async () => {
      try {
        await del(`/api/cameras/${id}`)
        refresh()
        router.dismissTo('/cameras')
      } catch (e) { toast(tr((e as Error).message), 'danger') }
    } },
  ])

  const sw = (v: boolean, set: (v: boolean) => void) => <Switch value={v} onValueChange={set} trackColor={{ true: t.primary }} />

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: t.bg }}>
      <Stack.Screen options={{ title: id === null ? tr('Thêm camera') : tr('Sửa camera') }} />
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 40 }} keyboardShouldPersistTaps="handled">
        <Card style={{ gap: 10 }}>
          <T v="label" color="text2">{tr('Tên camera')}</T>
          <Input value={name} onChange={setName} placeholder={tr('Phòng ngủ ông bà')} />
          <T v="label" color="text2">{tr('Vị trí')}</T>
          <Input value={location} onChange={setLocation} placeholder={tr('Tầng 2')} />
          <T v="label" color="text2">{tr('Nguồn video')}</T>
          <Field icon="link-outline" value={source} onChange={setSource} keyboard="url" autoComplete="off"
            placeholder="rtsp://admin:matkhau@192.168.1.10:554/stream1" />
          <T v="small" color="faint">
            {user?.role === 'admin'
              ? tr('0 = webcam của máy chạy worker - rtsp://user:pass@ip:554/stream - đường dẫn file video - replay:<file .pkl> (phát lại keypoint đã lưu)')
              : tr('Địa chỉ RTSP của camera IP (xem trong ứng dụng của hãng camera), hoặc 0 = webcam của máy chủ')}
          </T>
        </Card>
        <Card style={{ gap: 14 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
            <View style={{ flex: 1 }}><T v="label">{tr('Chế độ riêng tư')}</T><T v="small" color="faint">{tr('Chỉ hiển thị khung xương, không có hình ảnh thật')}</T></View>
            {sw(privacy, setPrivacy)}
          </View>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <T v="label">{tr('Bật camera')}</T>
            {sw(enabled, setEnabled)}
          </View>
        </Card>
        <Button title={tr('Lưu')} kind="primary" icon="save-outline" loading={busy} onPress={() => void save()} />
        {id !== null && <Button title={tr('Xóa camera')} kind="ghost" color={t.danger} icon="trash-outline" onPress={remove} />}
      </ScrollView>
    </KeyboardAvoidingView>
  )
}
