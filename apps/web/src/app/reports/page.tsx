'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { PageHeader } from '@/components/page-header'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Plus, FileText, Download, Calendar } from 'lucide-react'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { formatDistanceToNow } from 'date-fns'

interface Report {
  id: string
  title: string
  type: string
  status: string
  created_at: string
  total_findings?: number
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

  const downloadReport = async (report: Report) => {
    setDownloadingId(report.id)
    try {
      const name = (report.submission?.name || 'submission').replace(/[^A-Za-z0-9_-]+/g, '_')
      await apiClient.downloadFile(`/reports/${report.id}/download`, `compliance_report_${name}.pdf`)
    } catch (error) {
      console.error('Failed to download report:', error)
    } finally {
      setDownloadingId(null)
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'bg-success/10 text-success  '
      case 'generating':
        return 'bg-info/10 text-info  '
      case 'failed':
        return 'bg-destructive/10 text-destructive  '
      default:
        return 'bg-muted text-foreground  '
    }
  }

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-8 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        <PageHeader
          title="Reports"
          description="Generate and download compliance analysis reports"
          actions={
            <Button asChild>
              <Link href="/submissions">
                <Plus className="mr-2 h-4 w-4" />
                Analyze a Submission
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
              <h3 className="text-lg font-semibold mb-2">No reports yet</h3>
              <p className="text-muted-foreground mb-4">
                A report appears here for every submission whose analysis has completed
              </p>
              <Button asChild>
                <Link href="/submissions">
                  <Plus className="mr-2 h-4 w-4" />
                  Analyze a Submission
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
                        <h3 className="font-semibold text-lg">{report.title}</h3>
                        {report.project && (
                          <p className="text-sm text-muted-foreground">
                            Project: {report.project.name}
                          </p>
                        )}
                        <p className="text-xs text-muted-foreground flex items-center gap-1 mt-1">
                          <Calendar className="h-3 w-3" />
                          Generated{' '}
                          {formatDistanceToNow(new Date(report.created_at), {
                            addSuffix: true,
                          })}
                        </p>
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                    <Badge className={getStatusColor(report.status)}>
                      {report.status}
                    </Badge>
                    <Badge variant="outline">{report.type}</Badge>
                    {report.status === 'completed' && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={downloadingId === report.id}
                        onClick={() => downloadReport(report)}
                      >
                        <Download className="h-4 w-4 mr-2" />
                        {downloadingId === report.id ? 'Preparing…' : 'Download PDF'}
                      </Button>
                    )}
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </>
  )
}
