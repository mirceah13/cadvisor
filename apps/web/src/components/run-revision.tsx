'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { CheckCircle2, AlertCircle, FileDiff, History, Sparkles } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './run-revision.messages'

interface Listed {
  id: string
  severity: string
  status: string
  title: string
  rule: string | null
  drawing: string | null
  earlier_status?: string
  drawing_changed?: boolean
  carried?: boolean
}

export interface RunRevisionResult {
  baseline: { run_id: string; outcome: string | null; by: string | null; at: string | null; note: string | null } | null
  summary?: { resolved: number; still_open: number; new: number; carried: number; dismissed_again: number }
  resolved?: Listed[]
  still_open?: Listed[]
  dismissed_again?: Listed[]
  new?: Listed[]
  files?: { name: string; change: string; was: string | null }[]
}

/** Where a submission stands with its reviewer, as the server gives it on a submission. */
export interface SubmissionReview {
  run_id: string
  outcome: string
  by: string | null
  at: string | null
  note: string | null
  files_revised: boolean
  analysed_since: boolean
  next: 'revise' | 'analyse' | null
}

function Group({
  heading,
  list,
  icon,
  where,
}: {
  heading: string
  list: Listed[]
  icon: React.ReactNode
  where?: boolean
}) {
  const m = useMessages(messages)
  if (!list.length) return null
  return (
    <div className="space-y-1">
      <p className="flex items-center gap-2 font-semibold">
        {icon}
        {heading}
      </p>
      <ul className="space-y-1 border-l-2 pl-3">
        {list.map((f) => (
          <li key={f.id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {f.rule && (
              <Badge variant="outline" className="text-[0.7rem]">
                {f.rule}
              </Badge>
            )}
            <span className="break-words">{f.title}</span>
            {f.drawing && <span className="text-muted-foreground">· {f.drawing}</span>}
            {where && f.drawing_changed != null && (
              <span className="text-muted-foreground">({f.drawing_changed ? m.onRevised : m.onUnchanged})</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/**
 * What this run's drawings did to the findings of the last completed review
 * before it. Shows nothing for a run with no earlier review.
 */
export function RunRevision({ runId }: { runId: string }) {
  const [result, setResult] = useState<RunRevisionResult | null>(null)
  const m = useMessages(messages)
  const fmt = useFormat()

  useEffect(() => {
    let current = true
    setResult(null)
    apiClient
      .get<RunRevisionResult>(`/analysis/runs/${runId}/revision`)
      .then((r) => current && setResult(r))
      .catch(() => current && setResult(null)) // left out when it cannot load, not an error on the page
    return () => {
      current = false
    }
  }, [runId])

  if (!result?.baseline || !result.summary) return null
  const { baseline, summary, files = [] } = result
  const when = baseline.at ? fmt.date(baseline.at) : ''
  const changed = files.filter((f) => f.change !== 'unchanged')

  return (
    <section className="rounded-md border bg-card px-4 py-3 text-sm" aria-label={m.heading(baseline.by, when, baseline.outcome)}>
      <p className="font-semibold">
        <History className="mr-2 inline h-4 w-4" aria-hidden="true" />
        {m.heading(baseline.by, when, baseline.outcome)}
      </p>
      <p className="mt-1 text-muted-foreground">{m.counts(summary.resolved, summary.still_open, summary.new)}</p>
      <div className="mt-3 space-y-4">
        {baseline.note && (
          <p>
            <span className="text-muted-foreground">{m.note}</span> {baseline.note}
          </p>
        )}
        {changed.length > 0 && (
          <div>
            <p className="flex items-center gap-2 font-semibold">
              <FileDiff className="h-4 w-4" aria-hidden="true" />
              {m.drawings}
            </p>
            <ul className="mt-1 space-y-1 border-l-2 pl-3">
              {files.map((f) => (
                <li key={f.name} className="flex flex-wrap items-center gap-x-2">
                  <span className="break-all">{f.name}</span>
                  <Badge variant={f.change === 'unchanged' ? 'outline' : 'secondary'} className="text-[0.7rem]">
                    {m.change[f.change] ?? f.change}
                  </Badge>
                  {f.was && <span className="text-muted-foreground">{m.replaces(f.was)}</span>}
                </li>
              ))}
            </ul>
          </div>
        )}
        <Group
          heading={m.resolved(result.resolved?.length ?? 0)}
          list={result.resolved ?? []}
          icon={<CheckCircle2 className="h-4 w-4 text-green-700" aria-hidden="true" />}
        />
        <Group
          heading={m.stillOpen(result.still_open?.length ?? 0)}
          list={result.still_open ?? []}
          icon={<AlertCircle className="h-4 w-4 text-destructive" aria-hidden="true" />}
          where
        />
        <Group
          heading={m.fresh(result.new?.length ?? 0)}
          list={result.new ?? []}
          icon={<Sparkles className="h-4 w-4" aria-hidden="true" />}
        />
        <Group
          heading={m.dismissedAgain(result.dismissed_again?.length ?? 0)}
          list={(result.dismissed_again ?? []).filter((f) => !f.carried)}
          icon={<History className="h-4 w-4 text-muted-foreground" aria-hidden="true" />}
          where
        />
        {summary.carried > 0 && <p className="text-muted-foreground">{m.carried(summary.carried)}</p>}
        {!summary.resolved && !summary.still_open && !summary.new && !summary.carried && !summary.dismissed_again && (
          <p className="text-muted-foreground">{m.nothingToCompare}</p>
        )}
      </div>
    </section>
  )
}

/** On a finding the earlier review also had: what was decided there, by whom, and whether it still stands. */
export function EarlierDecision({ metadata }: { metadata?: any }) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const earlier = metadata?.earlier
  if (!earlier || typeof earlier !== 'object' || !m.earlier[earlier.status]) return null
  const decided = ['accepted', 'modified', 'rejected'].includes(earlier.status)
  return (
    <div className="rounded-md border border-dashed px-3 py-2 text-sm">
      <p className="font-medium">
        <History className="mr-1.5 inline h-3.5 w-3.5" aria-hidden="true" />
        {m.earlier[earlier.status]}
        {earlier.by ? ` ${m.by(earlier.by)}` : ''}
        {earlier.at ? ` · ${fmt.date(earlier.at)}` : ''}
      </p>
      {earlier.note && <p className="mt-1 break-words text-muted-foreground">“{earlier.note}”</p>}
      {decided && (
        <p className="mt-1 text-muted-foreground">{earlier.carried ? m.earlierCarried : earlier.drawing_changed ? m.earlierRevised : null}</p>
      )}
    </div>
  )
}

/** On the submission page: the reviewer asked for changes, and what to do about it. Nothing once it was analysed again. */
export function ChangesNeeded({ submissionId, review }: { submissionId: string; review?: SubmissionReview | null }) {
  const m = useMessages(messages)
  const fmt = useFormat()
  if (!review?.next) return null
  return (
    <div role="status" className="rounded-md border-2 border-amber-500/60 bg-amber-50 px-4 py-3 text-sm text-amber-950">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <p className="font-semibold">
            <AlertCircle className="mr-2 inline h-4 w-4" aria-hidden="true" />
            {m.changesNeeded(review.by, review.at ? fmt.date(review.at) : '')}
          </p>
          {review.note && <p className="break-words">“{review.note}”</p>}
          <p>{review.next === 'revise' ? m.nextRevise : m.nextAnalyse}</p>
        </div>
        <Button variant="outline" size="sm" asChild>
          <Link href={`/submissions/${submissionId}/analysis/${review.run_id}`}>{m.seeReview}</Link>
        </Button>
      </div>
    </div>
  )
}
