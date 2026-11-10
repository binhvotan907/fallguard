import { Ionicons } from '@expo/vector-icons'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Pressable, Share, View } from 'react-native'
import { get, getServer, post } from '../lib/api'
import { useT } from '../lib/prefs'
import { FONT, useTheme } from '../lib/theme'
import type { FamilyHome, Invite } from '../lib/types'
import { Button, Sheet, T, useToast } from './ui'

/** Tạo mã mời người nhà cho các camera đang theo dõi và chia sẻ qua Zalo / Messenger / SMS... */
export function InviteSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const t = useTheme()
  const tr = useT()
  const toast = useToast()
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['family'], queryFn: () => get<FamilyHome>('/api/family/home'), enabled: visible })
  const cams = data?.cameras ?? []
  const [picked, setPicked] = useState<number[] | null>(null)
  const sel = picked ?? cams.map((c) => c.id)
  const [inv, setInv] = useState<Invite | null>(null)
  const [busy, setBusy] = useState(false)

  const create = async () => {
    setBusy(true)
    try {
      const r = await post<Invite>('/api/invites', { camera_ids: sel, max_uses: 5 })
      setInv(r)
      void qc.invalidateQueries({ queryKey: ['invites'] })
    } catch (e) {
      toast(tr((e as Error).message), 'danger')
    } finally {
      setBusy(false)
    }
  }
  const share = () => {
    if (!inv) return
    const link = inv.link ?? `${getServer()}${inv.link_path}`
    void Share.share({
      message: tr('Mời bạn cùng theo dõi {c} trên FallGuard để nhận cảnh báo té ngã. Mở app FallGuard, chọn "Tạo tài khoản bằng mã mời", máy chủ {s}, mã: {code}. Hoặc mở: {l}',
        { c: inv.cameras.map((c) => c.name).join(', '), s: getServer().replace(/^https?:\/\//, ''), code: inv.code, l: link }),
    })
  }
  const close = () => { setInv(null); setPicked(null); onClose() }

  return (
    <Sheet visible={visible} title={tr('Mời người nhà theo dõi')} onClose={close}>
      {inv ? (
        <View style={{ gap: 12, alignItems: 'center' }}>
          <T v="small" color="muted">{tr('Mã mời')}</T>
          <T style={{ fontFamily: FONT.extrabold, fontSize: 34, letterSpacing: 4, color: t.text }}>{inv.code}</T>
          <T v="small" color="muted" style={{ textAlign: 'center' }}>{tr('Dùng được {n} lần, hết hạn sau 7 ngày', { n: inv.max_uses })}</T>
          <Button title={tr('Chia sẻ mã')} kind="primary" icon="share-social-outline" onPress={share} style={{ alignSelf: 'stretch' }} />
        </View>
      ) : cams.length === 0 ? (
        <T v="body" color="muted">{tr('Bạn chưa theo dõi camera nào để mời người nhà.')}</T>
      ) : (
        <View style={{ gap: 10 }}>
          <T v="small" color="muted">{tr('Chọn camera người được mời sẽ theo dõi:')}</T>
          {cams.map((c) => {
            const on = sel.includes(c.id)
            return (
              <Pressable key={c.id} onPress={() => setPicked(on ? sel.filter((x) => x !== c.id) : [...sel, c.id])}
                style={{ flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, borderRadius: 12, borderWidth: 1.5, borderColor: on ? t.primary : t.border }}>
                <Ionicons name={on ? 'checkbox' : 'square-outline'} size={20} color={on ? t.primary : t.faint} />
                <View style={{ flex: 1 }}><T v="label">{c.name}</T>{c.location ? <T v="small" color="muted">{c.location}</T> : null}</View>
              </Pressable>
            )
          })}
          <Button title={tr('Tạo mã mời')} kind="primary" icon="person-add-outline" onPress={() => void create()} loading={busy} disabled={sel.length === 0} />
        </View>
      )}
    </Sheet>
  )
}
