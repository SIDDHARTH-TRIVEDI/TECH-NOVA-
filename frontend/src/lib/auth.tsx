import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, change, get, SIGNED_OUT } from './api'
import type { Me } from './types'

interface Auth {
  user: Me | null | undefined // undefined while checking for an existing session
  error: string
  setUser: (user: Me | null) => void
  signIn: (email: string, password: string) => Promise<Me>
  signOut: () => Promise<void>
}

const Context = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null | undefined>(undefined)
  const [error, setError] = useState('')

  useEffect(() => {
    const out = () => setUser(null)
    window.addEventListener(SIGNED_OUT, out)
    get<Me>('/auth/me').then(setUser, (reason: ApiError) => {
      if (reason.status !== 401) setError(reason.message)
      setUser(null)
    })
    return () => window.removeEventListener(SIGNED_OUT, out)
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const me = await change<Me>('POST', '/auth/login', { email, password })
    setUser(me)
    setError('')
    return me
  }, [])
  const signOut = useCallback(async () => {
    await change('POST', '/auth/logout').catch(() => undefined)
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, error, setUser, signIn, signOut }), [user, error, signIn, signOut])
  return <Context value={value}>{children}</Context>
}

export function useAuth(): Auth {
  const value = useContext(Context)
  if (!value) throw new Error('useAuth needs an AuthProvider')
  return value
}

/** For pages behind sign-in. */
export function useMe(): Me & { can: (permission: string) => boolean } {
  const { user } = useAuth()
  if (!user) throw new Error('This page needs a signed-in user')
  return useMemo(() => ({ ...user, can: (permission: string) => user.permissions.includes(permission) }), [user])
}
