import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { endpoints, readError, setToken } from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [permissions, setPermissions] = useState([])
  const [navigation, setNavigation] = useState([])
  const [loading, setLoading] = useState(true)

  // Re-hydrate the session on refresh. Role and permissions always come back
  // from the server - the client never decides what it is allowed to do.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const { data } = await endpoints.me()
        if (cancelled) return
        setToken(data.access_token)
        setUser(data.user)
        setPermissions(data.permissions)
        setNavigation(data.navigation)
      } catch {
        setToken(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [])

  const login = useCallback(async (username, password) => {
    try {
      const { data } = await endpoints.login({ username, password })
      setToken(data.access_token)
      setUser(data.user)
      setPermissions(data.permissions)
      setNavigation(data.navigation)
      return { ok: true }
    } catch (error) {
      return { ok: false, message: readError(error) }
    }
  }, [])

  const logout = useCallback(async () => {
    try { await endpoints.logout() } catch { /* token may already be expired */ }
    setToken(null)
    setUser(null)
    setPermissions([])
    setNavigation([])
  }, [])

  const can = useCallback((permission) => permissions.includes(permission), [permissions])

  const value = useMemo(
    () => ({ user, permissions, navigation, loading, login, logout, can }),
    [user, permissions, navigation, loading, login, logout, can],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
