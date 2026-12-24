'use client'

import { useState, Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import axios from 'axios'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { messages } from '../messages'

function ResetPasswordForm() {
  const router = useLoadingRouter()
  const searchParams = useSearchParams()
  const token = searchParams.get('token') || ''
  const all = useMessages(messages)
  const m = all.reset
  const s = all.shared

  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (password !== confirm) {
      setError(s.passwordsDoNotMatch)
      return
    }
    setLoading(true)
    setError('')

    try {
      await axios.post(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/reset-password`, {
        token,
        new_password: password,
      })
      setSuccess(true)
      setTimeout(() => router.push('/auth/login'), 2500)
    } catch (err: any) {
      setError(err.response?.data?.detail || m.failed)
    } finally {
      setLoading(false)
    }
  }

  if (!token) {
    return (
      <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
        <p className="text-sm text-destructive">{m.invalidLink}</p>
        <Link href="/auth/forgot-password" className="mt-3 inline-block text-sm text-primary hover:underline">
          {m.requestNew}
        </Link>
      </div>
    )
  }

  if (success) {
    return (
      <div className="rounded-md border p-6 text-center space-y-2">
        <p className="text-sm font-medium text-foreground">{m.done}</p>
        <p className="text-sm text-muted-foreground">{s.redirecting}</p>
      </div>
    )
  }

  return (
    <form className="space-y-5" onSubmit={handleSubmit}>
      {error && (
        <div className="notice border-destructive/40 bg-destructive/10">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}
      <div>
        <label htmlFor="password" className="block text-sm font-medium text-foreground mb-2">{m.newPassword}</label>
        <input
          id="password"
          type="password"
          required
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="field"
          placeholder="••••••••"
        />
      </div>
      <div>
        <label htmlFor="confirm" className="block text-sm font-medium text-foreground mb-2">{m.confirmNewPassword}</label>
        <input
          id="confirm"
          type="password"
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          className="field"
          placeholder="••••••••"
        />
      </div>
      <Button type="submit" className="w-full" disabled={loading}>
        {loading ? m.resetting : m.submit}
      </Button>
      <p className="text-center text-sm text-muted-foreground">
        <Link href="/auth/login" className="text-primary hover:underline">{s.backToSignIn}</Link>
      </p>
    </form>
  )
}

export default function ResetPasswordPage() {
  const m = useMessages(messages).reset
  return (
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">{m.title}</h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.subtitle}
          </p>
        </div>
        <Suspense fallback={null}>
          <ResetPasswordForm />
        </Suspense>
      </AuthShell>
  )
}
