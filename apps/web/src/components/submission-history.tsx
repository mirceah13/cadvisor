'use client'

import { useEffect, useState } from 'react'
import { ActivityList } from '@/components/activity-list'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { apiClient } from '@/lib/api-client'
import type { ActivityPage } from '@/lib/activity'

/** Everything recorded about one submission: uploads, edits, analyses, reviews, reports. */
export function SubmissionHistory({ submissionId }: { submissionId: string }) {
  const [page, setPage] = useState<ActivityPage | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    apiClient
      .get<ActivityPage>(`/audit/submissions/${submissionId}`)
      .then((result) => current && setPage(result))
      .catch(() => current && setError('Could not load the history. Please try again.'))
    return () => {
      current = false
    }
  }, [submissionId])

  return (
    <Card className="border-2">
      <CardHeader className="border-b">
        <CardTitle>History</CardTitle>
        <CardDescription>Who uploaded, changed, analysed and reviewed this submission</CardDescription>
      </CardHeader>
      <CardContent className="pt-2">
        {error ? (
          <p role="alert" className="py-6 text-center text-sm text-destructive">{error}</p>
        ) : !page ? (
          <p className="py-6 text-center text-sm text-muted-foreground">Loading…</p>
        ) : (
          <>
            <ActivityList entries={page.entries} />
            {page.total > page.entries.length && (
              <p className="pb-3 text-sm text-muted-foreground">
                Showing the latest {page.entries.length} of {page.total}.
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
