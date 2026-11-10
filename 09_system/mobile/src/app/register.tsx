import { Ionicons } from '@expo/vector-icons'
import { router } from 'expo-router'
import { useState } from 'react'
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { Field } from '../components/Field'
import { Button, FadeIn, T } from '../components/ui'
import { getServer, normalizeServer } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/prefs'
import { useTheme } from '../lib/theme'

interface Check { valid: boolean; code: string; cameras: { name: string; location: string | null }[] }

/** Người nhà tự tạo tài khoản bằng mã mời do người lắp đặt / người nhà gửi. */
export default function Register() {
  const t = useTheme()
  const tr = useT()
  const { register } = useAuth()
  const [server, setServer] = useState(getServer().replace(/^http:\/\//, '') || '')
  const [code, setCode] = useState('')
  const [check, setCheck] = useState<Check | null>(null)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const verify = async () => {
    setCheck(null)
    setErr(null)
    if (!server.trim() || !code.trim()) return
    try {
      const r = await fetch(`${normalizeServer(server)}/api/invites/check/${encodeURIComponent(code.trim())}`)
      const body = await r.json()
      if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : tr('Mã mời không hợp lệ'))
      setCheck(body)
    } catch (e) {
      setErr(tr((e as Error).message === 'Network request failed' ? 'Không kết nối được máy chủ' : (e as Error).message))
    }
  }

  const submit = async () => {
    if (!server || !code || !name || !email || password.length < 6) {
      setErr(tr('Nhập đủ máy chủ, mã mời, họ tên, email và mật khẩu (tối thiểu 6 ký tự)'))
      return
    }
    setBusy(true)
    setErr(null)
    try {
      await register(server, { code, full_name: name.trim(), email, phone: phone || null, password })
    } catch (e) {
      setErr(tr((e as Error).message))
    } finally {
      setBusy(false)
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}>
      <View style={{ flexDirection: 'row', paddingHorizontal: 16, paddingTop: 4 }}>
        <Ionicons name="chevron-back" size={26} color={t.primary} onPress={() => router.back()} />
      </View>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: 24, paddingTop: 8 }} keyboardShouldPersistTaps="handled">
          <FadeIn>
            <View style={s.logo}><Ionicons name="people" size={28} color="#fff" /></View>
            <T v="display" style={{ marginTop: 18 }}>{tr('Tạo tài khoản người nhà')}</T>
            <T v="body" color="muted" style={{ marginTop: 8 }}>
              {tr('Nhập mã mời do người lắp đặt camera hoặc người nhà gửi. Bạn sẽ thấy camera và nhận cảnh báo té ngã ngay trên điện thoại.')}
            </T>
          </FadeIn>
          <FadeIn delay={100} style={{ marginTop: 24, gap: 10 }}>
            <T v="label" color="text2">{tr('Máy chủ')}</T>
            <Field icon="server-outline" value={server} onChange={setServer} placeholder="192.168.1.110" keyboard="url" autoComplete="off" />
            <T v="label" color="text2" style={{ marginTop: 6 }}>{tr('Mã mời')}</T>
            <Field icon="key-outline" value={code} onChange={(v) => { setCode(v.toUpperCase()); setCheck(null) }} placeholder="ABCD-2345" caps="characters"
              onBlur={() => void verify()} right={<T v="label" color="primary" onPress={() => void verify()}>{tr('Kiểm tra')}</T>} />
            {check && (
              <View style={[s.ok, { backgroundColor: t.successSoft }]}>
                <Ionicons name="checkmark-circle" size={18} color={t.success} />
                <View style={{ flex: 1 }}>
                  <T v="small" color={t.success}>{tr('Mã hợp lệ - bạn được mời theo dõi:')}</T>
                  {check.cameras.map((c) => <T key={c.name} v="label">{c.name}{c.location ? ` - ${c.location}` : ''}</T>)}
                </View>
              </View>
            )}
            <T v="label" color="text2" style={{ marginTop: 6 }}>{tr('Họ tên')}</T>
            <Field icon="person-outline" value={name} onChange={setName} placeholder={tr('Nguyễn Văn An')} caps="words" autoComplete="name" />
            <T v="label" color="text2" style={{ marginTop: 6 }}>Email</T>
            <Field icon="mail-outline" value={email} onChange={setEmail} placeholder="ten@vidu.vn" keyboard="email-address" autoComplete="email" />
            <T v="label" color="text2" style={{ marginTop: 6 }}>{tr('Điện thoại (không bắt buộc)')}</T>
            <Field icon="call-outline" value={phone} onChange={setPhone} placeholder="0901 234 567" keyboard="phone-pad" autoComplete="tel" />
            <T v="label" color="text2" style={{ marginTop: 6 }}>{tr('Mật khẩu')}</T>
            <Field icon="lock-closed-outline" value={password} onChange={setPassword} placeholder={tr('Tối thiểu 6 ký tự')} secure autoComplete="new-password" />
            {err && (
              <View style={[s.ok, { backgroundColor: t.dangerSoft }]}>
                <Ionicons name="alert-circle" size={18} color={t.danger} />
                <T v="small" color={t.danger} style={{ flex: 1 }}>{err}</T>
              </View>
            )}
            <Button title={tr('Tạo tài khoản')} kind="primary" onPress={() => void submit()} loading={busy} style={{ marginTop: 12 }} />
            <T v="small" color="faint" style={{ textAlign: 'center', marginTop: 4 }}>{tr('Đã có tài khoản? Đăng nhập rồi nhập mã trong Cài đặt.')}</T>
          </FadeIn>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  )
}

const s = StyleSheet.create({
  logo: { width: 56, height: 56, borderRadius: 18, backgroundColor: '#16a34a', alignItems: 'center', justifyContent: 'center' },
  ok: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, padding: 12, borderRadius: 10 },
})
