import { storage } from './storage'

const K_URL = 'fallguard.server'
const K_TOKEN = 'fallguard.token'

let baseUrl = ''
let token: string | null = null
let onUnauthorized: (() => void) | null = null

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export function normalizeServer(input: string): string {
  let s = input.trim().replace(/\/+$/, '')
  if (!/^https?:\/\//i.test(s)) s = `http://${s}`
  // chỉ giữ scheme + tên miền (+ cổng): người dùng hay dán cả địa chỉ trang web (vd .../login) → POST sẽ trúng trang web, lỗi 405
  const origin = s.match(/^https?:\/\/[^/?#\s]+/i)
  if (origin) s = origin[0]
  if (!/:\d+$/.test(s.replace(/^https?:\/\//i, '')) && s.startsWith('http://')) s = `${s}:8000`
  return s
}

export async function loadSession(): Promise<{ server: string; token: string | null }> {
  baseUrl = (await storage.get(K_URL)) ?? ''
  token = await storage.get(K_TOKEN)
  return { server: baseUrl, token }
}

export async function saveSession(server: string, t: string | null) {
  baseUrl = server
  token = t
  await storage.set(K_URL, server)
  if (t) await storage.set(K_TOKEN, t)
  else await storage.del(K_TOKEN)
}

export const getServer = () => baseUrl
export const getToken = () => token
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn }

function detail(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d.length) return String((d[0] as { msg?: string }).msg ?? 'Dữ liệu không hợp lệ')
  return `Lỗi máy chủ (${status})`
}

export async function request<T>(path: string, opts: { method?: string; body?: unknown; form?: Record<string, string>; timeout?: number } = {}): Promise<T> {
  if (!baseUrl) throw new ApiError(0, 'Chưa cấu hình địa chỉ máy chủ')
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), opts.timeout ?? 15000)
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  let body: string | undefined
  if (opts.form) {
    headers['Content-Type'] = 'application/x-www-form-urlencoded'
    body = Object.entries(opts.form).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&')
  } else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(`${baseUrl}${path}`, { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body, signal: ctrl.signal })
  } catch {
    throw new ApiError(0, 'Không kết nối được máy chủ. Kiểm tra wifi và địa chỉ máy chủ.')
  } finally {
    clearTimeout(timer)
  }
  const text = await res.text()
  const json = text ? (() => { try { return JSON.parse(text) } catch { return text } })() : null
  if (!res.ok) {
    if (res.status === 401 && !path.includes('/auth/login')) onUnauthorized?.()
    throw new ApiError(res.status, detail(json, res.status))
  }
  return json as T
}

export const get = <T>(path: string) => request<T>(path)
export const post = <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: body ?? {} })
export const patch = <T>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body })
export const put = <T>(path: string, body: unknown) => request<T>(path, { method: 'PUT', body })

/** URL kèm token cho ảnh / MJPEG (không gắn header được). */
export function authUrl(path: string): string {
  const sep = path.includes('?') ? '&' : '?'
  return `${baseUrl}${path}${token ? `${sep}access_token=${encodeURIComponent(token)}` : ''}`
}

export function wsUrl(path: string): string {
  return `${baseUrl.replace(/^http/i, 'ws')}${path}?token=${encodeURIComponent(token ?? '')}`
}

/** Tải file (multipart) có báo tiến độ - fetch của React Native không báo tiến độ nên dùng XMLHttpRequest. */
export function upload<T>(path: string, file: { uri: string; name: string; type: string; file?: Blob }, fields: Record<string, string>,
  onProgress?: (p: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    if (!baseUrl) return reject(new ApiError(0, 'Chưa cấu hình địa chỉ máy chủ'))
    const fd = new FormData()
    Object.entries(fields).forEach(([k, v]) => fd.append(k, v))
    // web (Expo web) có Blob thật; iOS / Android truyền {uri, name, type}
    if (file.file) fd.append('file', file.file, file.name)
    else fd.append('file', { uri: file.uri, name: file.name, type: file.type } as unknown as Blob)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${baseUrl}${path}`)
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    xhr.setRequestHeader('Accept', 'application/json')
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress?.(e.loaded / e.total) }
    xhr.onload = () => {
      const json = (() => { try { return JSON.parse(xhr.responseText) } catch { return null } })()
      if (xhr.status >= 200 && xhr.status < 300) resolve(json as T)
      else {
        if (xhr.status === 401) onUnauthorized?.()
        reject(new ApiError(xhr.status, detail(json, xhr.status)))
      }
    }
    xhr.onerror = () => reject(new ApiError(0, 'Không kết nối được máy chủ. Kiểm tra wifi và địa chỉ máy chủ.'))
    xhr.send(fd)
  })
}

export const del = <T>(path: string) => request<T>(path, { method: 'DELETE' })
