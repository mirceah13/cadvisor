'use client'

import { AlertTriangle } from 'lucide-react'
import { runUsed, type RunInputs } from '@/lib/activity'

interface Props {
  inputs?: RunInputs | null
  startedBy?: string | null
  outdated?: string[]
}

/** What an analysis run was given, and a warning when the submission has changed since. */
export function RunRecord({ inputs, startedBy, outdated = [] }: Props) {
  const used = runUsed(inputs)
  if (!used.length && !outdated.length) return null
  return (
    <div className="space-y-3">
      {outdated.length > 0 && (
        <div role="status" className="notice border-warning/50 bg-warning/10">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            These results are out of date
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-9 text-sm">
            {outdated.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          <p className="mt-1 pl-6 text-sm">Run the analysis again to check the submission as it is now.</p>
        </div>
      )}
      {used.length > 0 && (
        <details className="rounded-md border bg-card px-4 py-3 text-sm">
          <summary className="cursor-pointer font-semibold">What this run used</summary>
          <ul className="mt-2 space-y-1 text-muted-foreground">
            {startedBy && <li>Started by {startedBy}</li>}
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
