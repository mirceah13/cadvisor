'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { Database, History, MailPlus, RefreshCw, Trash2, UserMinus } from 'lucide-react'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAuth } from '@/hooks/use-auth'
import { useToast } from '@/hooks/use-toast'
import { LANGS, LANG_NAMES, isLang, type Lang } from '@/lib/i18n/core'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './messages'

type Role = 'viewer' | 'contributor' | 'reviewer' | 'admin' | 'owner'

interface Member {
  id: string
  email: string | null
  name: string | null
  role: Role
  status: 'active' | 'suspended' | 'invited'
  joined_at: string
  is_you: boolean
}

interface Invitation {
  id: string
  email: string
  role: Role
  expires_at: string | null
  expired: boolean
  created_at: string
}

// Lowest to highest. The API enforces the same rule: you can only hand out,
// or act on, roles below your own, except owners, who manage everyone.
const ROLES: { id: Role }[] = [
  { id: 'viewer' },
  { id: 'contributor' },
  { id: 'reviewer' },
  { id: 'admin' },
  { id: 'owner' },
]
const rank = (role: Role) => ROLES.findIndex((r) => r.id === role)

function errorText(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, '')
  return fallback
}

export default function TeamPage() {
  const { accessToken } = useAuth()
  const { toast } = useToast()
  // t, not m: m is a member throughout this page
  const t = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const roleName = (role: Role) => label(t.roles, role)

  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState<string | null>(null) // id of the row being changed
  const [toRemove, setToRemove] = useState<Member | null>(null)

  const [orgLanguage, setOrgLanguage] = useState<Lang | null>(null)
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<Role>('viewer')
  const [inviting, setInviting] = useState(false)
  const [inviteError, setInviteError] = useState('')

  const me = members.find((m) => m.is_you)
  const myRole: Role = me?.role ?? 'viewer'
  const canManage = myRole === 'owner' || myRole === 'admin'
  const mayGrant = (role: Role) => myRole === 'owner' || rank(role) < rank(myRole)
  const mayEdit = (m: Member) => canManage && !m.is_you && mayGrant(m.role)

  const load = useCallback(async () => {
    try {
      const list = await apiClient.get<Member[]>('/organizations/members')
      setMembers(list)
      const orgs = await apiClient.get<{ is_current: boolean; language?: string }[]>('/organizations')
      const current = orgs.find((o) => o.is_current)?.language
      setOrgLanguage(isLang(current) ? current : 'en')
      const mine = list.find((m) => m.is_you)?.role
      // Only admins and owners may see pending invitations
      setInvitations(
        mine === 'owner' || mine === 'admin'
          ? await apiClient.get<Invitation[]>('/organizations/invitations')
          : []
      )
      setLoadError('')
    } catch (err) {
      setLoadError(errorText(err, t.loadFailed))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    if (accessToken) load()
  }, [accessToken, load])

  const failed = (err: any, fallback: string) =>
    toast({ title: t.didNotWork, description: errorText(err, fallback), variant: 'destructive' })

  const updateMember = async (m: Member, change: { role?: Role; status?: 'active' | 'suspended' }, done: string) => {
    setBusy(m.id)
    try {
      await apiClient.patch(`/organizations/members/${m.id}`, change)
      toast({ title: done })
      await load()
    } catch (err) {
      failed(err, t.updateFailed)
    } finally {
      setBusy(null)
    }
  }

  const removeMember = async () => {
    if (!toRemove) return
    const m = toRemove
    setToRemove(null)
    setBusy(m.id)
    try {
      await apiClient.delete(`/organizations/members/${m.id}`)
      toast({ title: t.removed(m.name || m.email || '') })
      await load()
    } catch (err) {
      failed(err, t.removeFailed)
    } finally {
      setBusy(null)
    }
  }

  const invite = async (email: string, role: Role, renewed = false) => {
    await apiClient.post('/organizations/invitations', { email, role })
    toast({ title: renewed ? t.invitationRenewed(email) : t.invitationSent(email) })
    await load()
  }

  const submitInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    setInviting(true)
    setInviteError('')
    try {
      await invite(inviteEmail.trim(), inviteRole)
      setInviteEmail('')
    } catch (err) {
      setInviteError(errorText(err, t.inviteFailed))
    } finally {
      setInviting(false)
    }
  }

  const resend = async (inv: Invitation) => {
    setBusy(inv.id)
    try {
      await invite(inv.email, inv.role, true)
    } catch (err) {
      failed(err, t.resendFailed)
    } finally {
      setBusy(null)
    }
  }

  const revoke = async (inv: Invitation) => {
    setBusy(inv.id)
    try {
      await apiClient.delete(`/organizations/invitations/${inv.id}`)
      toast({ title: t.revoked(inv.email) })
      await load()
    } catch (err) {
      failed(err, t.revokeFailed)
    } finally {
      setBusy(null)
    }
  }

  const changeOrgLanguage = async (language: Lang) => {
    if (language === orgLanguage) return
    try {
      await apiClient.patch('/organizations/current', { language })
      setOrgLanguage(language)
      toast({ title: t.languageSaved })
    } catch (err) {
      failed(err, t.languageFailed)
    }
  }

  const grantable = ROLES.filter((r) => mayGrant(r.id))

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
        <PageHeader
          title={c.nav.team}
          description={t.description}
          actions={
            canManage && (
              <>
                <Button variant="outline" asChild>
                  <Link href="/settings/organization">
                    <Database className="h-4 w-4" />
                    {t.organizationData}
                  </Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link href="/settings/activity">
                    <History className="h-4 w-4" />
                    {t.activity}
                  </Link>
                </Button>
              </>
            )
          }
        />

        {loadError && (
          <div role="alert" className="notice border-destructive/40 bg-destructive/10 text-destructive">
            {loadError}
          </div>
        )}

        {canManage && orgLanguage && (
          <Card className="p-6">
            <h3 className="text-sm font-semibold">{t.findingsLanguage}</h3>
            <p className="mt-1 mb-4 text-sm text-muted-foreground">{t.findingsLanguageHelp}</p>
            <div className="flex gap-2" role="group" aria-label={t.findingsLanguage}>
              {LANGS.map((code) => (
                <Button
                  key={code}
                  type="button"
                  size="sm"
                  variant={code === orgLanguage ? 'default' : 'outline'}
                  aria-pressed={code === orgLanguage}
                  onClick={() => changeOrgLanguage(code)}
                >
                  {LANG_NAMES[code]}
                </Button>
              ))}
            </div>
          </Card>
        )}

        {canManage && (
          <Card className="p-6">
            <h3 className="text-sm font-semibold mb-4">{t.inviteSomeone}</h3>
            <form onSubmit={submitInvite} className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1 space-y-2">
                <Label htmlFor="invite-email">{t.email}</Label>
                <Input
                  id="invite-email"
                  type="email"
                  required
                  placeholder={t.emailPlaceholder}
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
              </div>
              <div className="space-y-2 sm:w-44">
                <Label htmlFor="invite-role">{t.role}</Label>
                <Select value={inviteRole} onValueChange={(v) => setInviteRole(v as Role)}>
                  <SelectTrigger id="invite-role">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {grantable
                      .filter((r) => r.id !== 'owner') // ownership is handed to an existing member
                      .map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {roleName(r.id)}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>
              <Button type="submit" disabled={inviting}>
                <MailPlus className="mr-2 h-4 w-4" />
                {inviting ? t.sending : t.sendInvitation}
              </Button>
            </form>
            {inviteError && <p className="mt-3 text-sm text-destructive">{inviteError}</p>}
            <p className="mt-3 text-xs text-muted-foreground">
              {t.inviteHint}
            </p>
          </Card>
        )}

        <div className="space-y-3">
          <h3 className="text-sm font-semibold">{t.members(members.length)}</h3>
          <Card className="divide-y">
            {loading && <p className="p-6 text-sm text-muted-foreground">{t.loading}</p>}
            {members.map((m) => (
              <div key={m.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">
                    {m.name || m.email}
                    {m.is_you && <span className="ml-2 text-xs font-normal text-muted-foreground">{t.you}</span>}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {m.email} · {t.joined(fmt.date(m.joined_at))}
                  </p>
                </div>
                {m.status === 'suspended' && <Badge variant="destructive" className="self-start sm:self-auto">{t.suspendedBadge}</Badge>}
                {mayEdit(m) ? (
                  <div className="flex items-center gap-2">
                    <Select
                      value={m.role}
                      disabled={busy === m.id}
                      onValueChange={(v) =>
                        updateMember(m, { role: v as Role }, t.isNow(m.name || m.email || '', roleName(v as Role).toLowerCase()))
                      }
                    >
                      <SelectTrigger className="w-36" aria-label={t.roleOf(m.name || m.email || '')}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {grantable.map((r) => (
                          <SelectItem key={r.id} value={r.id}>
                            {roleName(r.id)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={busy === m.id}
                      onClick={() =>
                        m.status === 'suspended'
                          ? updateMember(m, { status: 'active' }, t.hasAccessAgain(m.name || m.email || ''))
                          : updateMember(m, { status: 'suspended' }, t.isSuspended(m.name || m.email || ''))
                      }
                    >
                      {m.status === 'suspended' ? t.reactivate : t.suspend}
                    </Button>
                    {myRole === 'owner' && (
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={busy === m.id}
                        onClick={() => setToRemove(m)}
                        aria-label={t.removeMember(m.name || m.email || '')}
                      >
                        <UserMinus className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                ) : (
                  <Badge variant="secondary" className="self-start sm:self-auto">{roleName(m.role)}</Badge>
                )}
              </div>
            ))}
          </Card>
        </div>

        {canManage && (
          <div className="space-y-3">
            <h3 className="text-sm font-semibold">
              {t.pending(invitations.length)}
            </h3>
            <Card className="divide-y">
              {invitations.length === 0 && (
                <p className="p-6 text-center text-sm text-muted-foreground">{t.noPending}</p>
              )}
              {invitations.map((inv) => (
                <div key={inv.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{inv.email}</p>
                    <p className="text-xs text-muted-foreground">
                      {t.invitedAs(roleName(inv.role).toLowerCase())}
                      {inv.expires_at &&
                        ` · ${inv.expired ? t.expired(fmt.date(inv.expires_at)) : t.expires(fmt.date(inv.expires_at))}`}
                    </p>
                  </div>
                  {inv.expired && <Badge variant="destructive" className="self-start sm:self-auto">{t.expiredBadge}</Badge>}
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" disabled={busy === inv.id} onClick={() => resend(inv)}>
                      <RefreshCw className="mr-2 h-3.5 w-3.5" />
                      {t.resend}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy === inv.id}
                      onClick={() => revoke(inv)}
                      aria-label={t.revokeInvitation(inv.email)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </Card>
          </div>
        )}

        <div className="space-y-3">
          <h3 className="text-sm font-semibold">{t.whatRolesCan}</h3>
          <Card className="divide-y">
            {ROLES.map((r) => (
              <div key={r.id} className="flex gap-4 p-4 text-sm">
                <span className="w-28 shrink-0 font-medium">{roleName(r.id)}</span>
                <span className="text-muted-foreground">{t.can[r.id]}</span>
              </div>
            ))}
          </Card>
        </div>
      </div>

      <AlertDialog open={!!toRemove} onOpenChange={(open) => !open && setToRemove(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.removeTitle(toRemove?.name || toRemove?.email || '')}</AlertDialogTitle>
            <AlertDialogDescription>
              {t.removeBody}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{c.actions.cancel}</AlertDialogCancel>
            <AlertDialogAction onClick={removeMember}>{c.actions.remove}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
