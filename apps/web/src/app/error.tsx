'use client'

import { useEffect } from 'react'
import Link from 'next/link'
import { LoadingLink } from '@/components/loading-link'
import { Button } from '@/components/ui/button'
import { AuthShell } from '@/components/auth-shell'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './error.messages'

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  const m = useMessages(messages)
  const c = useMessages(common)

  useEffect(() => {
    // Log the error to an error reporting service
    console.error('Application error:', error)
  }, [error])

  return (
    <AuthShell className="max-w-2xl">
        <div>
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-[3px] bg-destructive/10">
            <svg
              className="h-6 w-6 text-destructive"
              fill="none"
              viewBox="0 0 24 24"
              strokeWidth="1.5"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z"
              />
            </svg>
          </div>
          <h2 className="text-center font-display text-3xl font-bold tracking-tight text-foreground">
            {c.states.somethingWentWrong}
          </h2>
          <p className="mt-2 text-center text-sm text-muted-foreground">
            {m.subtitle}
          </p>
        </div>

        <div className="rounded-md bg-warning/10 border border-warning/20 p-4">
          <div className="flex">
            <div className="flex-shrink-0">
              <svg
                className="h-5 w-5 text-warning "
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path
                  fillRule="evenodd"
                  d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495zM10 5a.75.75 0 01.75.75v3.5a.75.75 0 01-1.5 0v-3.5A.75.75 0 0110 5zm0 9a1 1 0 100-2 1 1 0 000 2z"
                  clipRule="evenodd"
                />
              </svg>
            </div>
            <div className="ml-3">
              <h3 className="text-sm font-medium text-warning ">
                {m.details}
              </h3>
              <div className="mt-2 text-sm text-warning ">
                <p className="font-mono text-xs break-all">
                  {error.message || m.unexpected}
                </p>
                {error.digest && (
                  <p className="mt-2 text-xs text-warning ">
                    {m.errorId(error.digest)}
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="mt-8 space-y-4">
          <div className="flex flex-col gap-3">
            <Button onClick={reset}>
              {c.actions.tryAgain}
            </Button>
            
            <Button variant="outline" asChild>
              <LoadingLink href="/">
                {m.home}
              </LoadingLink>
            </Button>

            <Button variant="outline" asChild>
              <LoadingLink href="/auth/login">
                {m.login}
              </LoadingLink>
            </Button>
          </div>
        </div>

        <div className="mt-6 text-center">
          <p className="text-sm text-muted-foreground">
            {m.persists((text) => (
              <LoadingLink key="support" href="/support" className="font-semibold text-primary-deep underline-offset-4 hover:underline dark:text-primary">
                {text}
              </LoadingLink>
            ))}
          </p>
        </div>
      </AuthShell>
  )
}

