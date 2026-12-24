'use client'

import { useIdleTimeout } from '@/hooks/use-idle-timeout'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { signOut } from 'next-auth/react'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './idle-warning-dialog.messages'

export function IdleWarningDialog() {
  const { showWarning, extendSession } = useIdleTimeout()
  const m = useMessages(messages)
  const c = useMessages(common)

  if (!showWarning) return null

  return (
    <AlertDialog open={showWarning}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{m.title}</AlertDialogTitle>
          <AlertDialogDescription>
            {m.body}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogAction
            onClick={() => signOut({ callbackUrl: '/auth/login?reason=idle' })}
            className="[--lip-color:var(--edge)] bg-card text-foreground hover:bg-accent"
          >
            {c.nav.signOut}
          </AlertDialogAction>
          <AlertDialogAction onClick={extendSession}>
            {m.stay}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
