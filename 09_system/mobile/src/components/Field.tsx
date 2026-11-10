import { Ionicons } from '@expo/vector-icons'
import { useState } from 'react'
import { StyleSheet, TextInput, View } from 'react-native'
import { FONT, useTheme } from '../lib/theme'
import type { IconName } from './ui'

/** Ô nhập có biểu tượng dùng ở màn đăng nhập / đăng ký. */
export function Field({ icon, value, onChange, placeholder, secure, keyboard, autoComplete, right, caps, onBlur }: {
  icon: IconName; value: string; onChange: (v: string) => void; placeholder: string; secure?: boolean
  keyboard?: 'default' | 'email-address' | 'url' | 'phone-pad'; autoComplete?: 'email' | 'password' | 'off' | 'name' | 'tel' | 'new-password'
  right?: React.ReactNode; caps?: 'none' | 'characters' | 'words'; onBlur?: () => void
}) {
  const t = useTheme()
  const [show, setShow] = useState(false)
  const [focus, setFocus] = useState(false)
  return (
    <View style={[s.field, { backgroundColor: t.surface, borderColor: focus ? t.primary : t.borderStrong }]}>
      <Ionicons name={icon} size={18} color={focus ? t.primary : t.faint} />
      <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor={t.faint} secureTextEntry={secure && !show}
        autoCapitalize={caps ?? 'none'} autoCorrect={false} keyboardType={keyboard} autoComplete={autoComplete}
        onFocus={() => setFocus(true)} onBlur={() => { setFocus(false); onBlur?.() }}
        style={{ flex: 1, fontFamily: FONT.regular, fontSize: 15.5, color: t.text, paddingVertical: 0 }} />
      {secure && <Ionicons name={show ? 'eye-off-outline' : 'eye-outline'} size={18} color={t.faint} onPress={() => setShow(!show)} />}
      {right}
    </View>
  )
}

const s = StyleSheet.create({
  field: { flexDirection: 'row', alignItems: 'center', gap: 10, height: 52, borderRadius: 14, borderWidth: 1.5, paddingHorizontal: 14 },
})
