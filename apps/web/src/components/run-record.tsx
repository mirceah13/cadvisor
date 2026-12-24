'use client'

import { AlertTriangle } from 'lucide-react'
import { runUsed, type RunInputs } from '@/lib/activity'
import { useLang, useMessages } from '@/lib/i18n'
import { messages } from './run-record.messages'

interface Props {
  inputs?: RunInputs | null
  startedBy?: string | null
  outdated?: string[]
}

/** What an analysis run was given, and a warning when the submission has changed since. */
export function RunRecord({ inputs, startedBy, outdated = [] }: Props) {
  const m = useMessages(messages)
  const { lang } = useLang()
  const used = runUsed(inputs, lang)
  if (!used.length && !outdated.length) return null
  return (
    <div className="space-y-3">
      {outdated.length > 0 && (
        <div role="status" className="notice border-warning/50 bg-warning/10">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {m.outdatedTitle}
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-9 text-sm">
            {outdated.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          <p className="mt-1 pl-6 text-sm">{m.outdatedAction}</p>
        </div>
      )}
      {used.length > 0 && (
        <details className="rounded-md border bg-card px-4 py-3 text-sm">
          <summary className="cursor-pointer font-semibold">{m.usedTitle}</summary>
          <ul className="mt-2 space-y-1 text-muted-foreground">
            {startedBy && <li>{m.startedBy(startedBy)}</li>}
            {used.map((line) => (
              <li key={line} className="break-words">
                {line}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
