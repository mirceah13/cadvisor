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
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

const PAGE = 50

// The filter offers areas, not the three dozen single actions
const AREAS = [
  'all', 'auth', 'member', 'project', 'submission', 'file', 'analysis', 'finding', 'report', 'regulation', 'plan',
] as const

export default function ActivityPageView() {
  const { accessToken } = useAuth()
  const { toast } = useToast()
  const m = useMessages(messages)
  const c = useMessages(common)

  const [page, setPage] = useState<ActivityPage | null>(null)
  const [area, setArea] = useState('all')
  const [person, setPerson] = useState('')
  const [since, setSince] = useState('')
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'' | 'forbidden' | 'failed'>('')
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
      setError(err?.response?.status === 403 ? 'forbidden' : 'failed')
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
      toast({ title: m.didNotWork, description: m.exportFailed, variant: 'destructive' })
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
          title={m.title}
          description={m.description}
          actions={
            <>
              <Button variant="ghost" asChild>
                <Link href="/settings/team">
                  <ArrowLeft className="h-4 w-4" />
                  {c.nav.team}
                </Link>
              </Button>
              {page && (
                <Button variant="outline" onClick={exportCsv} disabled={exporting || total === 0}>
                  <Download className="h-4 w-4" />
                  {exporting ? m.exporting : m.exportCsv}
                </Button>
              )}
            </>
          }
        />

        {error && (
          <div role="alert" className="notice border-destructive/40 bg-destructive/10 text-destructive">
            {m.errors[error]}
          </div>
        )}

        {!error && (
          <>
            <Card className="p-6">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-2">
                  <Label htmlFor="activity-area">{m.show}</Label>
                  <Select value={area} onValueChange={(v) => { setArea(v); setOffset(0) }}>
                    <SelectTrigger id="activity-area">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {AREAS.map((id) => (
                        <SelectItem key={id} value={id}>
                          {m.areas[id]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="activity-person">{m.person}</Label>
                  <Input
                    id="activity-person"
                    placeholder={m.personPlaceholder}
                    value={person}
                    onChange={(e) => { setPerson(e.target.value); setOffset(0) }}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="activity-since">{m.from}</Label>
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
                <p className="py-6 text-center text-sm text-muted-foreground">{c.states.loading}</p>
              ) : total === 0 && filtered ? (
                <p className="py-6 text-center text-sm text-muted-foreground">{m.noMatch}</p>
              ) : (
                <ActivityList entries={page?.entries ?? []} showAddress />
              )}
            </Card>

            {total > PAGE && (
              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span>
                  {m.range(offset + 1, Math.min(offset + PAGE, total), total)}
                </span>
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                    {m.newer}
                  </Button>
                  <Button variant="outline" size="sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
                    {m.older}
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
