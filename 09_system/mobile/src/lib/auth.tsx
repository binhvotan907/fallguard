import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { get, loadSession, normalizeServer, request, saveSession, setUnauthorizedHandler } from './api'
import type { User } from './types'

interface AuthState {
  ready: boolean
  server: string
  user: User | null
  login: (server: string, email: string, password: string) => Promise<void>
  register: (server: string, body: { code: string; full_name: string; email: string; phone?: string | null; password: string }) => Promise<void>
  logout: () => Promise<void>
  refresh: () => Promise<void>
}

const Ctx = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [ready, setReady] = useState(false)
  const [server, setServer] = useState('')
  const [user, setUser] = useState<User | null>(null)

  const logout = useCallback(async () => {
    await saveSession(server, null)
    setUser(null)
    qc.clear()
  }, [server, qc])

  const refresh = useCallback(async () => {
    setUser(await get<User>('/api/auth/me'))
  }, [])

  useEffect(() => {
    void (async () => {
      const s = await loadSession()
      setServer(s.server)
      if (s.server && s.token) {
        try {
          setUser(await get<User>('/api/auth/me'))
        } catch {
          /* token hết hạn hoặc mất mạng: về màn đăng nhập */
        }
      }
      setReady(true)
    })()
  }, [])

  useEffect(() => setUnauthorizedHandler(() => void logout()), [logout])

  const login = useCallback(async (srv: string, email: string, password: string) => {
    const url = normalizeServer(srv)
    await saveSession(url, null)
    const r = await request<{ access_token: string; user: User }>('/api/auth/login', { form: { username: email.trim(), password } })
    await saveSession(url, r.access_token)
    setServer(url)
    setUser(r.user)
  }, [])

  /** Người nhà tự tạo tài khoản bằng mã mời (được gán sẵn camera trong mã). */
  const register = useCallback(async (srv: string, body: { code: string; full_name: string; email: string; phone?: string | null; password: string }) => {
    const url = normalizeServer(srv)
    await saveSession(url, null)
    const r = await request<{ access_token: string; user: User }>('/api/auth/register', { method: 'POST', body: { ...body, email: body.email.trim() } })
    await saveSession(url, r.access_token)
    setServer(url)
    setUser(r.user)
  }, [])

  const value = useMemo(() => ({ ready, server, user, login, register, logout, refresh }), [ready, server, user, login, register, logout, refresh])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth ngoài AuthProvider')
  return v
}
