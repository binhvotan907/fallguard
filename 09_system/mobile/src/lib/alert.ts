import { Alert, Platform, type AlertButton } from 'react-native'

/**
 * Alert.alert của React Native không làm gì trên bản web (react-native-web), nên hộp thoại xác nhận
 * (đăng xuất, xóa camera, xóa video) không hiện và nút bấm không có tác dụng. Trên web dùng
 * window.confirm: OK = nút hành động (nút không phải "cancel"), Hủy = nút "cancel". Trên điện thoại giữ nguyên Alert.alert.
 */
function alert(title: string, message?: string, buttons?: AlertButton[]) {
  if (Platform.OS !== 'web') {
    Alert.alert(title, message, buttons)
    return
  }
  const text = message ? `${title}\n\n${message}` : title
  const g = globalThis as { confirm?: (m: string) => boolean; alert?: (m: string) => void }
  const action = buttons?.find((b) => b.style !== 'cancel')
  const cancel = buttons?.find((b) => b.style === 'cancel')
  if (!action) {
    g.alert?.(text)
    buttons?.[0]?.onPress?.()
    return
  }
  if (g.confirm?.(text)) action.onPress?.()
  else cancel?.onPress?.()
}

export const RNAlert = { alert }
