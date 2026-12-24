'use client'

import { format } from 'date-fns'
import { actorName, detailLines, subject, type ActivityEntry } from '@/lib/activity'

/** Audit records, newest first, one row each: when, who, what, and the facts that matter. */
export function ActivityList({ entries, showAddress = false }: { entries: ActivityEntry[]; showAddress?: boolean }) {
  if (!entries.length) {
    return <p className="py-6 text-center text-sm text-muted-foreground">Nothing recorded yet.</p>
  }
  return (
    <ol className="divide-y">
      {entries.map((entry) => {
        const about = subject(entry)
        const lines = detailLines(entry)
        return (
          <li key={entry.id} className="grid gap-x-4 gap-y-1 py-3 text-sm sm:grid-cols-[9.5rem_1fr]">
            <time dateTime={entry.at} className="tabular-nums text-muted-foreground">
              {format(new Date(entry.at), 'd MMM yyyy, HH:mm')}
            </time>
            <div className="min-w-0">
              <p className="break-words">
                <span className="font-semibold">{actorName(entry)}</span>
                <span className="text-muted-foreground"> · </span>
                {entry.label}
                {about && <span className="font-medium">: {about}</span>}
              </p>
              {lines.map((line) => (
                <p key={line} className="break-words text-muted-foreground">
                  {line}
                </p>
              ))}
              {showAddress && entry.ip_address && (
                <p className="text-xs text-muted-foreground">from {entry.ip_address}</p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
