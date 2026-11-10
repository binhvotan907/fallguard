import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { router, useLocalSearchParams } from 'expo-router'
import { useEffect, useState } from 'react'
import { KeyboardAvoidingView, Platform, ScrollView, View } from 'react-native'
import { Button, Card, Input, SectionTitle, T, useToast } from '../../components/ui'
import { get, put } from '../../lib/api'
import { useT } from '../../lib/prefs'
import { useTheme } from '../../lib/theme'
import type { CareContact, CareProfile } from '../../lib/types'

/** Hồ sơ người được chăm sóc: hiện trên màn hình báo động để người nhận cảnh báo biết gọi ai, đến đâu. */
export default function ProfileScreen() {
  const t = useTheme()
  const tr = useT()
  const id = Number(useLocalSearchParams<{ id: string }>().id)
  const qc = useQueryClient()
  const toast = useToast()
  const { data } = useQuery({ queryKey: ['profile', id], queryFn: () => get<CareProfile>(`/api/cameras/${id}/profile`) })
  const [name, setName] = useState('')
  const [year, setYear] = useState('')
  const [phone, setPhone] = useState('')
  const [address, setAddress] = useState('')
  const [notes, setNotes] = useState('')
  const [emergency, setEmergency] = useState('115')
  const [contacts, setContacts] = useState<CareContact[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!data) return
    setName(data.person_name ?? '')
    setYear(data.birth_year ? String(data.birth_year) : '')
    setPhone(data.phone ?? '')
    setAddress(data.address ?? '')
    setNotes(data.medical_notes ?? '')
    setEmergency(data.emergency_number || '115')
    setContacts(data.contacts ?? [])
  }, [data])

  const setContact = (i: number, k: keyof CareContact, v: string) => setContacts((cur) => cur.map((c, j) => (j === i ? { ...c, [k]: v } : c)))

  const save = async () => {
    setBusy(true)
    try {
      await put(`/api/cameras/${id}/profile`, {
        person_name: name || null, birth_year: year ? Number(year) : null, phone: phone || null, address: address || null,
        medical_notes: notes || null, emergency_number: emergency || '115', contacts: contacts.filter((c) => c.name || c.phone),
      })
      toast(tr('Đã lưu hồ sơ'))
      void qc.invalidateQueries({ queryKey: ['family'] })
      void qc.invalidateQueries({ queryKey: ['profile', id] })
      router.back()
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 40 }} keyboardShouldPersistTaps="handled">
        <T v="small" color="muted">{tr('Thông tin này hiện ngay trên màn hình báo động khi có té ngã, để người nhận cảnh báo biết gọi cho ai và đến đâu.')}</T>
        <Card style={{ gap: 10 }}>
          <T v="label" color="text2">{tr('Họ tên')}</T>
          <Input value={name} onChange={setName} placeholder={tr('Ví dụ: Bà Nguyễn Thị Hoa')} />
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <View style={{ flex: 1, gap: 6 }}><T v="label" color="text2">{tr('Năm sinh')}</T><Input value={year} onChange={(v) => setYear(v.replace(/\D/g, '').slice(0, 4))} placeholder="1945" /></View>
            <View style={{ flex: 1.4, gap: 6 }}><T v="label" color="text2">{tr('Điện thoại')}</T><Input value={phone} onChange={setPhone} placeholder="0901 234 567" /></View>
          </View>
          <T v="label" color="text2">{tr('Địa chỉ')}</T>
          <Input value={address} onChange={setAddress} placeholder={tr('Số nhà, đường, phường, quận')} />
          <T v="label" color="text2">{tr('Ghi chú sức khỏe')}</T>
          <Input value={notes} onChange={setNotes} placeholder={tr('Bệnh nền, thuốc đang dùng, dị ứng... (giúp nhân viên cấp cứu)')} multiline />
        </Card>
        <SectionTitle title={tr('Người liên hệ khẩn cấp')} />
        {contacts.map((c, i) => (
          <Card key={i} style={{ gap: 8 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <View style={{ flex: 1 }}><Input value={c.name} onChange={(v) => setContact(i, 'name', v)} placeholder={tr('Tên')} /></View>
              <Ionicons name="trash-outline" size={20} color={t.danger} onPress={() => setContacts((cur) => cur.filter((_, j) => j !== i))} />
            </View>
            <Input value={c.relation ?? ''} onChange={(v) => setContact(i, 'relation', v)} placeholder={tr('Quan hệ (con, hàng xóm...)')} />
            <Input value={c.phone} onChange={(v) => setContact(i, 'phone', v)} placeholder={tr('Điện thoại')} />
          </Card>
        ))}
        {contacts.length < 10 && <Button title={tr('Thêm người liên hệ')} icon="add" kind="ghost" onPress={() => setContacts((cur) => [...cur, { name: '', phone: '', relation: '' }])} />}
        <Card style={{ gap: 6 }}>
          <T v="label" color="text2">{tr('Số cấp cứu')}</T>
          <Input value={emergency} onChange={setEmergency} placeholder="115" />
        </Card>
        <Button title={tr('Lưu')} kind="primary" icon="save-outline" onPress={() => void save()} loading={busy} />
      </ScrollView>
    </KeyboardAvoidingView>
  )
}
