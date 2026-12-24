'use client'

import { useEffect, useState } from 'react'
import { GitCompareArrows } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './run-changes.messages'

interface Difference {
  id: string
  title: string
  severity: string
  source: 'rule' | 'model' | 'check'
  rule: string | null
  drawing: string | null
  why: string
  from?: string
  to?: string
}

export interface RunChangesResult {
  run_id: string
  number?: number
  against: { id: string; number: number; created_at: string } | null
  same?: number
  new?: Difference[]
  gone?: Difference[]
  severity_changed?: Difference[]
  input_changes?: string[]
  inputs_known?: boolean
  summary?: string
}

/** Differences grouped by their reason, so one cause is said once however many findings it explains. */
export function byReason(list: Difference[]): { why: string; findings: Difference[] }[] {
  const groups: { why: string; findings: Difference[] }[] = []
  for (const finding of list) {
    const group = groups.find((g) => g.why === finding.why)
    if (group) group.findings.push(finding)
    else groups.push({ why: finding.why, findings: [finding] })
  }
  return groups
}

function Group({ heading, list }: { heading: string; list: Difference[] }) {
  const m = useMessages(messages)
  if (!list.length) return null
  return (
    <div className="space-y-2">
      <p className="font-semibold">{heading}</p>
      {byReason(list).map((group) => (
        <div key={group.why} className="space-y-1 border-l-2 pl-3">
          <ul className="space-y-1">
            {group.findings.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <Badge variant="outline" className="text-[0.7rem]">
                  {f.rule ?? m.source[f.source]}
                </Badge>
                <span className="break-words">{f.title}</span>
                {f.drawing && <span className="text-muted-foreground">· {f.drawing}</span>}
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground">{group.why}</p>
        </div>
      ))}
    </div>
  )
}

/** What this run found differently from the run before it, and why. Shows nothing for a first run. */
export function RunChanges({ runId }: { runId: string }) {
  const [result, setResult] = useState<RunChangesResult | null>(null)
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()

  useEffect(() => {
    let current = true
    setResult(null)
    apiClient
      .get<RunChangesResult>(`/analysis/runs/${runId}/changes`)
      .then((r) => current && setResult(r))
      .catch(() => current && setResult(null)) // a comparison that cannot load is left out, not an error on the page
    return () => {
      current = false
    }
  }, [runId])

  if (!result?.against) return null
  const { against, summary, input_changes = [], severity_changed = [] } = result
  const identical = !result.new?.length && !result.gone?.length && !severity_changed.length

  return (
    <details className="rounded-md border bg-card px-4 py-3 text-sm" open={!identical}>
      <summary className="cursor-pointer font-semibold">
        <GitCompareArrows className="mr-2 inline h-4 w-4" aria-hidden="true" />
        {m.comparedWith(against.number, fmt.dateTime(against.created_at), summary ?? '')}
      </summary>
      <div className="mt-3 space-y-4">
        {input_changes.length > 0 && (
          <div>
            <p className="font-semibold">{m.inputDifferences}</p>
            <ul className="list-disc pl-5 text-muted-foreground">
              {input_changes.map((change) => (
                <li key={change}>{change}</li>
              ))}
            </ul>
          </div>
        )}
        {identical && input_changes.length === 0 && (
          <p className="text-muted-foreground">{m.sameFindings(result.same)}</p>
        )}
        <Group heading={m.newInRun(result.new?.length ?? 0)} list={result.new ?? []} />
        <Group heading={m.noLongerReported(result.gone?.length ?? 0)} list={result.gone ?? []} />
        {severity_changed.length > 0 && (
          <div className="space-y-1">
            <p className="font-semibold">{m.differentSeverity(severity_changed.length)}</p>
            <ul className="space-y-1">
              {severity_changed.map((f) => (
                <li key={f.id}>
                  {f.title}: {label(c.severity, f.from)} → {label(c.severity, f.to)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </details>
  )
}
