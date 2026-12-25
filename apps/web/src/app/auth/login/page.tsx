'use client'

import { useState, Suspense } from 'react'
import { signIn } from 'next-auth/react'
import { useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from '../messages'

function LoginPageInner() {
  const router = useLoadingRouter()
  const searchParams = useSearchParams()
  const callbackUrl = searchParams.get('callbackUrl') || '/dashboard'
  const error = searchParams.get('error')
  const all = useMessages(messages)
  const m = all.login
  const s = all.shared

  const [email, setEmail] = useState('mirceah13@yahoo.com')
  const [password, setPassword] = useState('TestPassword123!')
  const [rememberMe, setRememberMe] = useState(false)
  const [loading, setLoading] = useState(false)
  const [authError, setAuthError] = useState('')
  // Set when the password was right but the organization was deleted and is waiting to be removed
  const [deleted, setDeleted] = useState<{ organization: string; removed_after: string | null; can_restore: boolean } | null>(null)
  const fmt = useFormat()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setAuthError('')
    setDeleted(null)

    try {
      const result = await signIn('credentials', {
        email,
        password,
        remember: rememberMe ? 'true' : 'false',
        redirect: false,
        callbackUrl
      })

      if (result?.error) {
        let detail: any = null
        try {
          detail = JSON.parse(result.error)
        } catch {
          detail = null
        }
        if (detail?.code === 'organization_deleted') {
          setDeleted(detail)
        } else {
          setAuthError(m.invalid)
        }
      } else if (result?.ok) {
        router.push(callbackUrl)
      } else {
        setAuthError(m.failed)
      }
    } catch (error) {
      console.error('Login error:', error)
      setAuthError(m.unexpected)
    } finally {
      setLoading(false)
    }
  }

  const restore = async () => {
    setLoading(true)
    setAuthError('')
    try {
      const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
      const response = await fetch(`${api}/api/v1/auth/restore-organization`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      if (!response.ok) {
        setAuthError(m.restoreFailed)
        return
      }
      setDeleted(null)
      const result = await signIn('credentials', { email, password, redirect: false, callbackUrl })
      if (result?.ok) router.push(callbackUrl)
      else setAuthError(m.failed)
    } catch {
      setAuthError(m.unexpected)
    } finally {
      setLoading(false)
    }
  }

  const handleOAuthSignIn = async (provider: string) => {
    setLoading(true)
    await signIn(provider, { callbackUrl })
  }

  return (
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">
            {m.title}
          </h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.orCreate((text) => (
              <LoadingLink key="signup" href="/auth/signup" className="font-semibold text-primary-deep underline-offset-4 hover:underline dark:text-primary">
                {text}
              </LoadingLink>
            ))}
          </p>
        </div>

        {(error || authError) && (
          <div className="notice border-destructive/40 bg-destructive/10">
            <p className="text-sm text-destructive">
              {authError || m.authFailed}
            </p>
          </div>
        )}

        {deleted && (
          <div role="alert" className="notice border-destructive/40 bg-destructive/10 space-y-2">
            <p className="text-sm font-semibold">{m.orgDeleted(deleted.organization)}</p>
            <p className="text-sm">
              {deleted.removed_after ? m.orgDeletedUntil(fmt.date(deleted.removed_after)) : null}{' '}
              {deleted.can_restore ? m.orgDeletedOwner : m.orgDeletedMember}
            </p>
            {deleted.can_restore && (
              <Button type="button" onClick={restore} disabled={loading}>
                {m.restore}
              </Button>
            )}
          </div>
        )}

        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
          <div className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-foreground mb-2">
                {s.email}
              </label>
              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="field"
                placeholder={s.emailPlaceholder}
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-foreground mb-2">
                {s.password}
              </label>
              <input
                id="password"
                name="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="field"
                placeholder="••••••••"
              />
            </div>
          </div>

          <div className="flex items-center justify-between">
            <div className="flex items-center">
              <input
                id="remember-me"
                name="remember-me"
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="h-4 w-4 rounded-[3px] border-input"
              />
              <label htmlFor="remember-me" className="ml-2 block text-sm text-foreground">
                {m.remember}
              </label>
            </div>

            <div className="text-sm">
              <LoadingLink href="/auth/forgot-password" className="font-semibold text-primary-deep underline-offset-4 hover:underline dark:text-primary">
                {m.forgot}
              </LoadingLink>
            </div>
          </div>

          <Button
            type="submit"
            className="w-full"
            disabled={loading}
          >
            {loading ? m.signingIn : m.signIn}
          </Button>
        </form>

        {/* OAuth providers are currently disabled. To enable, configure providers in lib/auth.ts */}
        {false && (
        <div className="mt-6">
          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-sm">
              <span className="bg-card px-2 text-muted-foreground">{m.orContinueWith}</span>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-3 gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => handleOAuthSignIn('google')}
              disabled={loading}
              className="w-full hover:bg-accent transition-colors"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24">
                <path
                  fill="currentColor"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="currentColor"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="currentColor"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                />
                <path
                  fill="currentColor"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                />
              </svg>
              <span className="sr-only">{m.signInWith('Google')}</span>
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={() => handleOAuthSignIn('apple')}
              disabled={loading}
              className="w-full"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
                <path d="M17.05 20.28c-.98.95-2.05.88-3.08.4-1.09-.5-2.08-.48-3.24 0-1.44.62-2.2.44-3.06-.4C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.8 1.18-.24 2.31-.93 3.57-.84 1.51.12 2.65.72 3.4 1.8-3.12 1.87-2.38 5.98.48 7.13-.57 1.5-1.31 2.99-2.54 4.09l.01-.01zM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25z" />
              </svg>
              <span className="sr-only">{m.signInWith('Apple')}</span>
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={() => handleOAuthSignIn('microsoft')}
              disabled={loading}
              className="w-full"
            >
              <svg className="h-5 w-5" viewBox="0 0 23 23">
                <path fill="#f3f3f3" d="M0 0h23v23H0z" />
                <path fill="#f35325" d="M1 1h10v10H1z" />
                <path fill="#81bc06" d="M12 1h10v10H12z" />
                <path fill="#05a6f0" d="M1 12h10v10H1z" />
                <path fill="#ffba08" d="M12 12h10v10H12z" />
              </svg>
              <span className="sr-only">{m.signInWith('Microsoft')}</span>
            </Button>
          </div>
        </div>
        )}
      </AuthShell>
  )
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginPageInner />
    </Suspense>
  )
}
