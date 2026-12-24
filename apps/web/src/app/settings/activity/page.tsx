'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Download } from 'lucide-react'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { ActivityList } from '@/components/activity-list'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAuth } from '@/hooks/use-auth'
import { useToast } from '@/hooks/use-toast'
import { apiClient } from '@/lib/api-client'
import type { ActivityPage } from '@/lib/activity'

const PAGE = 50

// The filter offers areas, not the three dozen single actions
const AREAS = [
  { id: 'all', name: 'Everything' },
  { id: 'auth', name: 'Sign-ins and passwords' },
  { id: 'member', name: 'Team' },
  { id: 'project', name: 'Projects' },
  { id: 'submission', name: 'Submissions' },
  { id: 'file', name: 'Files' },
  { id: 'analysis', name: 'Analyses' },
  { id: 'finding', name: 'Reviews of findings' },
  { id: 'report', name: 'Reports' },
  { id: 'regulation', name: 'Regulations' },
  { id: 'plan', name: 'Plan and billing' },
]

export default function ActivityPageView() {
  const { accessToken } = useAuth()
  const { toast } = useToast()

  const [page, setPage] = useState<ActivityPage | null>(null)
  const [area, setArea] = useState('all')
  const [person, setPerson] = useState('')
  const [since, setSince] = useState('')
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)

  const filters = useCallback(() => {
    const params = new URLSearchParams()
    if (area !== 'all') params.set('action', area)
    if (person.trim()) params.set('actor', person.trim())
    if (since) params.set('since', new Date(since).toISOString())
    return params
  }, [area, person, since])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = filters()
      params.set('limit', String(PAGE))
      params.set('offset', String(offset))
      setPage(await apiClient.get<ActivityPage>(`/audit?${params}`))
      setError('')
    } catch (err: any) {
      setPage(null)
      setError(
        err?.response?.status === 403
          ? 'Only admins and owners can read the activity of the whole organization. The history of a single submission is on its own page.'
          : 'Could not load the activity. Please try again.'
      )
    } finally {
      setLoading(false)
    }
  }, [filters, offset])

  useEffect(() => {
    if (!accessToken) return
    // Typing in the person filter should not send a request per letter
    const timer = setTimeout(load, 250)
    return () => clearTimeout(timer)
  }, [accessToken, load])

  const exportCsv = async () => {
    setExporting(true)
    try {
      await apiClient.downloadFile(`/audit/export?${filters()}`, `audit_trail_${new Date().toISOString().slice(0, 10)}.csv`)
    } catch {
      toast({ title: 'That did not work', description: 'Could not export the activity.', variant: 'destructive' })
    } finally {
      setExporting(false)
    }
  }

  const total = page?.total ?? 0
  const filtered = area !== 'all' || person.trim() !== '' || since !== ''

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
        <PageHeader
          title="Activity"
          description="Who did what in your organization. Records cannot be edited or removed."
          actions={
            <>
              <Button variant="ghost" asChild>
                <Link href="/settings/team">
                  <ArrowLeft className="h-4 w-4" />
                  Team
                </Link>
              </Button>
              {page && (
                <Button variant="outline" onClick={exportCsv} disabled={exporting || total === 0}>
                  <Download className="h-4 w-4" />
                  {exporting ? 'Exporting…' : 'Export CSV'}
                </Button>
              )}
            </>
          }
        />

        {error && (
          <div role="alert" className="notice border-destructive/40 bg-destructive/10 text-destructive">
            {error}
          </div>
        )}

        {!error && (
          <>
            <Card className="p-6">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-2">
                  <Label htmlFor="activity-area">Show</Label>
                  <Select value={area} onValueChange={(v) => { setArea(v); setOffset(0) }}>
                    <SelectTrigger id="activity-area">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {AREAS.map((a) => (
                        <SelectItem key={a.id} value={a.id}>
                          {a.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="activity-person">Person</Label>
                  <Input
                    id="activity-person"
                    placeholder="Part of an email address"
                    value={person}
                    onChange={(e) => { setPerson(e.target.value); setOffset(0) }}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="activity-since">From</Label>
                  <Input
                    id="activity-since"
                    type="date"
                    value={since}
                    onChange={(e) => { setSince(e.target.value); setOffset(0) }}
                  />
                </div>
              </div>
            </Card>

            <Card className="px-6 py-2">
              {loading && !page ? (
                <p className="py-6 text-center text-sm text-muted-foreground">Loading…</p>
              ) : total === 0 && filtered ? (
                <p className="py-6 text-center text-sm text-muted-foreground">Nothing matches these filters.</p>
              ) : (
                <ActivityList entries={page?.entries ?? []} showAddress />
              )}
            </Card>

            {total > PAGE && (
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  {offset + 1} to {Math.min(offset + PAGE, total)} of {total}
                </span>
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                    Newer
                  </Button>
                  <Button variant="outline" size="sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
                    Older
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </>
  )
}
