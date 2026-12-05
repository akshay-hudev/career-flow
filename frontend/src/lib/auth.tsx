import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from 'react'

import { api } from '../api/endpoints'
import type { User } from '../api/types'
import { session } from './session'

interface AuthValue {
  user: User | null
  signIn: (email: string, password: string) => Promise<void>
  signUp: (email: string, name: string, password: string) => Promise<void>
  signOut: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

let cachedUser: User | null = session.user()
let cachedToken: string | null = session.token()
function snapshot(): User | null {
  const token = session.token()
  if (token !== cachedToken) {
    cachedToken = token
    cachedUser = token ? session.user() : null
  }
  return cachedUser
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const user = useSyncExternalStore(session.subscribe, snapshot)

  // Re-validate a stored token once per load; a 401 clears the session.
  useEffect(() => {
    if (session.token()) {
      api.me().then((fresh) => session.save(session.token() ?? '', fresh)).catch(() => undefined)
    }
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const res = await api.login({ email, password })
    session.save(res.access_token, res.user)
  }, [])

  const signUp = useCallback(async (email: string, name: string, password: string) => {
    const res = await api.register({ email, name, password })
    session.save(res.access_token, res.user)
  }, [])

  const signOut = useCallback(() => {
    session.clear()
    queryClient.clear()
  }, [queryClient])

  const value = useMemo(() => ({ user, signIn, signUp, signOut }), [user, signIn, signUp, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
