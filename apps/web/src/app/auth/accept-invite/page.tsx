'use client'

import { useEffect, useState, Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import axios from 'axios'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'

const API = `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/v1/organizations/invitations`

const inputClass =
  'block w-full rounded-md border border-input bg-background px-3 py-2 text-foreground placeholder:text-muted-foreground shadow-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 sm:text-sm'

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
      setError('Passwords do not match')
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
            : 'Could not accept the invitation. The link may have expired.'
      )
    } finally {
      setLoading(false)
    }
  }

  if (checking) {
    return <p className="text-center text-sm text-muted-foreground">Checking your invitation…</p>
  }

  if (!invitation) {
    return (
      <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
        <p className="text-sm text-destructive">
          This invitation link is invalid or has expired. Ask the person who invited you to send a new one.
        </p>
        <Link href="/auth/login" className="mt-3 inline-block text-sm text-primary hover:underline">
          Go to sign in
        </Link>
      </div>
    )
  }

  if (success) {
    return (
      <div className="rounded-md border p-6 text-center space-y-2">
        <p className="text-sm font-medium text-foreground">You have joined {invitation.organization}</p>
        <p className="text-sm text-muted-foreground">Redirecting to sign in…</p>
      </div>
    )
  }

  return (
    <form className="space-y-5" onSubmit={handleSubmit}>
      <div className="rounded-md border p-4 text-sm text-muted-foreground">
        You are joining <span className="font-medium text-foreground">{invitation.organization}</span> as{' '}
        <span className="font-medium text-foreground">{invitation.role}</span>, with the address{' '}
        <span className="font-medium text-foreground">{invitation.email}</span>.
      </div>

      {error && (
        <div className="rounded-md bg-destructive/10 border border-destructive/20 p-3">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}

      {invitation.has_account ? (
        <p className="text-sm text-muted-foreground">
          You already have a CADVisor account with this address. Accept to join, then sign in with your existing
          password.
        </p>
      ) : (
        <>
          <div>
            <label htmlFor="fullName" className="block text-sm font-medium text-foreground mb-2">Your name</label>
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
            <label htmlFor="password" className="block text-sm font-medium text-foreground mb-2">Choose a password</label>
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
              At least 8 characters with uppercase, lowercase, a number and a special character.
            </p>
          </div>
          <div>
            <label htmlFor="confirm" className="block text-sm font-medium text-foreground mb-2">Confirm password</label>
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
        {loading ? 'Joining…' : invitation.has_account ? 'Accept invitation' : 'Create account and join'}
      </Button>
    </form>
  )
}

export default function AcceptInvitePage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <Card className="w-full max-w-md space-y-8 p-8">
        <div>
          <h2 className="text-center text-3xl font-bold tracking-tight text-foreground">Join your team</h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">Accept your invitation to CADVisor.</p>
        </div>
        <Suspense fallback={null}>
          <AcceptInviteForm />
        </Suspense>
      </Card>
    </div>
  )
}
