'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { AlertTriangle, Download, Users } from 'lucide-react'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { useAuth } from '@/hooks/use-auth'
import { useToast } from '@/hooks/use-toast'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

interface Organization {
  id: string
  name: string
  role: string
  is_current: boolean
  retention_days: number
  retention_is_default: boolean
  deletion_wait_days: number
}

interface Member {
  id: string
  email: string
  name: string | null
  role: string
  status: string
  is_you: boolean
}

const RETENTION_CHOICES = [30, 60, 90, 180, 365]

export default function OrganizationSettingsPage() {
  const { accessToken, signOut } = useAuth()
  const { toast } = useToast()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const [organization, setOrganization] = useState<Organization | null>(null)
  const [members, setMembers] = useState<Member[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState<'transfer' | 'delete' | null>(null)
  const [password, setPassword] = useState('')
  const [typedName, setTypedName] = useState('')
  const [heir, setHeir] = useState('')
  const [problem, setProblem] = useState('')

  const owner = organization?.role === 'owner'
  const admin = owner || organization?.role === 'admin'
  const others = members.filter((member) => !member.is_you && member.status === 'active')

  useEffect(() => {
    if (!accessToken) return
    Promise.all([apiClient.get<Organization[]>('/organizations'), apiClient.get<Member[]>('/organizations/members')])
      .then(([organizations, people]) => {
        setOrganization(organizations.find((o) => o.is_current) ?? null)
        setMembers(people)
      })
      .catch(() => undefined)
      .finally(() => setLoading(false))
  }, [accessToken])

  const detail = (err: any, fallback: string) => {
    const text = err?.response?.data?.detail
    return typeof text === 'string' ? text : fallback
  }

  const open = (which: 'transfer' | 'delete') => {
    setPassword('')
    setTypedName('')
    setHeir('')
    setProblem('')
    setDialog(which)
  }

  const saveRetention = async (days: number) => {
    if (!organization) return
    try {
      const saved = await apiClient.patch<Organization>('/organizations/current', { retention_days: days })
      setOrganization({ ...organization, ...saved })
      toast({ title: m.retentionSaved })
    } catch (err) {
      toast({ title: detail(err, m.failed), variant: 'destructive' })
    }
  }

  const exportData = async () => {
    setBusy(true)
    try {
      const day = new Date().toISOString().slice(0, 10).replace(/-/g, '')
      await apiClient.downloadFile('/organizations/current/export', `cadvisor-export-${day}.zip`)
    } catch (err) {
      toast({ title: m.exportFailed, variant: 'destructive' })
    }
    setBusy(false)
  }

  const transfer = async () => {
    setBusy(true)
    setProblem('')
    try {
      await apiClient.post('/organizations/transfer-ownership', { member_id: heir, password })
      setDialog(null)
      toast({ title: m.transferred })
      // The role in the session is now out of date: sign in again to pick up the new one
      await signOut()
      return
    } catch (err) {
      setProblem(detail(err, m.failed))
    }
    setBusy(false)
  }

  const remove = async () => {
    setBusy(true)
    setProblem('')
    try {
      await apiClient.post('/organizations/current/delete', { password, name: typedName })
      await signOut()
      return
    } catch (err) {
      setProblem(detail(err, m.failed))
    }
    setBusy(false)
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-3xl">
        <PageHeader
          title={m.title}
          description={organization ? m.description(organization.name) : ''}
          actions={
            <Button variant="outline" asChild>
              <Link href="/settings/team">
                <Users className="h-4 w-4" />
                {c.nav.team}
              </Link>
            </Button>
          }
        />

        {loading || !organization ? (
          <div className="h-32 animate-pulse rounded bg-muted" />
        ) : !admin ? (
          <Card className="p-6">
            <p className="text-sm text-muted-foreground">{m.adminsOnly}</p>
          </Card>
        ) : (
          <>
            <Card className="space-y-3 p-6">
              <h2 className="text-base font-semibold">{m.retention}</h2>
              <p className="text-sm text-muted-foreground">{m.retentionHint}</p>
              <div className="flex flex-wrap items-center gap-3">
                <label htmlFor="retention" className="text-sm font-medium">
                  {m.retentionLabel}
                </label>
                <select
                  id="retention"
                  className="field w-auto"
                  value={organization.retention_days}
                  onChange={(e) => saveRetention(Number(e.target.value))}
                >
                  {Array.from(new Set([...RETENTION_CHOICES, organization.retention_days]))
                    .sort((a, b) => a - b)
                    .map((days) => (
                      <option key={days} value={days}>
                        {m.days(days)}
                      </option>
                    ))}
                </select>
              </div>
              <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                <li>{m.keptDeleted(organization.retention_days)}</li>
                <li>{m.keptOrganization(organization.deletion_wait_days)}</li>
                <li>{m.keptAudit}</li>
              </ul>
            </Card>

            <Card className="space-y-3 p-6">
              <h2 className="text-base font-semibold">{m.export}</h2>
              <p className="text-sm text-muted-foreground">{m.exportHint}</p>
              <Button variant="outline" onClick={exportData} disabled={busy}>
                <Download className="h-4 w-4" />
                {busy ? m.exporting : m.exportButton}
              </Button>
            </Card>

            {owner && (
              <Card className="space-y-3 p-6">
                <h2 className="text-base font-semibold">{m.transfer}</h2>
                <p className="text-sm text-muted-foreground">{m.transferHint}</p>
                {others.length === 0 ? (
                  <p className="text-sm text-muted-foreground">{m.transferNobody}</p>
                ) : (
                  <Button variant="outline" onClick={() => open('transfer')}>
                    {m.transferButton}
                  </Button>
                )}
              </Card>
            )}

            {owner && (
              <Card className="space-y-3 border-destructive/40 p-6">
                <h2 className="flex items-center gap-2 text-base font-semibold">
                  <AlertTriangle className="h-4 w-4 text-destructive" aria-hidden="true" />
                  {m.delete}
                </h2>
                <p className="text-sm text-muted-foreground">{m.deleteHint(organization.deletion_wait_days)}</p>
                <Button
                  variant="outline"
                  className="border-destructive/40 text-destructive hover:bg-destructive/10"
                  onClick={() => open('delete')}
                >
                  {m.deleteButton}
                </Button>
              </Card>
            )}
          </>
        )}
      </div>

      <AlertDialog open={dialog !== null} onOpenChange={(isOpen) => !isOpen && setDialog(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {dialog === 'delete' ? m.deleteTitle(organization?.name ?? '') : m.transferTitle}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {dialog === 'delete'
                ? m.deleteBody(
                    fmt.date(new Date(Date.now() + (organization?.deletion_wait_days ?? 30) * 86400000)),
                  )
                : m.transferBody}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-3">
            {dialog === 'transfer' && (
              <div>
                <label htmlFor="heir" className="mb-1 block text-sm font-medium">
                  {m.newOwner}
                </label>
                <select id="heir" className="field" value={heir} onChange={(e) => setHeir(e.target.value)}>
                  <option value="">{m.choose}</option>
                  {others.map((member) => (
                    <option key={member.id} value={member.id}>
                      {member.name ? `${member.name} (${member.email})` : member.email}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {dialog === 'delete' && (
              <div>
                <label htmlFor="typed-name" className="mb-1 block text-sm font-medium">
                  {m.typeName(organization?.name ?? '')}
                </label>
                <input
                  id="typed-name"
                  className="field"
                  value={typedName}
                  onChange={(e) => setTypedName(e.target.value)}
                  autoComplete="off"
                />
              </div>
            )}
            <div>
              <label htmlFor="confirm-password" className="mb-1 block text-sm font-medium">
                {m.password}
              </label>
              <input
                id="confirm-password"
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
            {dialog === 'delete' ? (
              <Button
                className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                disabled={busy || !password || !typedName}
                onClick={remove}
              >
                {m.deleteButton}
              </Button>
            ) : (
              <Button disabled={busy || !password || !heir} onClick={transfer}>
                {m.transferButton}
              </Button>
            )}
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
