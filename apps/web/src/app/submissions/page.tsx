'use client'

import { useEffect, useState, useMemo } from 'react'
import { DashboardNav } from '@/components/dashboard-nav'
import { PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Plus, Upload, Search, FileText, CheckCircle2, Clock, AlertCircle, TrendingUp } from 'lucide-react'
import { submissionsApi, type SubmissionListItem } from '@/lib/api-client'
import { LoadingLink } from '@/components/loading-link'
import { triggerLoading } from '@/components/global-loading-spinner'
import { useDebounce } from '@/hooks/use-debounce'
import { EmptyScene } from '@/components/landing/brick-scene'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './messages'
import { messages as revisionMessages } from '@/components/run-revision.messages'

const STATUS_STYLES: Record<string, string> = {
  reviewed: 'bg-success/10 text-success  ',
  approved: 'bg-success/10 text-success  ',
  analyzing: 'bg-info/10 text-info  ',
  submitted: 'bg-info/10 text-info  ',
  draft: 'bg-warning/10 text-warning  ',
  rejected: 'bg-destructive/10 text-destructive  ',
}

const STATUS_ICONS: Record<string, React.ReactNode> = {
  reviewed: <CheckCircle2 className="h-3 w-3" />,
  approved: <CheckCircle2 className="h-3 w-3" />,
  analyzing: <TrendingUp className="h-3 w-3" />,
  submitted: <TrendingUp className="h-3 w-3" />,
  draft: <Clock className="h-3 w-3" />,
  rejected: <AlertCircle className="h-3 w-3" />,
}

function SeverityBar({ summary }: { summary: SubmissionListItem['findings_summary'] }) {
  const m = useMessages(messages)
  if (!summary || summary.total === 0) return null
  const { critical, high, medium, low, total } = summary
  const pct = (n: number) => `${Math.max((n / total) * 100, 0)}%`
  return (
    <div
      className="flex h-1.5 w-20 rounded-[3px] overflow-hidden"
      title={m.severityBar(critical, high, medium, low)}
    >
      {critical > 0 && <div className="bg-destructive" style={{ width: pct(critical) }} />}
      {high > 0 && <div className="bg-plate" style={{ width: pct(high) }} />}
      {medium > 0 && <div className="bg-chart-5" style={{ width: pct(medium) }} />}
      {low > 0 && <div className="bg-info" style={{ width: pct(low) }} />}
    </div>
  )
}

export default function SubmissionsPage() {
  const [submissions, setSubmissions] = useState<SubmissionListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sort, setSort] = useState<'newest' | 'oldest' | 'name'>('newest')
  const debouncedSearch = useDebounce(search, 250)
  const m = useMessages(messages)
  const rm = useMessages(revisionMessages)
  const c = useMessages(common)
  const fmt = useFormat()

  const fetchSubmissions = async () => {
    setLoading(true)
    try {
      const data = await submissionsApi.list()
      setSubmissions(Array.isArray(data) ? data : [])
      setError(null)
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || m.loadFailed)
      setSubmissions([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchSubmissions() }, [])

  const filtered = useMemo(() => {
    let result = [...submissions]
    if (debouncedSearch) {
      const q = debouncedSearch.toLowerCase()
      result = result.filter(s =>
        s.name.toLowerCase().includes(q) ||
        (s.project_name ?? '').toLowerCase().includes(q)
      )
    }
    if (statusFilter) result = result.filter(s => s.status === statusFilter)
    if (sort === 'newest') result.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
    else if (sort === 'oldest') result.sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime())
    else result.sort((a, b) => a.name.localeCompare(b.name))
    return result
  }, [submissions, debouncedSearch, statusFilter, sort])

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title={m.title}
          description={m.description}
          actions={
            <Button size="sm" asChild onClick={() => triggerLoading()}>
              <LoadingLink href="/submissions/new">
                <Plus className="mr-2 h-4 w-4" />
                {m.newSubmission}
              </LoadingLink>
            </Button>
          }
        />

        {/* Toolbar */}
        <div className="flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground pointer-events-none" />
            <Input
              placeholder={m.searchPlaceholder}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <Select value={statusFilter || 'all'} onValueChange={(v) => setStatusFilter(v === 'all' ? '' : v)}>
            <SelectTrigger className="w-[150px]">
              <SelectValue placeholder={m.allStatuses} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{m.allStatuses}</SelectItem>
              <SelectItem value="draft">{m.status.draft}</SelectItem>
              <SelectItem value="submitted">{m.status.submitted}</SelectItem>
              <SelectItem value="analyzing">{m.status.analyzing}</SelectItem>
              <SelectItem value="reviewed">{m.status.reviewed}</SelectItem>
              <SelectItem value="approved">{m.status.approved}</SelectItem>
              <SelectItem value="rejected">{m.status.rejected}</SelectItem>
            </SelectContent>
          </Select>
          <Select value={sort} onValueChange={(v) => setSort(v as typeof sort)}>
            <SelectTrigger className="w-[140px]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="newest">{m.sortNewest}</SelectItem>
              <SelectItem value="oldest">{m.sortOldest}</SelectItem>
              <SelectItem value="name">{m.sortName}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {loading ? (
          <div className="space-y-2">
            {[...Array(5)].map((_, i) => (
              <Card key={i} className="px-4 py-3">
                <div className="flex items-center gap-4">
                  <div className="flex-1 space-y-2">
                    <div className="flex items-center gap-2">
                      <Skeleton className="h-5 w-48" />
                      <Skeleton className="h-4 w-20 rounded-[3px]" />
                    </div>
                    <Skeleton className="h-3 w-64" />
                  </div>
                  <Skeleton className="h-1.5 w-20 rounded-[3px]" />
                </div>
              </Card>
            ))}
          </div>
        ) : error ? (
          <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
            <p className="text-sm text-muted-foreground mb-3">{error}</p>
            <Button variant="outline" size="sm" onClick={fetchSubmissions}>{c.actions.retry}</Button>
          </div>
        ) : submissions.length === 0 ? (
          <div className="well p-12">
            <EmptyScene />
            <Upload className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <h3 className="text-sm font-medium mb-1">{m.emptyTitle}</h3>
            <p className="text-sm text-muted-foreground mb-4">{m.emptyText}</p>
            <Button size="sm" asChild onClick={() => triggerLoading()}>
              <LoadingLink href="/submissions/new"><Plus className="mr-2 h-4 w-4" />{m.createSubmission}</LoadingLink>
            </Button>
          </div>
        ) : filtered.length === 0 ? (
          <div className="well p-8">
            <p className="text-sm font-medium mb-1">{m.noMatchTitle}</p>
            <p className="text-xs text-muted-foreground">{m.noMatchText}</p>
          </div>
        ) : (
          <div className="space-y-2">
            {filtered.map((submission) => {
              const statusStyle = STATUS_STYLES[submission.status.toLowerCase()] ||
                'bg-muted text-foreground  '
              const statusIcon = STATUS_ICONS[submission.status.toLowerCase()] || <FileText className="h-3 w-3" />
              return (
                <LoadingLink key={submission.id} href={`/submissions/${submission.id}`} className="block">
                  <Card className="px-4 py-3 hover:border-foreground/20 transition-colors group">
                    <div className="flex items-center justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-0.5">
                          <h3 className="text-sm font-medium group-hover:text-primary transition-colors truncate">
                            {submission.name}
                          </h3>
                          <span className={`inline-flex items-center gap-1 shrink-0 text-xs px-1.5 py-0.5 rounded-[3px] font-medium ${statusStyle}`}>
                            {statusIcon}
                            {label(m.status, submission.status)}
                          </span>
                          {submission.review?.next && (
                            <span className="inline-flex shrink-0 items-center rounded-[3px] bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-900">
                              {rm.listBadge}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-3 text-xs text-muted-foreground">
                          {submission.project_name && <span>{submission.project_name}</span>}
                          <span>{m.files(submission.files_count)}</span>
                          <span>{fmt.ago(submission.created_at)}</span>
                        </div>
                      </div>
                      {submission.findings_summary && submission.findings_summary.total > 0 && (
                        <div className="flex items-center gap-2 shrink-0">
                          <SeverityBar summary={submission.findings_summary} />
                          <span className="text-xs text-muted-foreground tabular-nums">
                            {submission.findings_summary.total}
                            {submission.findings_summary.critical > 0 && (
                              <span className="text-destructive font-medium"> · {m.critical(submission.findings_summary.critical)}</span>
                            )}
                          </span>
                        </div>
                      )}
                    </div>
                  </Card>
                </LoadingLink>
              )
            })}
          </div>
        )}
      </div>
    </>
  )
}
