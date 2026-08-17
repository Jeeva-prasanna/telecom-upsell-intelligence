import { useState } from 'react'
import { AlertCircle, Eye, EyeOff, Loader2, ShieldCheck } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export default function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function onSubmit(event) {
    event.preventDefault()
    setError('')
    if (!username.trim() || !password) {
      setError('Enter both your username and password.')
      return
    }
    setBusy(true)
    const result = await login(username.trim(), password)
    if (!result.ok) setError(result.message)
    setBusy(false)
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      {/* Left: the pitch */}
      <div className="relative hidden lg:flex flex-col justify-between bg-navy-900 p-12 text-white">
        <div className="flex items-center gap-2.5">
          <div className="grid h-9 w-9 place-items-center rounded-md bg-brand-500">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <span className="text-sm font-semibold">Telecom Upsell Intelligence</span>
        </div>

        <div className="max-w-lg">
          <h1 className="text-4xl font-semibold leading-tight">Upsell Intelligence</h1>
          <p className="mt-3 text-lg text-brand-300 font-medium">
            Predict. Explain. Prioritize. Act.
          </p>
          <p className="mt-6 text-slate-300 leading-relaxed">
            We don&apos;t just predict which customers are likely to upsell. We help
            telecom analysts decide who to contact first, explain why the customer
            is a strong opportunity, and recommend the next outreach action.
          </p>
        </div>

        <p className="text-xs text-slate-500">
          Internal analytics platform · Authorised employees only
        </p>
      </div>

      {/* Right: sign in */}
      <div className="flex items-center justify-center p-6 sm:p-12 bg-white">
        <div className="w-full max-w-sm">
          <div className="lg:hidden mb-8 flex items-center gap-2.5">
            <div className="grid h-9 w-9 place-items-center rounded-md bg-brand-500 text-white">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">Upsell Intelligence</p>
              <p className="text-xs text-slate-500">Predict. Explain. Prioritize. Act.</p>
            </div>
          </div>

          <h2 className="text-2xl font-semibold text-slate-900">Sign In</h2>
          <p className="mt-1 text-sm text-slate-500">
            Use your telecom platform credentials.
          </p>

          <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="username" className="label">Username</label>
              <input
                id="username" name="username" type="text" autoComplete="username"
                className={`input ${error ? 'input-error' : ''}`}
                value={username} onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. analyst" autoFocus required
              />
            </div>

            <div>
              <label htmlFor="password" className="label">Password</label>
              <div className="relative">
                <input
                  id="password" name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className={`input pr-10 ${error ? 'input-error' : ''}`}
                  value={password} onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••" required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-400 hover:text-slate-600"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div role="alert" className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 px-3 py-2">
                <AlertCircle className="h-4 w-4 text-red-600 mt-0.5 shrink-0" aria-hidden="true" />
                <p className="text-sm text-red-700">{error}</p>
              </div>
            )}

            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              {busy ? 'Signing in…' : 'Sign In'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
