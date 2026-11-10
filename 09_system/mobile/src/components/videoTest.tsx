import { View } from 'react-native'
import { useT } from '../lib/prefs'
import { FONT, useTheme } from '../lib/theme'
import type { VideoLabel, VideoTest } from '../lib/types'
import { T } from './ui'

export const LABEL: Record<VideoLabel, string> = { fall: 'Té ngã', adl: 'Sinh hoạt', unknown: 'Chưa gắn nhãn' }
export const fmtSec = (s: number | null | undefined) => s == null ? '-' : s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`
export const pct = (a: number, b: number) => (b ? `${Math.round((100 * a) / b)}%` : '-')

export function ResultPill({ v }: { v: VideoTest }) {
  const t = useTheme()
  const tr = useT()
  const [label, fg, bg] = v.status === 'queued' ? [tr('Đang chờ'), t.muted, t.surface3]
    : v.status === 'processing' ? [`${Math.round(v.progress * 100)}%`, t.primary, t.primarySoft]
      : v.status === 'failed' ? [tr('Lỗi'), t.danger, t.dangerSoft]
        : v.confirmed ? [tr('Có cảnh báo'), t.danger, t.dangerSoft]
          : v.pending_end ? [tr('Nghi ngã (hết video)'), t.warning, t.warningSoft] : [tr('Không cảnh báo'), t.success, t.successSoft]
  return (
    <View style={{ paddingHorizontal: 8, height: 22, borderRadius: 6, justifyContent: 'center', backgroundColor: bg }}>
      <T v="small" style={{ fontFamily: FONT.semibold, color: fg }}>{label}</T>
    </View>
  )
}
