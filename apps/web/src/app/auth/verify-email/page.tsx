'use client'

import { BrickLoader } from '@/components/brick-loader'
import { useEffect, useState, Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import Link from 'next/link'
import axios from 'axios'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { messages } from '../messages'

function VerifyEmailContent() {
  const router = useLoadingRouter()
  const searchParams = useSearchParams()
  const token = searchParams.get('token') || ''
  const all = useMessages(messages)
  const m = all.verify
  const s = all.shared

  const [status, setStatus] = useState<'verifying' | 'success' | 'error'>('verifying')
  const [errorMsg, setErrorMsg] = useState('')

  useEffect(() => {
    if (!token) {
      setStatus('error')
      return
    }

    const verify = async () => {
      try {
        await axios.post(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/verify-email`, { token })
        setStatus('success')
        setTimeout(() => router.push('/auth/login?message=email-verified'), 3000)
      } catch (err: any) {
        setErrorMsg(err.response?.data?.detail || '')
        setStatus('error')
      }
    }

    verify()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  if (status === 'verifying') {
    return (
      <div className="text-center space-y-3">
        <BrickLoader className="mx-auto flex" />
        <p className="text-sm text-muted-foreground">{m.verifying}</p>
      </div>
    )
  }

  if (status === 'success') {
    return (
      <div className="rounded-md border p-6 text-center space-y-2">
        <p className="text-sm font-medium text-foreground">{m.done}</p>
        <p className="text-sm text-muted-foreground">{s.redirecting}</p>
      </div>
    )
  }

  return (
    <div className="space-y-4 text-center">
      <div className="rounded-md border border-destructive/30 bg-destructive/5 p-4">
        <p className="text-sm text-destructive">{errorMsg || (token ? m.failed : m.missingToken)}</p>
      </div>
      <p className="text-sm text-muted-foreground">
        {m.needNewLink((text) => (
          <Link key="login" href="/auth/login" className="text-primary hover:underline">{text}</Link>
        ))}
      </p>
      <Button asChild variant="outline" size="sm">
        <Link href="/auth/login">{s.backToSignIn}</Link>
      </Button>
    </div>
  )
}

export default function VerifyEmailPage() {
  const m = useMessages(messages).verify
  return (
    <AuthShell>
        <div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">{m.title}</h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.subtitle}
          </p>
        </div>
        <Suspense fallback={null}>
          <VerifyEmailContent />
        </Suspense>
      </AuthShell>
  )
}
