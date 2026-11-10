import { theme as antdTheme, type ThemeConfig } from 'antd'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { t } from './i18n'

type Mode = 'light' | 'dark'
const KEY = 'fallguard.theme'
export const FONT = "'Mona Sans Variable', 'Mona Sans', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

// Màu dùng cho biểu đồ / trạng thái (cùng giá trị ở cả 2 chế độ)
export const BRAND = {
  primary: '#2563eb',
  primary2: '#4f46e5',
  cyan: '#0891b2',
  danger: '#e11d48',
  warning: '#d97706',
  success: '#059669',
  violet: '#7c3aed',
  slate: '#94a3b8',
}

const Ctx = createContext<{ mode: Mode; toggle: () => void } | null>(null)

function initial(): Mode {
  try {
    const s = localStorage.getItem(KEY)
    if (s === 'light' || s === 'dark') return s
  } catch {
    /* bỏ qua */
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function ThemeModeProvider({ children }: { children: (cfg: ThemeConfig) => ReactNode }) {
  const [mode, setMode] = useState<Mode>(initial)
  const toggle = useCallback(() => setMode((m) => (m === 'dark' ? 'light' : 'dark')), [])
  useEffect(() => {
    document.documentElement.dataset.theme = mode
    try {
      localStorage.setItem(KEY, mode)
    } catch {
      /* bỏ qua */
    }
  }, [mode])
  const cfg = useMemo<ThemeConfig>(() => {
    const dark = mode === 'dark'
    return {
      algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
      token: {
        colorPrimary: BRAND.primary,
        colorError: BRAND.danger,
        colorWarning: BRAND.warning,
        colorSuccess: BRAND.success,
        colorInfo: BRAND.primary,
        colorLink: BRAND.primary,
        fontFamily: FONT,
        fontSize: 14,
        borderRadius: 8,
        borderRadiusLG: 12,
        borderRadiusSM: 6,
        controlHeight: 34,
        colorBgLayout: dark ? '#0a0b0f' : '#f7f8fa',
        colorBgContainer: dark ? '#111318' : '#ffffff',
        colorBgElevated: dark ? '#16191f' : '#ffffff',
        colorBorder: dark ? '#262a32' : '#dfe2e7',
        colorBorderSecondary: dark ? '#1e2128' : '#e9ebef',
        colorText: dark ? '#e7e9ee' : '#0b0f19',
        colorTextSecondary: dark ? '#8b93a1' : '#5b6372',
        colorTextTertiary: dark ? '#6b7280' : '#8a919e',
        colorFillAlter: dark ? '#15181e' : '#f9fafb',
        boxShadow: dark ? '0 8px 24px rgba(0,0,0,.5)' : '0 8px 24px rgba(15,23,42,.08), 0 2px 6px rgba(15,23,42,.04)',
        boxShadowSecondary: dark ? '0 12px 32px rgba(0,0,0,.55)' : '0 12px 32px rgba(15,23,42,.10), 0 2px 8px rgba(15,23,42,.05)',
      },
      components: {
        Layout: { headerBg: 'transparent', bodyBg: 'transparent', siderBg: 'transparent' },
        Card: { headerFontSize: 14, headerHeight: 48, paddingLG: 20 },
        Menu: {
          itemHeight: 36, itemBorderRadius: 8, itemMarginInline: 8, itemMarginBlock: 2, iconSize: 16, collapsedIconSize: 17,
          itemBg: 'transparent', subMenuItemBg: 'transparent',
          itemColor: dark ? '#a3aab8' : '#4b5563', itemHoverColor: dark ? '#f3f4f6' : '#0b0f19',
          itemHoverBg: dark ? '#1a1d24' : '#f1f3f5', itemSelectedBg: dark ? '#1c2230' : '#eef2ff',
          itemSelectedColor: dark ? '#ffffff' : '#1d4ed8', groupTitleColor: dark ? '#5d6472' : '#9aa1ad', groupTitleFontSize: 11.5,
          collapsedWidth: 64,
        },
        Table: {
          headerBg: dark ? '#14171d' : '#f9fafb', headerColor: dark ? '#8b93a1' : '#5b6372', headerSplitColor: 'transparent',
          rowHoverBg: dark ? '#161a21' : '#f8fafc', cellPaddingBlock: 12, cellPaddingBlockSM: 8,
        },
        Button: { primaryShadow: 'none', defaultShadow: 'none', dangerShadow: 'none', fontWeight: 550 },
        Tag: { defaultBg: dark ? '#1a1d24' : '#f3f4f6' },
        Segmented: { itemSelectedBg: dark ? '#262b35' : '#ffffff', trackBg: dark ? '#14171d' : '#eef0f3', trackPadding: 3 },
        Modal: { borderRadiusLG: 14 },
        Tooltip: { fontSize: 12.5 },
        Badge: { textFontSizeSM: 11 },
      },
    }
  }, [mode])
  return <Ctx.Provider value={{ mode, toggle }}>{children(cfg)}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useThemeMode() {
  const v = useContext(Ctx)
  if (!v) throw new Error(t('useThemeMode ngoài ThemeModeProvider'))
  return v
}
