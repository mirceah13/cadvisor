'use client'

import { useState } from 'react'
import Link from 'next/link'
import axios from 'axios'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { messages } from '../messages'

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const all = useMessages(messages)
  const m = all.forgot
  const s = all.shared

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')

    try {
      await axios.post(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/forgot-password`, { email })
    } catch {
      // Intentionally silent — we always show the success message to avoid enumeration
    } finally {
      setLoading(false)
      setSubmitted(true)
    }
  }

  return (
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">
            {m.title}
          </h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.subtitle}
          </p>
        </div>

        {submitted ? (
          <div className="rounded-md border p-6 text-center space-y-3">
            <p className="text-sm text-foreground font-medium">{m.checkEmail}</p>
            <p className="text-sm text-muted-foreground">
              {m.sent(<strong key="email">{email}</strong>)}
            </p>
            <Link href="/auth/login" className="text-sm text-primary hover:underline">
              {s.backToSignIn}
            </Link>
          </div>
        ) : (
          <form className="space-y-5" onSubmit={handleSubmit}>
            {error && (
              <div className="notice border-destructive/40 bg-destructive/10">
                <p className="text-sm text-destructive">{error}</p>
              </div>
            )}
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-foreground mb-2">
                {s.email}
              </label>
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="field"
                placeholder={s.emailPlaceholder}
              />
            </div>
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? m.sending : m.send}
            </Button>
            <p className="text-center text-sm text-muted-foreground">
              <Link href="/auth/login" className="text-primary hover:underline">
                {s.backToSignIn}
              </Link>
            </p>
          </form>
        )}
      </AuthShell>
  )
}
