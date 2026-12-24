'use client'

import { useEffect, useState } from 'react'
import { ActivityList } from '@/components/activity-list'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { apiClient } from '@/lib/api-client'
import type { ActivityPage } from '@/lib/activity'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import { messages } from './submission-history.messages'

/** Everything recorded about one submission: uploads, edits, analyses, reviews, reports. */
export function SubmissionHistory({ submissionId }: { submissionId: string }) {
  const [page, setPage] = useState<ActivityPage | null>(null)
  const m = useMessages(messages)
  const c = useMessages(common)
  const [error, setError] = useState(false)

  useEffect(() => {
    let current = true
    apiClient
      .get<ActivityPage>(`/audit/submissions/${submissionId}`)
      .then((result) => current && setPage(result))
      .catch(() => current && setError(true))
    return () => {
      current = false
    }
  }, [submissionId])

  return (
    <Card className="border-2">
      <CardHeader className="border-b">
        <CardTitle>{m.title}</CardTitle>
        <CardDescription>{m.description}</CardDescription>
      </CardHeader>
      <CardContent className="pt-2">
        {error ? (
          <p role="alert" className="py-6 text-center text-sm text-destructive">{m.loadError}</p>
        ) : !page ? (
          <p className="py-6 text-center text-sm text-muted-foreground">{c.states.loading}</p>
        ) : (
          <>
            <ActivityList entries={page.entries} />
            {page.total > page.entries.length && (
              <p className="pb-3 text-sm text-muted-foreground">
                {m.showing(page.entries.length, page.total)}
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
