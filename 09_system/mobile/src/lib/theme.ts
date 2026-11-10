import { usePrefs } from './prefs'

const base = {
  primary: '#2563eb',
  danger: '#e11d48',
  warning: '#d97706',
  success: '#059669',
  violet: '#7c3aed',
  cyan: '#0891b2',
}

const light = {
  ...base,
  dark: false,
  bg: '#f7f8fa',
  surface: '#ffffff',
  surface2: '#f9fafb',
  surface3: '#f1f3f5',
  border: '#e9ebef',
  borderStrong: '#dfe2e7',
  text: '#0b0f19',
  text2: '#374151',
  muted: '#5b6372',
  faint: '#8a919e',
  primarySoft: '#eef2ff',
  dangerSoft: '#fff1f3',
  warningSoft: '#fffbeb',
  successSoft: '#ecfdf5',
}

const dark: typeof light = {
  ...base,
  dark: true,
  bg: '#0a0b0f',
  surface: '#111318',
  surface2: '#14171d',
  surface3: '#1a1d24',
  border: '#1e2128',
  borderStrong: '#262a32',
  text: '#e7e9ee',
  text2: '#c4c9d2',
  muted: '#8b93a1',
  faint: '#6b7280',
  primarySoft: '#172036',
  dangerSoft: '#2a1118',
  warningSoft: '#2a1f0d',
  successSoft: '#0e2620',
}

export type Theme = typeof light

export function useTheme(): Theme {
  return usePrefs().scheme === 'dark' ? dark : light
}

export const FONT = {
  regular: 'MonaSans_400Regular',
  medium: 'MonaSans_500Medium',
  semibold: 'MonaSans_600SemiBold',
  bold: 'MonaSans_700Bold',
  extrabold: 'MonaSans_800ExtraBold',
}
