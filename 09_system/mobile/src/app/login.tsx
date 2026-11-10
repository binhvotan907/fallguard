import { Ionicons } from '@expo/vector-icons'
import { useState } from 'react'
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import { router } from 'expo-router'
import { Button, FadeIn, T, type IconName } from '../components/ui'
import { getServer, normalizeServer } from '../lib/api'
import { useAuth } from '../lib/auth'
import { usePrefs } from '../lib/prefs'
import { FONT, useTheme } from '../lib/theme'

function Field({ icon, value, onChange, placeholder, secure, keyboard, autoComplete, right }: {
  icon: IconName; value: string; onChange: (v: string) => void; placeholder: string; secure?: boolean
  keyboard?: 'default' | 'email-address' | 'url'; autoComplete?: 'email' | 'password' | 'off'; right?: React.ReactNode
}) {
  const t = useTheme()
  const [show, setShow] = useState(false)
  const [focus, setFocus] = useState(false)
  return (
    <View style={[s.field, { backgroundColor: t.surface, borderColor: focus ? t.primary : t.borderStrong }]}>
      <Ionicons name={icon} size={18} color={focus ? t.primary : t.faint} />
      <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor={t.faint} secureTextEntry={secure && !show}
        autoCapitalize="none" autoCorrect={false} keyboardType={keyboard} autoComplete={autoComplete}
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
        style={{ flex: 1, fontFamily: FONT.regular, fontSize: 15.5, color: t.text, paddingVertical: 0 }} />
      {secure && <Ionicons name={show ? 'eye-off-outline' : 'eye-outline'} size={18} color={t.faint} onPress={() => setShow(!show)} />}
      {right}
    </View>
  )
}

export default function Login() {
  const t = useTheme()
  const { t: tr, lang, setLang } = usePrefs()
  const { login } = useAuth()
  const [server, setServer] = useState(getServer().replace(/^http:\/\//, '') || '')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [check, setCheck] = useState<'idle' | 'checking' | 'ok' | 'fail'>('idle')

  const testServer = async () => {
    if (!server.trim()) return
    setCheck('checking')
    try {
      const ctrl = new AbortController()
      const timer = setTimeout(() => ctrl.abort(), 5000)
      const r = await fetch(`${normalizeServer(server)}/api/health`, { signal: ctrl.signal })
      clearTimeout(timer)
      setCheck(r.ok ? 'ok' : 'fail')
    } catch {
      setCheck('fail')
    }
  }

  const submit = async () => {
    if (!server || !email || !password) { setErr(tr('Nhập đủ địa chỉ máy chủ, email và mật khẩu')); return }
    setBusy(true)
    setErr(null)
    try {
      await login(server, email, password)
    } catch (e) {
      setErr(tr((e as Error).message))
    } finally {
      setBusy(false)
    }
  }

  const checkIcon = check === 'checking' ? <ActivityIndicator size="small" color={t.primary} />
    : check === 'ok' ? <Ionicons name="checkmark-circle" size={20} color={t.success} />
      : check === 'fail' ? <Ionicons name="close-circle" size={20} color={t.danger} />
        : <Pressable onPress={() => void testServer()} hitSlop={8}><T v="label" color="primary">{tr('Kiểm tra')}</T></Pressable>

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}>
      <View style={{ flexDirection: 'row', justifyContent: 'flex-end', paddingHorizontal: 20, paddingTop: 6 }}>
        <Pressable onPress={() => setLang(lang === 'vi' ? 'en' : 'vi')} style={[s.langBtn, { borderColor: t.border, backgroundColor: t.surface }]}>
          <Ionicons name="language-outline" size={16} color={t.muted} />
          <T v="label" color="muted">{lang === 'vi' ? 'Tiếng Việt' : 'English'}</T>
        </Pressable>
      </View>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ flexGrow: 1, padding: 24, justifyContent: 'center' }} keyboardShouldPersistTaps="handled">
          <FadeIn>
            <View style={s.logo}><Ionicons name="shield-checkmark" size={30} color="#fff" /></View>
            <T v="display" style={{ marginTop: 22 }}>{tr('Chào mừng đến FallGuard')}</T>
            <T v="body" color="muted" style={{ marginTop: 8 }}>{tr('Nhận cảnh báo té ngã tức thì và xử lý ngay trên điện thoại.')}</T>
          </FadeIn>
          <FadeIn delay={120} style={{ marginTop: 30, gap: 10 }}>
            <T v="label" color="text2">{tr('Máy chủ')}</T>
            <Field icon="server-outline" value={server} onChange={(v) => { setServer(v); setCheck('idle') }} placeholder="192.168.1.110" keyboard="url" autoComplete="off" right={checkIcon} />
            <T v="small" color={check === 'fail' ? t.danger : 'faint'} style={{ marginTop: -2 }}>
              {check === 'fail' ? tr('Không kết nối được. Kiểm tra wifi và địa chỉ IP.') : check === 'ok' ? tr('Kết nối thành công') : tr('IP của máy chạy FallGuard, cùng mạng wifi với điện thoại.')}
            </T>
            <T v="label" color="text2" style={{ marginTop: 8 }}>{tr('Email')}</T>
            <Field icon="mail-outline" value={email} onChange={setEmail} placeholder="ten@vidu.vn" keyboard="email-address" autoComplete="email" />
            <T v="label" color="text2" style={{ marginTop: 8 }}>{tr('Mật khẩu')}</T>
            <Field icon="lock-closed-outline" value={password} onChange={setPassword} placeholder={tr('Mật khẩu')} secure autoComplete="password" />
            {err && (
              <FadeIn>
                <View style={[s.err, { backgroundColor: t.dangerSoft }]}>
                  <Ionicons name="alert-circle" size={18} color={t.danger} />
                  <T v="small" color={t.danger} style={{ flex: 1 }}>{err}</T>
                </View>
              </FadeIn>
            )}
            <Button title={tr('Đăng nhập')} kind="primary" onPress={() => void submit()} loading={busy} style={{ marginTop: 12 }} />
            <Button title={tr('Tạo tài khoản bằng mã mời')} kind="ghost" icon="people-outline" onPress={() => router.push('/register')} />
            <T v="small" color="faint" style={{ textAlign: 'center', marginTop: 4 }}>{tr('Người nhà nhận mã mời từ người lắp đặt camera hoặc người thân.')}</T>
          </FadeIn>
        </ScrollView>
      </KeyboardAvoidingView>
      <T v="small" color="faint" style={{ textAlign: 'center', paddingBottom: 10 }}>FallGuard v1.0.0</T>
    </SafeAreaView>
  )
}

const s = StyleSheet.create({
  logo: { width: 60, height: 60, borderRadius: 18, backgroundColor: '#2563eb', alignItems: 'center', justifyContent: 'center',
    shadowColor: '#2563eb', shadowOpacity: 0.45, shadowRadius: 14, shadowOffset: { width: 0, height: 8 } },
  field: { flexDirection: 'row', alignItems: 'center', gap: 10, height: 52, borderRadius: 14, borderWidth: 1.5, paddingHorizontal: 14 },
  err: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 12, borderRadius: 10 },
  langBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, height: 34, paddingHorizontal: 12, borderRadius: 999, borderWidth: 1 },
})
