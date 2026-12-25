'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { signOut as nextAuthSignOut } from 'next-auth/react'
import { AlertTriangle, Monitor } from 'lucide-react'
import { BrickLoader } from '@/components/brick-loader'
import { useAuth } from '@/hooks/use-auth'
import { useToast } from '@/hooks/use-toast'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages as teamMessages } from '@/app/settings/team/messages'
import { messages } from './messages'

interface SessionRow {
  id: string
  started_at: string
  last_seen_at: string
  user_agent: string | null
  current: boolean
}

const KINDS = ['reviewer_assigned', 'analysis_finished', 'finding_discussed', 'review_completed'] as const
type Kind = (typeof KINDS)[number]

/** "Chrome on macOS" from a browser's user-agent string; null when it says nothing recognisable. */
function device(agent: string | null): string | null {
  if (!agent) return null
  const browser = /Edg\//.test(agent)
    ? 'Edge'
    : /Firefox\//.test(agent)
      ? 'Firefox'
      : /Chrome\//.test(agent)
        ? 'Chrome'
        : /Safari\//.test(agent)
          ? 'Safari'
          : null
  const system = /iPhone|iPad/.test(agent)
    ? 'iOS'
    : /Android/.test(agent)
      ? 'Android'
      : /Mac OS X|Macintosh/.test(agent)
        ? 'macOS'
        : /Windows/.test(agent)
          ? 'Windows'
          : /Linux/.test(agent)
            ? 'Linux'
            : null
  if (!browser && !system) return null
  return [browser, system].filter(Boolean).join(' · ')
}

export default function ProfilePage() {
  const { user, isLoading, accessToken } = useAuth()
  const { toast } = useToast()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const roles = useMessages(teamMessages).roles
  const [sessions, setSessions] = useState<SessionRow[]>([])
  const [choices, setChoices] = useState<Record<Kind, boolean> | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  const loadSessions = useCallback(async () => {
    setSessions(await apiClient.get<SessionRow[]>('/auth/sessions'))
  }, [])

  useEffect(() => {
    if (!accessToken) return
    loadSessions().catch(() => undefined)
    apiClient
      .get<Record<Kind, boolean>>('/auth/me/notifications')
      .then(setChoices)
      .catch(() => undefined)
  }, [accessToken, loadSessions])

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="text-center">
          <BrickLoader />
          <p className="mt-2 text-sm text-muted-foreground">{m.loading}</p>
        </div>
      </div>
    )
  }

  const endSession = async (id: string) => {
    try {
      await apiClient.delete(`/auth/sessions/${id}`)
      await loadSessions()
      toast({ title: m.sessionEnded })
    } catch {
      toast({ title: m.failed, variant: 'destructive' })
    }
  }

  const endOthers = async () => {
    try {
      await apiClient.post('/auth/sessions/end-others', {})
      await loadSessions()
      toast({ title: m.othersEnded })
    } catch {
      toast({ title: m.failed, variant: 'destructive' })
    }
  }

  const choose = async (kind: Kind, wanted: boolean) => {
    if (!choices) return
    const before = choices
    setChoices({ ...choices, [kind]: wanted })
    try {
      setChoices(await apiClient.put<Record<Kind, boolean>>('/auth/me/notifications', { [kind]: wanted }))
    } catch {
      setChoices(before)
      toast({ title: m.failed, variant: 'destructive' })
    }
  }

  const deleteAccount = async () => {
    setBusy(true)
    setProblem('')
    try {
      await apiClient.post('/auth/me/delete', { password })
      await nextAuthSignOut({ redirect: false })
      window.location.assign('/auth/login')
      return
    } catch (err: any) {
      const detail = err?.response?.data?.detail
      setProblem(typeof detail === 'string' ? detail : m.failed)
    }
    setBusy(false)
  }

  const others = sessions.filter((session) => !session.current)

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-3xl">
        <PageHeader title={m.title} description={m.description} />

        <div className="space-y-6">
          <Card className="p-6">
            <h2 className="mb-4 text-base font-semibold">{m.personal}</h2>
            <dl className="grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="mb-1 text-sm font-medium text-muted-foreground">{m.fullName}</dt>
                <dd className="text-sm">{user?.name}</dd>
              </div>
              <div>
                <dt className="mb-1 text-sm font-medium text-muted-foreground">{m.email}</dt>
                <dd className="text-sm">{user?.email}</dd>
              </div>
              <div>
                <dt className="mb-1 text-sm font-medium text-muted-foreground">{m.role}</dt>
                <dd className="text-sm">{user?.role ? label(roles, user.role) : null}</dd>
              </div>
            </dl>
            <p className="mt-4 text-xs text-muted-foreground">{m.emailHint}</p>
          </Card>

          <Card className="p-6">
            <h2 className="mb-4 text-base font-semibold">{m.security}</h2>
            <div className="space-y-5">
              <div>
                <Button variant="outline" asChild>
                  <Link href="/settings/security">{m.changePassword}</Link>
                </Button>
                <p className="mt-2 text-xs text-muted-foreground">{m.changePasswordHint}</p>
              </div>

              <div>
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-medium">{m.sessions}</h3>
                  {others.length > 0 && (
                    <Button variant="outline" size="sm" onClick={endOthers}>
                      {m.endOthers}
                    </Button>
                  )}
                </div>
                <p className="mb-3 text-sm text-muted-foreground">{m.sessionsHint}</p>
                <ul className="divide-y rounded-md border">
                  {sessions.map((session) => (
                    <li key={session.id} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5 text-sm">
                      <span className="flex min-w-0 items-center gap-2">
                        <Monitor className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                        <span>
                          <span className="font-medium">{device(session.user_agent) ?? m.unknownDevice}</span>
                          <span className="block text-xs text-muted-foreground">
                            {m.sessionTimes(fmt.dateTime(session.started_at), fmt.ago(session.last_seen_at))}
                          </span>
                        </span>
                      </span>
                      {session.current ? (
                        <Badge variant="secondary">{m.thisDevice}</Badge>
                      ) : (
                        <Button variant="outline" size="sm" onClick={() => endSession(session.id)}>
                          {m.endSession}
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              </div>

              <p className="text-xs text-muted-foreground">{m.twoStepNote}</p>
            </div>
          </Card>

          <Card className="p-6">
            <h2 className="mb-1 text-base font-semibold">{m.notifications}</h2>
            <p className="mb-4 text-sm text-muted-foreground">{m.notificationsHint}</p>
            <ul className="space-y-3">
              {KINDS.map((kind) => (
                <li key={kind} className="flex items-start gap-3">
                  <input
                    id={`notify-${kind}`}
                    type="checkbox"
                    className="mt-1 h-4 w-4 rounded-[3px] border-input"
                    checked={choices?.[kind] ?? true}
                    disabled={!choices}
                    onChange={(e) => choose(kind, e.target.checked)}
                  />
                  <label htmlFor={`notify-${kind}`} className="text-sm">
                    <span className="font-medium">{m.kinds[kind].title}</span>
                    <span className="block text-muted-foreground">{m.kinds[kind].hint}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="border-destructive/40 p-6">
            <h2 className="mb-2 flex items-center gap-2 text-base font-semibold">
              <AlertTriangle className="h-4 w-4 text-destructive" aria-hidden="true" />
              {m.deleteAccount}
            </h2>
            <p className="mb-3 text-sm text-muted-foreground">{m.deleteAccountHint}</p>
            <Button
              variant="outline"
              className="border-destructive/40 text-destructive hover:bg-destructive/10"
              onClick={() => {
                setPassword('')
                setProblem('')
                setDeleting(true)
              }}
            >
              {m.deleteAccount}
            </Button>
          </Card>

          <p className="text-xs text-muted-foreground">
            <Link href="/privacy" className="underline underline-offset-2">
              {m.privacy}
            </Link>
            {' · '}
            <Link href="/terms" className="underline underline-offset-2">
              {m.terms}
            </Link>
          </p>
        </div>
      </div>

      <AlertDialog open={deleting} onOpenChange={(open) => !open && setDeleting(false)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{m.deleteTitle}</AlertDialogTitle>
            <AlertDialogDescription>{m.deleteBody}</AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-3">
            <div>
              <label htmlFor="delete-password" className="mb-1 block text-sm font-medium">
                {m.yourPassword}
              </label>
              <input
                id="delete-password"
                type="password"
                className="field"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            </div>
            {problem && (
              <p role="alert" className="text-sm text-destructive">
                {problem}
              </p>
            )}
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel>{c.actions.cancel}</AlertDialogCancel>
            <Button
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              disabled={busy || !password}
              onClick={deleteAccount}
            >
              {m.deleteAccount}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
