'use client'

import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import { useLoadingRouter } from '@/hooks/use-loading-router'
import { apiClient } from '@/lib/api-client'
import { DashboardNav } from '@/components/dashboard-nav'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { ArrowLeft, CheckCircle2, XCircle, AlertTriangle, Info, FileText } from 'lucide-react'
import { PdfViewer, type PdfDocument } from '@/components/pdf-viewer'
import { RunRecord } from '@/components/run-record'
import { RunChanges } from '@/components/run-changes'
import { EarlierDecision, RunRevision } from '@/components/run-revision'
import { FindingReview, ReviewBar, useReviewTeam, type Review, type ReviewState } from '@/components/finding-review'
import type { RunInputs } from '@/lib/activity'
import { checkLabel } from '@/components/analysis-coverage'
import { useFormat, useLang, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './messages'

interface AnalysisRun {
  id: string
  submission_id: string
  status: string
  findings_count?: number
  checks_completed: string[]
  inputs?: RunInputs | null
  started_by?: string | null
  outdated?: string[]
  error_message?: string
  review?: ReviewState | null
  created_at: string
}

interface Finding {
  id: string
  severity: string
  category: string
  title: string
  description: string
  status: string
  location?: string
  recommendation?: string
  metadata?: any
  reviews?: Review[]
  created_at: string
}

export default function AnalysisDetailPage() {
  const params = useParams()
  const router = useLoadingRouter()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  const { lang } = useLang()
  const team = useReviewTeam()

  const [analysisRun, setAnalysisRun] = useState<AnalysisRun | null>(null)
  const [findings, setFindings] = useState<Finding[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [report, setReport] = useState<PdfDocument | null>(null)

  useEffect(() => {
    fetchAnalysisRun()
    fetchFindings()
  }, [params.runId])

  const fetchAnalysisRun = async () => {
    try {
      const data = await apiClient.get<AnalysisRun>(`/analysis/runs/${params.runId}`)
      setAnalysisRun(data)
    } catch (err: any) {
      console.error('Failed to fetch analysis run:', err)
      setError(err.response?.data?.detail || m.loadFailed)
    } finally {
      setLoading(false)
    }
  }

  const fetchFindings = async () => {
    try {
      const data = await apiClient.get<Finding[]>(
        `/analysis/submissions/${params.id}/findings?analysis_run_id=${params.runId}`
      )
      setFindings(Array.isArray(data) ? data : [])
    } catch (err) {
      console.error('Failed to fetch findings:', err)
    }
  }

  // A decision or a comment changes the review's progress too
  const refresh = () => {
    fetchFindings()
    fetchAnalysisRun()
  }

  // A link from an email names the finding it is about: bring it into view
  const wanted = useSearchParams().get('finding')
  useEffect(() => {
    if (!wanted || !findings.length) return
    const target = document.getElementById(`finding-${wanted}`)
    if (target) {
      target.scrollIntoView({ block: 'center' })
      target.classList.add('ring-2', 'ring-primary')
    }
  }, [wanted, findings.length])

  const getSeverityIcon = (severity: string) => {
    switch (severity) {
      case 'critical':
        return <XCircle className="h-5 w-5 text-destructive" />
      case 'warning':
        return <AlertTriangle className="h-5 w-5 text-warning" />
      case 'info':
        return <Info className="h-5 w-5 text-info" />
      default:
        return <CheckCircle2 className="h-5 w-5 text-success" />
    }
  }

  const getSeverityBadge = (severity: string) => {
    switch (severity) {
      case 'critical':
        return 'destructive'
      case 'warning':
        return 'default'
      case 'info':
        return 'secondary'
      default:
        return 'outline'
    }
  }

  if (loading) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
          <Skeleton className="h-10 w-64 mb-6" />
          <Skeleton className="h-96" />
        </div>
      </>
    )
  }

  if (error || !analysisRun) {
    return (
      <>
        <DashboardNav />
        <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
          <Card className="border-destructive/30">
            <CardHeader>
              <CardTitle className="text-destructive">{m.error}</CardTitle>
            </CardHeader>
            <CardContent>
              <p>{error || m.notFound}</p>
              <Button onClick={() => router.back()} className="mt-4">
                <ArrowLeft className="mr-2 h-4 w-4" />
                {m.goBack}
              </Button>
            </CardContent>
          </Card>
        </div>
      </>
    )
  }

  const criticalCount = findings.filter(f => f.severity === 'critical').length
  const warningCount = findings.filter(f => f.severity === 'warning').length
  const infoCount = findings.filter(f => f.severity === 'info').length
  const passedChecks = analysisRun.checks_completed.length

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 px-4 pb-14 pt-7 sm:px-8 container max-w-7xl">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <Button
              variant="ghost"
              onClick={() => router.back()}
              className="mb-2"
            >
              <ArrowLeft className="mr-2 h-4 w-4" />
              {m.backToSubmission}
            </Button>
            <h1 className="text-3xl font-bold">{m.title}</h1>
            <p className="text-muted-foreground">
              {m.runAgo(fmt.ago(analysisRun.created_at))}
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-3">
            {analysisRun.status === 'completed' && (
              <Button
                variant="outline"
                onClick={() =>
                  setReport({
                    src: `/reports/${analysisRun.id}/download?inline=true`,
                    title: m.report,
                    subtitle: analysisRun.review?.complete ? undefined : m.reportDraft,
                    filename: `compliance_report_${analysisRun.id.slice(0, 8)}.pdf`,
                  })
                }
              >
                <FileText className="mr-2 h-4 w-4" />
                {m.viewReport}
              </Button>
            )}
            <Badge
              variant={analysisRun.status === 'completed' ? 'default' : 'destructive'}
              className="text-lg px-4 py-2"
            >
              {label(c.status, analysisRun.status)}
            </Badge>
          </div>
        </div>

        <div className="mb-6">
          <RunRecord inputs={analysisRun.inputs} startedBy={analysisRun.started_by} outdated={analysisRun.outdated} />
          {analysisRun.status === 'completed' && (
            <div className="mt-3">
              <RunChanges runId={analysisRun.id} />
            </div>
          )}
          {analysisRun.status === 'completed' && (
            <div className="mt-3">
              <RunRevision runId={analysisRun.id} />
            </div>
          )}
        </div>

        {analysisRun.status === 'completed' && (
          <ReviewBar
            submissionId={analysisRun.submission_id}
            runId={analysisRun.id}
            review={analysisRun.review}
            onChanged={refresh}
            findings={findings}
            rights={team.rights}
            reviewers={team.reviewers}
            meId={team.me?.user_id}
          />
        )}

        {/* Metrics Dashboard */}
        <div className="grid gap-4 md:grid-cols-4 mb-6">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {m.totalFindings}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold">{findings.length}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {m.issuesDetected}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {m.critical}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-destructive">{criticalCount}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {m.criticalHint}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {m.warnings}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-warning">{warningCount}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {m.warningsHint}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {m.informational}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-bold text-info">{infoCount}</div>
              <p className="text-xs text-muted-foreground mt-1">
                {m.informationalHint}
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Compliance Summary */}
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>{m.summaryTitle}</CardTitle>
            <CardDescription>
              {m.summaryDescription}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium">{m.checksCompleted}</span>
                  <span className="text-sm text-muted-foreground">{m.checksCount(passedChecks)}</span>
                </div>
                {analysisRun.checks_completed.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {analysisRun.checks_completed.map((check) => (
                      <Badge key={check} variant="outline">
                        {checkLabel(check, lang)}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">{m.noChecks}</p>
                )}
              </div>

              {analysisRun.error_message && (
                <div className="p-4 bg-destructive/5 rounded-lg border border-destructive/30">
                  <h4 className="text-sm font-semibold text-destructive mb-1">
                    {m.error}
                  </h4>
                  <p className="text-sm text-muted-foreground">
                    {analysisRun.error_message}
                  </p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Findings by Severity */}
        {findings.length > 0 ? (
          <>
            {criticalCount > 0 && (
              <Card className="mb-6 border-destructive/30">
                <CardHeader>
                  <CardTitle className="text-destructive flex items-center gap-2">
                    <XCircle className="h-5 w-5" />
                    {m.criticalIssues(criticalCount)}
                  </CardTitle>
                  <CardDescription>
                    {m.criticalIssuesDescription}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-4">
                    {findings.filter(f => f.severity === 'critical').map((finding) => (
                      <div key={finding.id} id={`finding-${finding.id}`} className="scroll-mt-24 p-4 rounded-lg border border-destructive/30 bg-destructive/5">
                        <div className="flex items-start justify-between mb-2">
                          <div className="flex items-center gap-2">
                            {getSeverityIcon(finding.severity)}
                            <Badge variant="outline">{checkLabel(finding.category, lang)}</Badge>
                          </div>
                          <Badge variant="outline">{label(c.findingStatus, finding.status)}</Badge>
                        </div>
                        <h4 className="font-semibold mb-2">{finding.title}</h4>
                        <p className="text-sm text-muted-foreground mb-3">
                          {finding.description}
                        </p>
                        {finding.recommendation && (
                          <div className="p-3 bg-background rounded-md">
                            <p className="text-sm font-medium mb-1">{m.recommendation}</p>
                            <p className="text-sm">{finding.recommendation}</p>
                          </div>
                        )}
                        <EarlierDecision metadata={finding.metadata} />
                        <FindingReview finding={finding} rights={team.rights} onChanged={refresh} locked={!!analysisRun.review?.complete} />
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {warningCount > 0 && (
              <Card className="mb-6 border-warning/40">
                <CardHeader>
                  <CardTitle className="text-warning flex items-center gap-2">
                    <AlertTriangle className="h-5 w-5" />
                    {m.warningsCount(warningCount)}
                  </CardTitle>
                  <CardDescription>
                    {m.warningsDescription}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-4">
                    {findings.filter(f => f.severity === 'warning').map((finding) => (
                      <div key={finding.id} id={`finding-${finding.id}`} className="scroll-mt-24 p-4 rounded-lg border">
                        <div className="flex items-start justify-between mb-2">
                          <div className="flex items-center gap-2">
                            {getSeverityIcon(finding.severity)}
                            <Badge variant="outline">{checkLabel(finding.category, lang)}</Badge>
                          </div>
                          <Badge variant="outline">{label(c.findingStatus, finding.status)}</Badge>
                        </div>
                        <h4 className="font-semibold mb-2">{finding.title}</h4>
                        <p className="text-sm text-muted-foreground mb-3">
                          {finding.description}
                        </p>
                        {finding.recommendation && (
                          <div className="p-3 bg-muted rounded-md">
                            <p className="text-sm font-medium mb-1">{m.recommendation}</p>
                            <p className="text-sm">{finding.recommendation}</p>
                          </div>
                        )}
                        <EarlierDecision metadata={finding.metadata} />
                        <FindingReview finding={finding} rights={team.rights} onChanged={refresh} locked={!!analysisRun.review?.complete} />
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {infoCount > 0 && (
              <Card className="mb-6">
                <CardHeader>
                  <CardTitle className="text-info flex items-center gap-2">
                    <Info className="h-5 w-5" />
                    {m.informationalCount(infoCount)}
                  </CardTitle>
                  <CardDescription>
                    {m.informationalDescription}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="space-y-4">
                    {findings.filter(f => f.severity === 'info').map((finding) => (
                      <div key={finding.id} id={`finding-${finding.id}`} className="scroll-mt-24 p-4 rounded-lg border">
                        <div className="flex items-start justify-between mb-2">
                          <div className="flex items-center gap-2">
                            {getSeverityIcon(finding.severity)}
                            <Badge variant="outline">{checkLabel(finding.category, lang)}</Badge>
                          </div>
                          <Badge variant="outline">{label(c.findingStatus, finding.status)}</Badge>
                        </div>
                        <h4 className="font-semibold mb-2">{finding.title}</h4>
                        <p className="text-sm text-muted-foreground">
                          {finding.description}
                        </p>
                        <EarlierDecision metadata={finding.metadata} />
                        <FindingReview finding={finding} rights={team.rights} onChanged={refresh} locked={!!analysisRun.review?.complete} />
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}
          </>
        ) : (
          <Card>
            <CardContent className="pt-6">
              <div className="text-center py-12">
                <CheckCircle2 className="mx-auto h-12 w-12 text-success mb-4" />
                <h3 className="text-lg font-semibold mb-2">{m.noIssuesTitle}</h3>
                <p className="text-muted-foreground">
                  {analysisRun.status === 'completed' 
                    ? m.noIssuesCompleted
                    : m.noIssuesOther}
                </p>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
      <PdfViewer document={report} onClose={() => setReport(null)} />
    </>
  )
}
