'use client'

import { useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import { DashboardNav } from '@/components/dashboard-nav'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { apiClient } from '@/lib/api-client'
import { useAuth } from '@/hooks/use-auth'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { 
  ArrowLeft, 
  FileText, 
  Calendar, 
  Tag, 
  AlertCircle,
  RefreshCw,
  Trash2,
  Loader2,
  Image,
  Database,
  Clock,
  FileType,
  CheckCircle2,
  TrendingUp
} from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages as kb } from '../messages'
import { messages } from './messages'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"

interface KnowledgeSource {
  id: string
  title: string
  source_type: string
  category: string
  status: string
  file_id?: string
  url?: string
  chunks_count?: number
  images_count?: number
  chunks_with_embeddings?: number
  images_with_embeddings?: number
  text_length?: number
  processing_time?: number
  shared?: boolean
  created_at: string
  meta_data?: {
    progress?: {
      stage?: string
      total_chunks?: number
      processed_chunks?: number
      message?: string
    }
    chunks_count?: number
  }
}

const statusColors: Record<string, string> = {
  uploaded: 'bg-info',
  processing: 'bg-chart-5',
  indexed: 'bg-success',
  ready: 'bg-success',
  completed: 'bg-success',
  failed: 'bg-destructive'
}

export default function KnowledgeBaseDetailPage() {
  const params = useParams()
  const router = useLoadingRouter()
  const { accessToken } = useAuth()
  const m = useMessages(messages)
  const c = useMessages(common)
  const shared = useMessages(kb)
  const fmt = useFormat()
  // A count the server did not send stays blank, as before
  const count = (value: number | undefined) => (value === undefined ? '' : fmt.number(value))
  const [source, setSource] = useState<KnowledgeSource | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    fetchSource(true) // Initial load with loading state
  }, [params.id, accessToken])

  // Silent polling for updates when processing
  useEffect(() => {
    if (source?.status === 'processing') {
      const interval = setInterval(() => {
        fetchSource(false) // Silent update, no loading state
      }, 2000) // Poll every 2 seconds

      return () => clearInterval(interval)
    }
  }, [source?.status, accessToken])

  const fetchSource = async (showLoading: boolean = true) => {
    if (!accessToken) return

    try {
      if (showLoading) setLoading(true)
      const response: any = await apiClient.get(`/kb/sources/${params.id}`, {
        headers: { Authorization: `Bearer ${accessToken}` }
      })
      
      setSource(response.data || response)
    } catch (err: any) {
      console.error('Failed to fetch knowledge source:', err)
      if (showLoading) setError(err.response?.data?.detail || m.loadFailed)
    } finally {
      if (showLoading) setLoading(false)
    }
  }

  const handleDelete = async () => {
    if (!accessToken || !source) return

    try {
      setDeleting(true)
      await apiClient.delete(`/kb/sources/${source.id}`, {
        headers: { Authorization: `Bearer ${accessToken}` }
      })
      
      router.push('/knowledge-base')
    } catch (err: any) {
      console.error('Failed to delete source:', err)
      setError(err.response?.data?.detail || m.deleteFailed)
      setDeleting(false)
    }
  }

  const handleReIngest = async () => {
    if (!accessToken || !source) return

    try {
      await apiClient.post(`/kb/sources/${source.id}/reingest`, {}, {
        headers: { Authorization: `Bearer ${accessToken}` }
      })
      
      // Refresh the source data
      fetchSource()
    } catch (err: any) {
      console.error('Failed to re-ingest:', err)
      setError(err.response?.data?.detail || m.reingestFailed)
    }
  }

  const handleCancel = async () => {
    if (!accessToken || !source) return
    if (!confirm(m.confirmStop)) return

    try {
      await apiClient.post(`/kb/sources/${source.id}/cancel`, {}, {
        headers: { Authorization: `Bearer ${accessToken}` }
      })
      
      // Refresh the source data
      fetchSource()
    } catch (err: any) {
      console.error('Failed to cancel:', err)
      setError(err.response?.data?.detail || m.cancelFailed)
    }
  }

  if (loading) {
    return (
      <>
        <DashboardNav />
        <div className="container mx-auto px-4 py-6 sm:px-8">
          <div className="mb-6">
            <Skeleton className="h-10 w-48 mb-4" />
            <Skeleton className="h-6 w-96" />
          </div>
          <Card>
            <CardHeader>
              <Skeleton className="h-8 w-3/4 mb-2" />
              <Skeleton className="h-4 w-1/2" />
            </CardHeader>
            <CardContent>
              <Skeleton className="h-40 w-full" />
            </CardContent>
          </Card>
        </div>
      </>
    )
  }

  if (error || !source) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
          <Button variant="ghost" size="sm" onClick={() => router.push('/knowledge-base')}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            {m.backToList}
          </Button>
          <div className="rounded-md border border-destructive/30 bg-destructive/5 p-6 text-center">
            <p className="text-sm text-muted-foreground mb-3">{error || m.notFound}</p>
            <Button variant="outline" size="sm" onClick={() => fetchSource()}>{c.actions.retry}</Button>
          </div>
        </div>
      </>
    )
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-4xl">
        <PageHeader
          title={source.title}
          description={`${label(shared.categories, source.category)} · ${source.status === 'indexed' || source.status === 'ready' ? shared.sourceStatus.ready : label(shared.sourceStatus, source.status)}`}
          actions={source.shared ? undefined : (
            <div className="flex gap-2">
              {source.status === 'processing' && (
                <Button variant="outline" size="sm" onClick={handleCancel}>
                  {m.stopProcessing}
                </Button>
              )}
              {source.status !== 'processing' && (
                <Button variant="outline" size="sm" onClick={handleReIngest}>
                  <RefreshCw className="mr-2 h-4 w-4" />
                  {m.reprocess}
                </Button>
              )}
              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button variant="outline" size="sm" disabled={deleting}>
                    {deleting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>{m.deleteTitle}</AlertDialogTitle>
                    <AlertDialogDescription>
                      {m.deleteDescription}
                    </AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>{c.actions.cancel}</AlertDialogCancel>
                    <AlertDialogAction onClick={handleDelete} className="bg-destructive hover:bg-destructive/90">
                      {c.actions.delete}
                    </AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            </div>
          )}
        />

        {source.shared && (
          <p className="rounded-md border bg-muted/40 p-4 text-sm text-muted-foreground">{m.includedNote}</p>
        )}

        <div className="space-y-6">
          {/* Processing Progress */}
          {source.status === 'processing' && (() => {
            const prog = source.meta_data?.progress
            const total = prog?.total_chunks ?? 0
            const done = prog?.processed_chunks ?? 0
            const pct = total > 0 ? Math.round((done / total) * 100) : null
            const stage = prog?.stage
            const isIndeterminate = !total || done === 0
            return (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center justify-between text-base">
                    <div className="flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                      <span>{m.processingDocument}</span>
                    </div>
                    <span className="font-mono text-sm text-muted-foreground">
                      {pct !== null ? `${pct}%` : '\u2026'}
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">
                      {stage === 'downloading' && m.stages.downloading}
                      {stage === 'chunking' && m.stages.chunking}
                      {stage === 'embedding' && m.stages.embedding}
                      {stage === 'complete' && m.stages.complete}
                      {!stage && m.stages.starting}
                    </span>
                    {total > 0 && (
                      <span className="font-mono tabular-nums text-muted-foreground">
                        {m.chunksProgress(done, total)}
                      </span>
                    )}
                  </div>
                  <div className="w-full bg-muted rounded-[3px] h-2 overflow-hidden">
                    {isIndeterminate ? (
                      <div className="h-2 w-full relative overflow-hidden rounded-[3px]">
                        <div className="absolute inset-0 bg-primary animate-indeterminate" />
                      </div>
                    ) : (
                      <div
                        className="brick-seams bg-plate h-2 rounded-[1px] transition-[width] duration-700 ease-out"
                        style={{ width: `${Math.min(pct!, 100)}%` }}
                      />
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {prog?.message || m.preparing}
                  </p>
                </CardContent>
              </Card>
            )
          })()}

          {/* Statistics */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.status}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-2xl font-semibold">{label(shared.sourceStatus, source.status)}</p>
                <p className="text-xs text-muted-foreground mt-1">
                  {source.status === 'indexed' && m.statusHint.indexed}
                  {source.status === 'processing' && m.statusHint.processing}
                  {source.status === 'failed' && m.statusHint.failed}
                  {source.status === 'uploaded' && m.statusHint.uploaded}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.textChunks}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-2xl font-semibold">{fmt.number(source.chunks_count || 0)}</p>
                {source.chunks_with_embeddings !== undefined && (
                  <p className="text-xs text-muted-foreground mt-1">
                    {m.withEmbeddings(fmt.number(source.chunks_with_embeddings), source.chunks_count ? Math.round((source.chunks_with_embeddings / source.chunks_count) * 100) : 0)}
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.images}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-2xl font-semibold">{fmt.number(source.images_count || 0)}</p>
                {source.images_with_embeddings !== undefined && (
                  <p className="text-xs text-muted-foreground mt-1">
                    {m.withEmbeddings(fmt.number(source.images_with_embeddings), source.images_count ? Math.round((source.images_with_embeddings / source.images_count) * 100) : 0)}
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.sourceType}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-2xl font-semibold capitalize">{label(shared.sourceType, source.source_type)}</p>
                <p className="text-xs text-muted-foreground mt-1">{label(shared.categories, source.category)}</p>
              </CardContent>
            </Card>
          </div>

          {/* Additional Metrics */}
          {(source.text_length || source.processing_time) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {source.text_length && (
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.totalTextLength}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-2xl font-semibold">{m.thousands(fmt.number(source.text_length / 1000, { minimumFractionDigits: 1, maximumFractionDigits: 1 }))}</p>
                    <p className="text-xs text-muted-foreground mt-1">{m.characters(source.text_length, fmt.number(source.text_length))}</p>
                  </CardContent>
                </Card>
              )}
              {source.processing_time && (
                <Card>
                  <CardHeader className="pb-3">
                    <CardTitle className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{m.processingTime}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-2xl font-semibold">{m.duration(Math.floor(source.processing_time / 60), Math.round(source.processing_time % 60))}</p>
                    <p className="text-xs text-muted-foreground mt-1">{m.secondsTotal(fmt.number(source.processing_time, { minimumFractionDigits: 2, maximumFractionDigits: 2 }))}</p>
                  </CardContent>
                </Card>
              )}
            </div>
          )}

          {/* Content Analytics */}
          {source.status === 'indexed' && source.chunks_count && source.chunks_count > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">{m.contentAnalytics}</CardTitle>
                <CardDescription>{m.embeddingRates}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{m.textChunks}</span>
                    <span className="tabular-nums text-muted-foreground">
                      {m.embeddedOf(count(source.chunks_with_embeddings), count(source.chunks_count))}
                    </span>
                  </div>
                  <div className="h-2 w-full bg-muted rounded-[3px] overflow-hidden">
                    <div
                      className="brick-seams h-full bg-plate rounded-[1px] transition-all duration-1000"
                      style={{ width: `${source.chunks_count ? ((source.chunks_with_embeddings || 0) / source.chunks_count * 100) : 0}%` }}
                    />
                  </div>
                </div>

                {source.images_count && source.images_count > 0 && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between text-sm">
                      <span className="font-medium">{m.images}</span>
                      <span className="tabular-nums text-muted-foreground">
                        {m.embeddedOf(count(source.images_with_embeddings), count(source.images_count))}
                      </span>
                    </div>
                    <div className="h-2 w-full bg-muted rounded-[3px] overflow-hidden">
                      <div
                        className="brick-seams h-full bg-plate rounded-[1px] transition-all duration-1000"
                        style={{ width: `${source.images_count ? ((source.images_with_embeddings || 0) / source.images_count * 100) : 0}%` }}
                      />
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-4 border-t">
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground mb-1">{m.textChunks}</p>
                    <p className="text-xl font-semibold">{count(source.chunks_count)}</p>
                    <p className="text-xs text-muted-foreground">{m.embedded(count(source.chunks_with_embeddings))}</p>
                  </div>
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground mb-1">{m.images}</p>
                    <p className="text-xl font-semibold">{fmt.number(source.images_count || 0)}</p>
                    <p className="text-xs text-muted-foreground">{m.embedded(fmt.number(source.images_with_embeddings || 0))}</p>
                  </div>
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground mb-1">{m.totalItems}</p>
                    <p className="text-xl font-semibold">{fmt.number((source.chunks_count || 0) + (source.images_count || 0))}</p>
                    <p className="text-xs text-muted-foreground">{m.chunksPlusImages}</p>
                  </div>
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground mb-1">{m.embeddings}</p>
                    <p className="text-xl font-semibold">{fmt.number((source.chunks_with_embeddings || 0) + (source.images_with_embeddings || 0))}</p>
                    <p className="text-xs text-muted-foreground">{m.generated}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Document Details */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">{m.documentDetails}</CardTitle>
              <CardDescription>{m.metadata}</CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-muted-foreground mb-1">{m.category}</dt>
                  <dd className="font-medium">{label(shared.categories, source.category)}</dd>
                </div>
                {source.file_id && (
                  <div>
                    <dt className="text-muted-foreground mb-1">{m.fileId}</dt>
                    <dd className="font-mono text-xs bg-muted p-2 rounded">{source.file_id}</dd>
                  </div>
                )}
                {source.url && (
                  <div className="md:col-span-2">
                    <dt className="text-muted-foreground mb-1">{m.url}</dt>
                    <dd>
                      <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline break-all">
                        {source.url}
                      </a>
                    </dd>
                  </div>
                )}
                <div>
                  <dt className="text-muted-foreground mb-1">{m.created}</dt>
                  <dd className="font-medium">{fmt.dateTime(source.created_at)}</dd>
                </div>
                {source.text_length && source.chunks_count && (
                  <div>
                    <dt className="text-muted-foreground mb-1">{m.avgChunkSize}</dt>
                    <dd className="font-medium">{m.characters(Math.round(source.text_length / source.chunks_count), fmt.number(Math.round(source.text_length / source.chunks_count)))}</dd>
                  </div>
                )}
                {source.processing_time && source.chunks_count && (
                  <div>
                    <dt className="text-muted-foreground mb-1">{m.processingSpeed}</dt>
                    <dd className="font-medium">{m.chunksPerMinute(fmt.number(source.chunks_count / source.processing_time * 60, { minimumFractionDigits: 1, maximumFractionDigits: 1 }))}</dd>
                  </div>
                )}
              </dl>
            </CardContent>
          </Card>

          {/* Status alerts */}
          {source.status === 'failed' && (
            <div className="rounded-md border border-destructive/30 bg-destructive/5 p-4">
              <p className="text-sm font-medium text-destructive mb-1">{m.processingFailed}</p>
              <p className="text-xs text-muted-foreground">{m.processingFailedHint}</p>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
