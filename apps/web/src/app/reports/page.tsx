'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { PageHeader } from '@/components/page-header'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Plus, FileText, Download, Calendar, Eye, CheckCircle2, FileWarning, Clock } from 'lucide-react'
import { PdfViewer, type PdfDocument } from '@/components/pdf-viewer'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './messages'

interface Report {
  id: string
  title: string
  type: string
  status: string
  created_at: string
  total_findings?: number
  review_outcome?: 'approved' | 'changes_requested' | null
  project?: {
    id: string
    name: string
  }
  submission?: {
    id: string
    name: string
  }
}

export default function ReportsPage() {
  const { accessToken } = useAuth()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const [reports, setReports] = useState<Report[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchReports = async () => {
      if (!accessToken) return

      try {
        // One report per completed analysis run; apiClient.get returns the body
        const response = await apiClient.get<Report[]>('/reports', {
          headers: { Authorization: `Bearer ${accessToken}` },
        })
        setReports(Array.isArray(response) ? response : [])
      } catch (error) {
        console.error('Failed to fetch reports:', error)
      } finally {
        setLoading(false)
      }
    }

    fetchReports()
  }, [accessToken])

  const [downloadingId, setDownloadingId] = useState<string | null>(null)
  const [viewing, setViewing] = useState<PdfDocument | null>(null)

  const fileName = (report: Report) =>
    `compliance_report_${(report.submission?.name || 'submission').replace(/[^A-Za-z0-9_-]+/g, '_')}.pdf`
  const titleOf = (report: Report) => m.title(report.submission?.name ?? '')

  const downloadReport = async (report: Report) => {
    setDownloadingId(report.id)
    try {
      await apiClient.downloadFile(`/reports/${report.id}/download`, fileName(report))
    } catch (error) {
      console.error('Failed to download report:', error)
    } finally {
      setDownloadingId(null)
    }
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-8 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title={c.nav.reports}
          description={m.description}
          actions={
            <Button asChild>
              <Link href="/submissions">
                <Plus className="mr-2 h-4 w-4" />
                {m.analyze}
              </Link>
            </Button>
          }
        />

        {loading ? (
          <div className="space-y-4">
            {[...Array(5)].map((_, i) => (
              <Card key={i} className="p-6">
                <div className="animate-pulse space-y-3">
                  <div className="h-5 bg-muted rounded w-1/3"></div>
                  <div className="h-4 bg-muted rounded w-1/2"></div>
                </div>
              </Card>
            ))}
          </div>
        ) : reports.length === 0 ? (
          <Card className="p-12">
            <div className="flex flex-col items-center justify-center text-center">
              <FileText className="h-12 w-12 text-muted-foreground mb-4" />
              <h3 className="text-lg font-semibold mb-2">{m.emptyTitle}</h3>
              <p className="text-muted-foreground mb-4">
                {m.emptyHint}
              </p>
              <Button asChild>
                <Link href="/submissions">
                  <Plus className="mr-2 h-4 w-4" />
                  {m.analyze}
                </Link>
              </Button>
            </div>
          </Card>
        ) : (
          <div className="space-y-4">
            {reports.map((report) => (
              <Card key={report.id} className="p-6 transition-shadow">
                <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start gap-3">
                      <FileText className="mt-1 h-5 w-5 shrink-0 text-muted-foreground" />
                      <div className="min-w-0">
                        <h3 className="font-semibold text-lg">{titleOf(report)}</h3>
                        {report.project && (
                          <p className="text-sm text-muted-foreground">
                            {m.project(report.project.name)}
                          </p>
                        )}
                        <p className="text-xs text-muted-foreground flex items-center gap-1 mt-1">
                          <Calendar className="h-3 w-3" />
                          {m.generated(fmt.ago(report.created_at))}
                        </p>
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                    {report.review_outcome === 'approved' ? (
                      <Badge className="bg-success/10 text-success">
                        <CheckCircle2 className="mr-1 h-3.5 w-3.5" />
                        {m.outcome.approved}
                      </Badge>
                    ) : report.review_outcome === 'changes_requested' ? (
                      <Badge className="bg-warning/10 text-warning">
                        <FileWarning className="mr-1 h-3.5 w-3.5" />
                        {m.outcome.changes_requested}
                      </Badge>
                    ) : (
                      <Badge variant="outline" title={m.draftHint}>
                        <Clock className="mr-1 h-3.5 w-3.5" />
                        {m.outcome.draft}
                      </Badge>
                    )}
                    {report.status === 'completed' && (
                      <Button
                        size="sm"
                        onClick={() =>
                          setViewing({
                            src: `/reports/${report.id}/download?inline=true`,
                            title: titleOf(report),
                            subtitle: report.project?.name,
                            filename: fileName(report),
                          })
                        }
                      >
                        <Eye className="h-4 w-4 mr-2" />
                        {m.view}
                      </Button>
                    )}
                    {report.status === 'completed' && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={downloadingId === report.id}
                        onClick={() => downloadReport(report)}
                      >
                        <Download className="h-4 w-4 mr-2" />
                        {downloadingId === report.id ? m.preparing : m.downloadPdf}
                      </Button>
                    )}
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
      <PdfViewer document={viewing} onClose={() => setViewing(null)} />
    </>
  )
}
