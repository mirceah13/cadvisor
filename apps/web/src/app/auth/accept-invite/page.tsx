'use client'

import { useEffect, useState, Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import axios from 'axios'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { label } from '@/lib/i18n/common'
import { messages } from '../messages'

const API = `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/v1/organizations/invitations`

const inputClass =
  'field'

interface Invitation {
  organization: string
  email: string
  role: string
  has_account: boolean
}

function AcceptInviteForm() {
  const router = useLoadingRouter()
  const searchParams = useSearchParams()
  const token = searchParams.get('token') || ''
  const all = useMessages(messages)
  const m = all.invite
  const s = all.shared

  const [invitation, setInvitation] = useState<Invitation | null>(null)
  const [checking, setChecking] = useState(true)
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  // Show who is inviting and to what before asking for anything
  useEffect(() => {
    if (!token) {
      setChecking(false)
      return
    }
    axios
      .get<Invitation>(`${API}/lookup`, { params: { token } })
      .then((res) => setInvitation(res.data))
      .catch(() => setInvitation(null))
      .finally(() => setChecking(false))
  }, [token])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!invitation) return
    if (!invitation.has_account && password !== confirm) {
      setError(s.passwordsDoNotMatch)
      return
    }
    setLoading(true)
    setError('')

    try {
      await axios.post(
        `${API}/accept`,
        invitation.has_account ? { token } : { token, full_name: fullName, password }
      )
      setSuccess(true)
      setTimeout(() => router.push('/auth/login'), 2500)
    } catch (err: any) {
      const detail = err.response?.data?.detail
      setError(
        typeof detail === 'string'
          ? detail
          : Array.isArray(detail) && detail[0]?.msg
            ? String(detail[0].msg).replace(/^Value error, /, '')
            : m.failed
      )
    } finally {
      setLoading(false)
    }
  }

  if (checking) {
    return <p className="text-center text-sm text-muted-foreground">{m.checking}</p>
  }

  if (!invitation) {
    return (
      <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
        <p className="text-sm text-destructive">
          {m.invalid}
        </p>
        <Link href="/auth/login" className="mt-3 inline-block text-sm text-primary hover:underline">
          {m.goToSignIn}
        </Link>
      </div>
    )
  }

  if (success) {
    return (
      <div className="rounded-md border p-6 text-center space-y-2">
        <p className="text-sm font-medium text-foreground">{m.joined(invitation.organization)}</p>
        <p className="text-sm text-muted-foreground">{s.redirecting}</p>
      </div>
    )
  }

  return (
    <form className="space-y-5" onSubmit={handleSubmit}>
      <div className="rounded-md border p-4 text-sm text-muted-foreground">
        {m.joining(
          <span key="organization" className="font-medium text-foreground">{invitation.organization}</span>,
          <span key="role" className="font-medium text-foreground">{label(s.roles, invitation.role)}</span>,
          <span key="email" className="font-medium text-foreground">{invitation.email}</span>
        )}
      </div>

      {error && (
        <div className="notice border-destructive/40 bg-destructive/10">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}

      {invitation.has_account ? (
        <p className="text-sm text-muted-foreground">
          {m.hasAccount}
        </p>
      ) : (
        <>
          <div>
            <label htmlFor="fullName" className="block text-sm font-medium text-foreground mb-2">{m.yourName}</label>
            <input
              id="fullName"
              type="text"
              required
              autoComplete="name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-foreground mb-2">{m.choosePassword}</label>
            <input
              id="password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputClass}
            />
            <p className="mt-1 text-xs text-muted-foreground">
              {m.passwordHint}
            </p>
          </div>
          <div>
            <label htmlFor="confirm" className="block text-sm font-medium text-foreground mb-2">{m.confirmPassword}</label>
            <input
              id="confirm"
              type="password"
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className={inputClass}
            />
          </div>
        </>
      )}

      <Button type="submit" className="w-full" disabled={loading}>
        {loading ? m.joiningNow : invitation.has_account ? m.accept : m.createAndJoin}
      </Button>
    </form>
  )
}

export default function AcceptInvitePage() {
  const m = useMessages(messages).invite
  return (
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">{m.title}</h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">{m.subtitle}</p>
        </div>
        <Suspense fallback={null}>
          <AcceptInviteForm />
        </Suspense>
      </AuthShell>
  )
}
