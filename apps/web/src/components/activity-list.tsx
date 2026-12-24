'use client'

import { actorName, detailLines, subject, type ActivityEntry } from '@/lib/activity'
import { useFormat, useLang, useMessages } from '@/lib/i18n'
import { messages } from './activity-list.messages'

/** Audit records, newest first, one row each: when, who, what, and the facts that matter. */
export function ActivityList({ entries, showAddress = false }: { entries: ActivityEntry[]; showAddress?: boolean }) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const { lang } = useLang()
  if (!entries.length) {
    return <p className="py-6 text-center text-sm text-muted-foreground">{m.empty}</p>
  }
  return (
    <ol className="divide-y">
      {entries.map((entry) => {
        const about = subject(entry, lang)
        const lines = detailLines(entry, lang)
        return (
          <li key={entry.id} className="grid gap-x-4 gap-y-1 py-3 text-sm sm:grid-cols-[9.5rem_1fr]">
            <time dateTime={entry.at} className="tabular-nums text-muted-foreground">
              {fmt.dateTime(entry.at)}
            </time>
            <div className="min-w-0">
              <p className="break-words">
                <span className="font-semibold">{actorName(entry)}</span>
                <span className="text-muted-foreground"> · </span>
                {m.actions[entry.action] ?? entry.label}
                {about && <span className="font-medium">: {about}</span>}
              </p>
              {lines.map((line) => (
                <p key={line} className="break-words text-muted-foreground">
                  {line}
                </p>
              ))}
              {showAddress && entry.ip_address && (
                <p className="text-xs text-muted-foreground">{m.from(entry.ip_address)}</p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
