import axios, { AxiosError } from 'axios'
import { t, tMsg } from '../i18n'

const TOKEN_KEY = 'fallguard.token'

export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* trình duyệt chặn storage: phiên chỉ sống trong tab */
  }
}

export const api = axios.create({ baseURL: API_BASE, timeout: 20000 })

api.interceptors.request.use((cfg) => {
  const t = getToken()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

api.interceptors.response.use(
  (r) => r,
  (err: AxiosError) => {
    if (err.response?.status === 401 && !err.config?.url?.includes('/api/auth/login')) onUnauthorized?.()
    return Promise.reject(err)
  },
)

export function errorMessage(err: unknown): string {
  const e = err as AxiosError<{ detail?: unknown }>
  const d = e?.response?.data?.detail
  if (typeof d === 'string') return tMsg(d)
  if (Array.isArray(d) && d.length) {
    const first = d[0] as { msg?: string; loc?: string[] }
    return `${first.loc?.slice(1).join('.') ?? ''}: ${first.msg ?? t('Dữ liệu không hợp lệ')}`
  }
  if (e?.code === 'ERR_NETWORK') return t('Không kết nối được máy chủ')
  return e?.message ?? t('Có lỗi xảy ra')
}

/** URL có kèm token cho <img>/MJPEG (không gắn được header Authorization). */
export function authUrl(path: string): string {
  const t = getToken()
  const sep = path.includes('?') ? '&' : '?'
  return `${API_BASE}${path}${t ? `${sep}access_token=${encodeURIComponent(t)}` : ''}`
}

export function wsUrl(path: string): string {
  const base = API_BASE || window.location.origin
  const u = new URL(path, base)
  u.protocol = u.protocol === 'https:' ? 'wss:' : 'ws:'
  const t = getToken()
  if (t) u.searchParams.set('token', t)
  return u.toString()
}
