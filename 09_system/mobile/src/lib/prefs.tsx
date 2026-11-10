import { storage } from './storage'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useColorScheme } from 'react-native'
import { EN } from './en'

export type Lang = 'vi' | 'en'
export type ThemePref = 'system' | 'light' | 'dark'

interface Prefs {
  ready: boolean
  lang: Lang
  setLang: (l: Lang) => void
  themePref: ThemePref
  setThemePref: (p: ThemePref) => void
  scheme: 'light' | 'dark'
  t: (vi: string, vars?: Record<string, string | number>) => string
}

const Ctx = createContext<Prefs | null>(null)

/** Dịch: khóa là câu tiếng Việt; tiếng Anh tra trong EN, thiếu thì giữ nguyên. Hỗ trợ {biến}. */
function translate(lang: Lang, vi: string, vars?: Record<string, string | number>) {
  let s = lang === 'en' ? EN[vi] ?? vi : vi
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v))
  return s
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const sys = useColorScheme()
  const [ready, setReady] = useState(false)
  const [lang, setLangState] = useState<Lang>('vi')
  const [themePref, setPrefState] = useState<ThemePref>('system')

  useEffect(() => {
    void (async () => {
      const [l, p] = await Promise.all([storage.get('fallguard.lang'), storage.get('fallguard.theme')])
      if (l === 'vi' || l === 'en') setLangState(l)
      if (p === 'system' || p === 'light' || p === 'dark') setPrefState(p)
      setReady(true)
    })()
  }, [])

  const setLang = useCallback((l: Lang) => { setLangState(l); void storage.set('fallguard.lang', l) }, [])
  const setThemePref = useCallback((p: ThemePref) => { setPrefState(p); void storage.set('fallguard.theme', p) }, [])
  const scheme: 'light' | 'dark' = themePref === 'system' ? (sys === 'dark' ? 'dark' : 'light') : themePref
  const t = useCallback((vi: string, vars?: Record<string, string | number>) => translate(lang, vi, vars), [lang])

  const value = useMemo(() => ({ ready, lang, setLang, themePref, setThemePref, scheme, t }), [ready, lang, setLang, themePref, setThemePref, scheme, t])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function usePrefs() {
  const v = useContext(Ctx)
  if (!v) throw new Error('usePrefs ngoài PrefsProvider')
  return v
}

export const useT = () => usePrefs().t
