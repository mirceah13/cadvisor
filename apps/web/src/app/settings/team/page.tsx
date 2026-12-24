'use client'

import { useCallback, useEffect, useState } from 'react'
import { format } from 'date-fns'
import Link from 'next/link'
import { History, MailPlus, RefreshCw, Trash2, UserMinus } from 'lucide-react'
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
import { apiClient } from '@/lib/api-client'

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
const ROLES: { id: Role; name: string; can: string }[] = [
  { id: 'viewer', name: 'Viewer', can: 'Read everything, download reports' },
  { id: 'contributor', name: 'Contributor', can: 'Create projects and submissions, upload, run analyses' },
  { id: 'reviewer', name: 'Reviewer', can: 'Also edit projects and review findings' },
  { id: 'admin', name: 'Admin', can: 'Also delete, manage the knowledge base and the team' },
  { id: 'owner', name: 'Owner', can: 'Everything, including billing' },
]
const rank = (role: Role) => ROLES.findIndex((r) => r.id === role)
const roleName = (role: Role) => ROLES[rank(role)]?.name ?? role

function errorText(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, '')
  return fallback
}

export default function TeamPage() {
  const { accessToken } = useAuth()
  const { toast } = useToast()

  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState<string | null>(null) // id of the row being changed
  const [toRemove, setToRemove] = useState<Member | null>(null)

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
      const mine = list.find((m) => m.is_you)?.role
      // Only admins and owners may see pending invitations
      setInvitations(
        mine === 'owner' || mine === 'admin'
          ? await apiClient.get<Invitation[]>('/organizations/invitations')
          : []
      )
      setLoadError('')
    } catch (err) {
      setLoadError(errorText(err, 'Could not load the team. Please try again.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (accessToken) load()
  }, [accessToken, load])

  const failed = (err: any, fallback: string) =>
    toast({ title: 'That did not work', description: errorText(err, fallback), variant: 'destructive' })

  const updateMember = async (m: Member, change: { role?: Role; status?: 'active' | 'suspended' }, done: string) => {
    setBusy(m.id)
    try {
      await apiClient.patch(`/organizations/members/${m.id}`, change)
      toast({ title: done })
      await load()
    } catch (err) {
      failed(err, 'Could not update this member.')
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
      toast({ title: `${m.name || m.email} was removed from the team` })
      await load()
    } catch (err) {
      failed(err, 'Could not remove this member.')
    } finally {
      setBusy(null)
    }
  }

  const invite = async (email: string, role: Role, renewed = false) => {
    await apiClient.post('/organizations/invitations', { email, role })
    toast({ title: renewed ? `A new invitation was sent to ${email}` : `Invitation sent to ${email}` })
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
      setInviteError(errorText(err, 'Could not send the invitation.'))
    } finally {
      setInviting(false)
    }
  }

  const resend = async (inv: Invitation) => {
    setBusy(inv.id)
    try {
      await invite(inv.email, inv.role, true)
    } catch (err) {
      failed(err, 'Could not resend the invitation.')
    } finally {
      setBusy(null)
    }
  }

  const revoke = async (inv: Invitation) => {
    setBusy(inv.id)
    try {
      await apiClient.delete(`/organizations/invitations/${inv.id}`)
      toast({ title: `Invitation to ${inv.email} was revoked` })
      await load()
    } catch (err) {
      failed(err, 'Could not revoke the invitation.')
    } finally {
      setBusy(null)
    }
  }

  const grantable = ROLES.filter((r) => mayGrant(r.id))

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
        <PageHeader
          title="Team"
          description="Who is in your organization and what they can do"
          actions={
            canManage && (
              <Button variant="outline" asChild>
                <Link href="/settings/activity">
                  <History className="h-4 w-4" />
                  Activity
                </Link>
              </Button>
            )
          }
        />

        {loadError && (
          <div role="alert" className="notice border-destructive/40 bg-destructive/10 text-destructive">
            {loadError}
          </div>
        )}

        {canManage && (
          <Card className="p-6">
            <h3 className="text-sm font-semibold mb-4">Invite someone</h3>
            <form onSubmit={submitInvite} className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1 space-y-2">
                <Label htmlFor="invite-email">Email address</Label>
                <Input
                  id="invite-email"
                  type="email"
                  required
                  placeholder="name@company.com"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
              </div>
              <div className="space-y-2 sm:w-44">
                <Label htmlFor="invite-role">Role</Label>
                <Select value={inviteRole} onValueChange={(v) => setInviteRole(v as Role)}>
                  <SelectTrigger id="invite-role">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {grantable
                      .filter((r) => r.id !== 'owner') // ownership is handed to an existing member
                      .map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.name}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>
              <Button type="submit" disabled={inviting}>
                <MailPlus className="mr-2 h-4 w-4" />
                {inviting ? 'Sending…' : 'Send invitation'}
              </Button>
            </form>
            {inviteError && <p className="mt-3 text-sm text-destructive">{inviteError}</p>}
            <p className="mt-3 text-xs text-muted-foreground">
              They get an email with a link that works once and expires after 7 days. Pending invitations count
              toward your plan&apos;s team size.
            </p>
          </Card>
        )}

        <div className="space-y-3">
          <h3 className="text-sm font-semibold">Members{members.length ? ` (${members.length})` : ''}</h3>
          <Card className="divide-y">
            {loading && <p className="p-6 text-sm text-muted-foreground">Loading the team…</p>}
            {members.map((m) => (
              <div key={m.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">
                    {m.name || m.email}
                    {m.is_you && <span className="ml-2 text-xs font-normal text-muted-foreground">(you)</span>}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {m.email} · joined {format(new Date(m.joined_at), 'PP')}
                  </p>
                </div>
                {m.status === 'suspended' && <Badge variant="destructive" className="self-start sm:self-auto">Suspended</Badge>}
                {mayEdit(m) ? (
                  <div className="flex items-center gap-2">
                    <Select
                      value={m.role}
                      disabled={busy === m.id}
                      onValueChange={(v) =>
                        updateMember(m, { role: v as Role }, `${m.name || m.email} is now ${roleName(v as Role).toLowerCase()}`)
                      }
                    >
                      <SelectTrigger className="w-36" aria-label={`Role of ${m.name || m.email}`}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {grantable.map((r) => (
                          <SelectItem key={r.id} value={r.id}>
                            {r.name}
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
                          ? updateMember(m, { status: 'active' }, `${m.name || m.email} has access again`)
                          : updateMember(m, { status: 'suspended' }, `${m.name || m.email} is suspended`)
                      }
                    >
                      {m.status === 'suspended' ? 'Reactivate' : 'Suspend'}
                    </Button>
                    {myRole === 'owner' && (
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={busy === m.id}
                        onClick={() => setToRemove(m)}
                        aria-label={`Remove ${m.name || m.email}`}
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
              Pending invitations{invitations.length ? ` (${invitations.length})` : ''}
            </h3>
            <Card className="divide-y">
              {invitations.length === 0 && (
                <p className="p-6 text-center text-sm text-muted-foreground">No pending invitations</p>
              )}
              {invitations.map((inv) => (
                <div key={inv.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{inv.email}</p>
                    <p className="text-xs text-muted-foreground">
                      Invited as {roleName(inv.role).toLowerCase()}
                      {inv.expires_at &&
                        ` · ${inv.expired ? 'expired' : 'expires'} ${format(new Date(inv.expires_at), 'PP')}`}
                    </p>
                  </div>
                  {inv.expired && <Badge variant="destructive" className="self-start sm:self-auto">Expired</Badge>}
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" disabled={busy === inv.id} onClick={() => resend(inv)}>
                      <RefreshCw className="mr-2 h-3.5 w-3.5" />
                      Resend
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy === inv.id}
                      onClick={() => revoke(inv)}
                      aria-label={`Revoke the invitation to ${inv.email}`}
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
          <h3 className="text-sm font-semibold">What each role can do</h3>
          <Card className="divide-y">
            {ROLES.map((r) => (
              <div key={r.id} className="flex gap-4 p-4 text-sm">
                <span className="w-28 shrink-0 font-medium">{r.name}</span>
                <span className="text-muted-foreground">{r.can}</span>
              </div>
            ))}
          </Card>
        </div>
      </div>

      <AlertDialog open={!!toRemove} onOpenChange={(open) => !open && setToRemove(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove {toRemove?.name || toRemove?.email}?</AlertDialogTitle>
            <AlertDialogDescription>
              They lose access to this organization at once. Their account and anything they created stay, and
              you can invite them again later.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={removeMember}>Remove</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
