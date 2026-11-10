import * as SecureStore from 'expo-secure-store'
import { Platform } from 'react-native'

/** Lưu trữ an toàn trên điện thoại (Keychain / Keystore); bản web (xem trước) dùng localStorage. */
export const storage = {
  async get(key: string): Promise<string | null> {
    if (Platform.OS === 'web') {
      try { return globalThis.localStorage?.getItem(key) ?? null } catch { return null }
    }
    return SecureStore.getItemAsync(key)
  },
  async set(key: string, value: string) {
    if (Platform.OS === 'web') {
      try { globalThis.localStorage?.setItem(key, value) } catch { /* bỏ qua */ }
      return
    }
    await SecureStore.setItemAsync(key, value)
  },
  async del(key: string) {
    if (Platform.OS === 'web') {
      try { globalThis.localStorage?.removeItem(key) } catch { /* bỏ qua */ }
      return
    }
    await SecureStore.deleteItemAsync(key)
  },
}
