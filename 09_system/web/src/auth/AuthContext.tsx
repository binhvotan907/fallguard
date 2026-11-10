import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler } from '../api/client'
import type { Role, User } from '../api/types'
import { t } from '../i18n'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  loginWithToken: (token: string, user: User) => void
  logout: () => void
  refresh: () => Promise<void>
  can: (...roles: Role[]) => boolean
}

const Ctx = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(Boolean(getToken()))
  const qc = useQueryClient()

  const logout = useCallback(() => {
    setToken(null)
    setUser(null)
    qc.clear()
  }, [qc])

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setLoading(false)
      return
    }
    try {
      const { data } = await api.get<User>('/api/auth/me')
      setUser(data)
    } catch {
      setToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    void refresh()
  }, [logout, refresh])

  const login = useCallback(async (email: string, password: string) => {
    const form = new URLSearchParams({ username: email, password })
    const { data } = await api.post<{ access_token: string; user: User }>('/api/auth/login', form)
    setToken(data.access_token)
    setUser(data.user)
  }, [])

  const loginWithToken = useCallback((token: string, u: User) => {
    setToken(token)
    setUser(u)
  }, [])

  const value = useMemo<AuthState>(
    () => ({ user, loading, login, loginWithToken, logout, refresh, can: (...roles) => !!user && roles.includes(user.role) }),
    [user, loading, login, loginWithToken, logout, refresh],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const v = useContext(Ctx)
  if (!v) throw new Error(t('useAuth ngoài AuthProvider'))
  return v
}
