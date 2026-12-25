'use client'

import { useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, ClipboardCheck, FileWarning } from 'lucide-react'
import { apiClient } from '@/lib/api-client'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { LoadingLink } from '@/components/loading-link'
import { useMessages } from '@/lib/i18n'
import type { ReviewState } from '@/components/finding-review'
import { messages } from './my-reviews.messages'

interface Item {
  submission_id: string
  submission: string
  project: string
  run_id: string | null
  review: ReviewState | null
  status: 'waiting' | 'no_analysis' | 'complete'
}

/**
 * The submissions the signed-in person is asked to review, those still waiting
 * first. Shown only to someone who has been asked to review something.
 */
export function MyReviews() {
  const m = useMessages(messages)
  const [queue, setQueue] = useState<{ waiting: number; reviews: Item[] } | null>(null)
  const [showDone, setShowDone] = useState(false)

  useEffect(() => {
    apiClient
      .get<{ waiting: number; reviews: Item[] }>('/dashboard/reviews')
      .then(setQueue)
      .catch(() => setQueue(null))
  }, [])

  if (!queue || queue.reviews.length === 0) return null
  const open = queue.reviews.filter((r) => r.status !== 'complete')
  const done = queue.reviews.filter((r) => r.status === 'complete')
  const hrefOf = (r: Item) => (r.run_id ? `/submissions/${r.submission_id}/analysis/${r.run_id}` : `/submissions/${r.submission_id}`)

  const row = (r: Item) => (
    <li key={r.submission_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
      <div className="min-w-[12rem] flex-1">
        <p className="text-sm font-semibold">{r.submission}</p>
        <p className="text-xs text-muted-foreground">{r.project}</p>
      </div>
      <div className="min-w-[14rem] flex-1 text-sm text-muted-foreground">
        {r.status === 'no_analysis' || !r.review ? (
          m.noAnalysis
        ) : r.status === 'complete' ? (
          <span className="flex items-center gap-1.5">
            {r.review.outcome === 'approved' ? (
              <CheckCircle2 className="h-4 w-4 text-success" />
            ) : (
              <FileWarning className="h-4 w-4 text-warning" />
            )}
            {r.review.outcome === 'approved' ? m.approved : m.changesRequested}
          </span>
        ) : r.review.pending === 0 ? (
          <span className="text-foreground">{m.readyToComplete}</span>
        ) : (
          <>
            <Progress
              value={r.review.total ? (r.review.decided / r.review.total) * 100 : 0}
              className="mb-1 h-1.5"
              aria-label={m.decided(r.review.decided, r.review.total)}
            />
            {m.decided(r.review.decided, r.review.total)}
            {r.review.needs_info > 0 && ` · ${m.needsInfo(r.review.needs_info)}`}
          </>
        )}
      </div>
      <Button size="sm" variant={r.status === 'waiting' ? 'default' : 'outline'} asChild>
        <LoadingLink href={hrefOf(r)}>
          {r.status === 'waiting' ? m.open : m.view}
          <ArrowRight className="ml-1 h-4 w-4" />
        </LoadingLink>
      </Button>
    </li>
  )

  return (
    <section aria-label={m.title} className="rounded-lg border bg-card p-5">
      <div className="flex items-center gap-3">
        <ClipboardCheck className="h-5 w-5 text-primary" aria-hidden />
        <div>
          <h2 className="text-base font-semibold">{m.title}</h2>
          <p className="text-sm text-muted-foreground">{m.waiting(queue.waiting)}</p>
        </div>
      </div>
      {open.length > 0 && <ul className="mt-2 divide-y">{open.map(row)}</ul>}
      {done.length > 0 && (
        <>
          <button
            type="button"
            onClick={() => setShowDone(!showDone)}
            className="mt-3 text-sm font-semibold text-muted-foreground hover:text-foreground"
          >
            {showDone ? m.hideDone : m.showDone(done.length)}
          </button>
          {showDone && <ul className="divide-y">{done.map(row)}</ul>}
        </>
      )}
    </section>
  )
}
