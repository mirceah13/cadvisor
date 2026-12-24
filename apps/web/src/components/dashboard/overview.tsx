'use client'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { BrickLoader } from '@/components/brick-loader'
import { Tilt } from '@/components/landing/motion'
import { EmptyScene } from '@/components/landing/brick-scene'
import { Skeleton } from '@/components/ui/skeleton'
import {
  FileText,
  CheckCircle2,
  AlertTriangle,
  FolderOpen,
  TrendingUp,
  TrendingDown,
  Minus,
  Zap,
  HardDrive,
  Plus,
} from 'lucide-react'
import { DashboardStats, TrendsData } from '@/lib/api-client'
import { useRouter } from 'next/navigation'
import { LoadingLink } from '@/components/loading-link'
import { Button } from '@/components/ui/button'
import { triggerLoading } from '@/components/global-loading-spinner'
import { useFormat, useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './overview.messages'

interface DashboardOverviewProps {
  stats: DashboardStats | null
  trends: TrendsData | null
  loading: boolean
  error: string | null
  onRetry: () => void
}

function TrendBadge({ changePct }: { changePct: number | null }) {
  const fmt = useFormat()
  if (changePct === null) return null
  const abs = Math.abs(changePct)
  const shown = fmt.number(abs)
  if (abs < 0.5) return <span className="flex items-center gap-0.5 text-xs text-muted-foreground"><Minus className="h-3 w-3" /> {shown}%</span>
  if (changePct > 0) return <span className="flex items-center gap-0.5 text-xs text-success "><TrendingUp className="h-3 w-3" /> {shown}%</span>
  return <span className="flex items-center gap-0.5 text-xs text-destructive"><TrendingDown className="h-3 w-3" /> {shown}%</span>
}

export function DashboardOverview({ stats, trends, loading, error, onRetry }: DashboardOverviewProps) {
  const router = useRouter()
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()

  if (loading) {
    return (
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {[...Array(4)].map((_, i) => (
          <Card key={i}>
            <CardHeader className="pb-2">
              <Skeleton className="h-4 w-24" />
            </CardHeader>
            <CardContent>
              <Skeleton className="h-8 w-16 mb-1" />
              <Skeleton className="h-3 w-28" />
            </CardContent>
          </Card>
        ))}
      </div>
    )
  }

  if (error || !stats) {
    return (
      <div className="brick rounded-md bg-card p-6 text-center py-8">
        <AlertTriangle className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
        <p className="text-sm text-muted-foreground mb-3">
          {error || m.loadFailed}
        </p>
        <button onClick={onRetry} className="text-sm font-semibold text-primary underline-offset-4 hover:underline">
          {c.actions.tryAgain}
        </button>
      </div>
    )
  }

  // Empty state for new users
  if (stats.projects.total === 0) {
    return (
      <div className="brick on-plate studs relative rounded-lg bg-card p-8 [--stud-color:var(--tan-deep)] [--stud-count:6] [--stud-inset:24px]">
        <div className="mx-auto max-w-sm text-center">
          <EmptyScene />
          <h3 className="text-lg font-semibold mb-1">{m.getStarted}</h3>
          <p className="text-sm text-muted-foreground mb-6">
            {m.getStartedText}
          </p>
          <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
            <Button size="sm" asChild onClick={() => triggerLoading()}>
              <LoadingLink href="/projects/new">
                <Plus className="mr-2 h-4 w-4" />
                {m.createProject}
              </LoadingLink>
            </Button>
            <Button size="sm" variant="outline" asChild onClick={() => triggerLoading()}>
              <LoadingLink href="/submissions/new">
                <FileText className="mr-2 h-4 w-4" />
                {m.newSubmission}
              </LoadingLink>
            </Button>
          </div>
        </div>
      </div>
    )
  }

  const noCritical = stats.findings.critical === 0
  const needAttention = stats.findings.critical + stats.findings.high
  const needReview = stats.findings.medium

  const attentionSub = needAttention > 0
    ? m.needAttention(needAttention)
    : needReview > 0
    ? m.needReview(needReview)
    : m.noUrgent

  const statCards = [
    {
      title: m.projects,
      value: fmt.number(stats.projects.total),
      sub: m.activeProjects(stats.projects.active),
      icon: FolderOpen,
      link: '/projects',
      trend: trends?.active_projects.change_pct ?? null,
    },
    {
      title: m.submissions,
      value: fmt.number(stats.submissions.total),
      sub: m.submissionsSub(stats.submissions.analyzed, stats.usage.submissions_this_month),
      icon: FileText,
      link: '/submissions',
      trend: trends?.submissions.change_pct ?? null,
    },
    {
      title: m.totalFindings,
      value: fmt.number(stats.findings.total),
      sub: attentionSub,
      icon: CheckCircle2,
      link: '/submissions',
      trend: trends?.findings.change_pct ?? null,
    },
    {
      title: m.criticalIssues,
      value: fmt.number(stats.findings.critical),
      sub: noCritical ? m.noCritical : m.highSeverity(stats.findings.high),
      icon: AlertTriangle,
      link: '/submissions',
      alert: !noCritical,
      trend: null,
    },
  ]

  const usageCards = [
    {
      title: m.analysesToday,
      value: fmt.number(stats.usage.analyses_today),
      sub: m.pendingSubmissions(stats.submissions.pending),
      icon: Zap,
      link: '/submissions',
    },
    {
      title: m.storageUsed,
      value: fmt.bytes(stats.usage.storage_mb * 1024 * 1024),
      sub: m.findingsAccepted(stats.findings.accepted),
      icon: HardDrive,
      link: null,
      isText: true,
    },
  ]

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {statCards.map((card) => {
          const Icon = card.icon
          return (
            <Tilt key={card.title}>
            <Card
              className={`h-full studs relative cursor-pointer brick-press [--stud-count:2] ${card.alert ? '[--lip-color:var(--destructive-lip)] [--stud-color:var(--destructive)]' : '[--stud-color:var(--tan-deep)]'}`}
              onClick={() => router.push(card.link)}
            >
              <CardHeader className="flex flex-row items-center justify-between pb-1 space-y-0">
                <CardTitle className="font-sans text-xs font-bold text-muted-foreground uppercase tracking-[0.1em]">
                  {card.title}
                </CardTitle>
                <Icon className={`h-4 w-4 ${card.alert ? 'text-destructive' : 'text-tan-deep'}`} />
              </CardHeader>
              <CardContent>
                <div className={`font-display text-4xl font-bold tabular ${card.alert ? 'text-destructive' : 'text-foreground'}`}>
                  {card.value}
                </div>
                <div className="flex items-center justify-between mt-1">
                  <p className="text-xs text-muted-foreground">{card.sub}</p>
                  <TrendBadge changePct={card.trend} />
                </div>
              </CardContent>
            </Card>
            </Tilt>
          )
        })}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {usageCards.map((card) => {
          const Icon = card.icon
          const inner = (
            <Card
              key={card.title}
              className={card.link ? 'cursor-pointer brick-press' : ''}
              onClick={card.link ? () => router.push(card.link!) : undefined}
            >
              <CardHeader className="flex flex-row items-center justify-between pb-1 space-y-0">
                <CardTitle className="font-sans text-xs font-bold text-muted-foreground uppercase tracking-[0.1em]">
                  {card.title}
                </CardTitle>
                <Icon className="h-4 w-4 text-tan-deep" />
              </CardHeader>
              <CardContent>
                <div className="font-display text-4xl font-bold tabular text-foreground">{card.value}</div>
                <p className="text-xs text-muted-foreground mt-1">{card.sub}</p>
              </CardContent>
            </Card>
          )
          return inner
        })}
      </div>
    </div>
  )
}
