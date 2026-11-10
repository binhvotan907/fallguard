/**
 * Đa ngôn ngữ (Việt / Anh) gọn nhẹ: chuỗi tiếng Việt là khóa, `en.ts` là bản dịch.
 * - `t('Tổng quan')` → "Overview" khi đang ở tiếng Anh; thiếu bản dịch thì giữ tiếng Việt.
 * - `t('Còn {n} cảnh báo', { n: 3 })` → thay biến {n}.
 * App được gắn `key={lang}` nên toàn bộ giao diện vẽ lại khi đổi ngôn ngữ.
 */
import dayjs from 'dayjs'
import 'dayjs/locale/en'
import 'dayjs/locale/vi'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { EN } from './en'

export type Lang = 'vi' | 'en'
const KEY = 'fallguard.lang'

let current: Lang = readLang()

function readLang(): Lang {
  try {
    const v = localStorage.getItem(KEY)
    if (v === 'vi' || v === 'en') return v
  } catch {
    /* trình duyệt chặn storage */
  }
  return 'vi'
}

function apply(lang: Lang) {
  current = lang
  dayjs.locale(lang)
  document.documentElement.lang = lang
}
apply(current)

export function getLang(): Lang {
  return current
}

/** Dịch một chuỗi tiếng Việt theo ngôn ngữ hiện tại. */
export function t(vi: string, vars?: Record<string, string | number>): string {
  const base = vi.includes('|') ? vi.slice(0, vi.indexOf('|')) : vi
  let s = current === 'en' ? (EN[vi] ?? EN[base] ?? base) : base
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v))
  return s
}

/** Dịch thông điệp do máy chủ sinh ra (lỗi API, diễn biến cảnh báo, trạng thái camera); câu có phần động dịch theo mẫu. */
export function tMsg(msg: string | null | undefined): string {
  if (!msg) return ''
  if (current === 'vi') return msg
  if (EN[msg]) return EN[msg]
  const sent = /^Đã gửi thông báo tới (\d+)\/(\d+) thiết bị \((\d+) người\)(, xóa (\d+) token hết hạn)?$/.exec(msg)
  if (sent) return `Notification sent to ${sent[1]}/${sent[2]} devices (${sent[3]} people)` + (sent[5] ? `, removed ${sent[5]} expired tokens` : '')
  const withNote = /^(Té ngã thật|Báo nhầm) - (.*)$/.exec(msg)
  if (withNote) return `${t(withNote[1])} - ${withNote[2]}`
  return msg
}

interface LangState { lang: Lang; setLang: (l: Lang) => void; toggle: () => void; t: typeof t }
const Ctx = createContext<LangState | null>(null)

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setState] = useState<Lang>(current)
  const setLang = useCallback((l: Lang) => {
    apply(l)
    try {
      localStorage.setItem(KEY, l)
    } catch {
      /* bỏ qua */
    }
    setState(l)
  }, [])
  const toggle = useCallback(() => setLang(current === 'vi' ? 'en' : 'vi'), [setLang])
  useEffect(() => apply(lang), [lang])
  const value = useMemo(() => ({ lang, setLang, toggle, t }), [lang, setLang, toggle])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useI18n(): LangState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useI18n ngoài LangProvider')
  return v
}
