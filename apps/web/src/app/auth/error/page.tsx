'use client'

import { Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { messages } from '../messages'
import { AlertCircle } from 'lucide-react'

function AuthErrorPageInner() {
  const searchParams = useSearchParams()
  const error = searchParams.get('error') || 'default'
  const m = useMessages(messages).error

  return (
    <AuthShell className="space-y-6">
        <div className="text-center">
          <AlertCircle className="h-8 w-8 text-destructive mx-auto mb-4" />
          <h2 className="text-2xl font-semibold tracking-tight text-foreground">
            {m.title}
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            {m.reasons[error] || m.reasons.default}
          </p>
        </div>

        <div className="space-y-3">
          <Button className="w-full" asChild>
            <LoadingLink href="/auth/login">{m.tryAgain}</LoadingLink>
          </Button>
          <Button variant="outline" className="w-full" asChild>
            <LoadingLink href="/">{m.home}</LoadingLink>
          </Button>
          {(error === 'CredentialsSignin' || error === 'OAuthAccountNotLinked') && (
            <Button variant="outline" className="w-full" asChild>
              <LoadingLink href="/auth/forgot-password">{m.resetPassword}</LoadingLink>
            </Button>
          )}
        </div>

        <p className="text-center text-xs text-muted-foreground">
          {m.needHelp}{' '}
          <LoadingLink href="/support" className="text-primary hover:text-primary/80">
            {m.contactSupport}
          </LoadingLink>
        </p>
      </AuthShell>
  )
}

export default function AuthErrorPage() {
  return (
    <Suspense fallback={null}>
      <AuthErrorPageInner />
    </Suspense>
  )
}
