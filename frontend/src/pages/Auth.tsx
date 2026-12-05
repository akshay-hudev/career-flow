import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { ApiError } from '../api/http'
import { Logo } from '../components/layout/Logo'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { FieldShell, inputClass, TextField } from '../components/ui/Field'
import { Card } from '../components/ui/primitives'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useAuth } from '../lib/auth'

export default function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const isSignup = mode === 'signup'
  useDocumentTitle(isSignup ? 'Create account' : 'Sign in')
  const { signIn, signUp } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setPending(true)
    setError(null)
    try {
      if (isSignup) await signUp(email.trim(), name.trim(), password)
      else await signIn(email.trim(), password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError('Something went wrong.', 0, 'unknown'))
    } finally {
      setPending(false)
    }
  }

  const fieldError = (field: string) => error?.fieldErrors[field]
  const formError = error && Object.keys(error.fieldErrors).length === 0 ? error.message : null

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-ink-50 px-4 py-12">
      <main id="main" className="w-full max-w-sm">
        <div className="mb-8 flex justify-center"><Logo /></div>
        <Card className="p-6 sm:p-8">
          <h1 className="text-xl font-semibold text-ink-900">{isSignup ? 'Create your account' : 'Sign in'}</h1>
          <p className="mt-1 text-sm text-ink-600">
            {isSignup ? 'Upload a resume and start ranking jobs in a minute.' : 'Welcome back.'}
          </p>
          <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate={false}>
            {formError && <Alert tone="error">{formError}</Alert>}
            {isSignup && (
              <TextField label="Full name" name="name" autoComplete="name" required maxLength={100}
                value={name} onChange={(e) => setName(e.target.value)} error={fieldError('name')} />
            )}
            <TextField label="Email" name="email" type="email" autoComplete="email" required
              value={email} onChange={(e) => setEmail(e.target.value)} error={fieldError('email')} />
            <FieldShell label="Password" hint={isSignup ? 'At least 8 characters.' : undefined} error={fieldError('password')}>
              {(a11y) => (
                <div className="relative">
                  <input {...a11y} name="password" type={showPassword ? 'text' : 'password'} required
                    minLength={isSignup ? 8 : 1} maxLength={128}
                    autoComplete={isSignup ? 'new-password' : 'current-password'}
                    value={password} onChange={(e) => setPassword(e.target.value)} className={`${inputClass} pr-10`} />
                  <button type="button" onClick={() => setShowPassword((v) => !v)} aria-pressed={showPassword}
                    className="absolute inset-y-0 right-0 flex items-center rounded-r-lg px-3 text-ink-600 hover:text-ink-900 focus-ring">
                    {showPassword ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
                    <span className="sr-only">{showPassword ? 'Hide password' : 'Show password'}</span>
                  </button>
                </div>
              )}
            </FieldShell>
            <Button type="submit" className="w-full" loading={pending}>
              {isSignup ? 'Create account' : 'Sign in'}
            </Button>
          </form>
        </Card>
        <p className="mt-6 text-center text-sm text-ink-600">
          {isSignup ? 'Already have an account? ' : 'New here? '}
          <Link to={isSignup ? '/login' : '/signup'} state={location.state}
            className="rounded font-medium text-accent-700 underline-offset-2 hover:underline focus-ring">
            {isSignup ? 'Sign in' : 'Create an account'}
          </Link>
        </p>
      </main>
    </div>
  )
}
