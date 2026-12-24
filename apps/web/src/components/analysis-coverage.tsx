'use client'

import Link from 'next/link'
import { BookMarked, CheckCircle2, CircleDashed, CircleSlash, Ruler, XCircle } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

export interface CheckCoverage {
  status: 'assessed' | 'not_assessed' | 'failed'
  method?: 'rules' | 'model_grounded' | 'rules_and_model'
  rule_findings?: number
  rulebooks?: { id: string; version: string; regulation: string }[]
  model_findings?: number
  model_pass?: { status?: string; reason?: string; action?: 'add_regulation' }
  reason?: string
  action?: 'add_regulation'
  provider?: 'openai' | 'anthropic' | 'ollama'
  model?: string
  effort?: string
  usage?: ModelUsage
  findings?: number
  facts_read?: number
  files_read?: number
  regulations_used?: number
  sources?: string[]
  discarded?: { title: string; reason: string }[]
  not_assessed?: { topic: string; reason: string }[]
  truncated?: boolean
}

export interface ModelUsage {
  calls?: number
  input_tokens?: number
  output_tokens?: number
  /** List-price cost in US dollars; null when the model's price is not known. */
  cost_usd?: number | null
  seconds?: number
}

/** "12,340 tokens in, 2,100 out, $0.05, 38 s" */
export function usageLabel(usage?: ModelUsage | null) {
  if (!usage || usage.input_tokens == null) return null
  const cost = usage.cost_usd
  return [
    `${usage.input_tokens.toLocaleString('en-US')} tokens in, ${(usage.output_tokens ?? 0).toLocaleString('en-US')} out`,
    cost != null && (cost < 0.01 ? 'under $0.01' : `$${cost.toFixed(2)}`),
    usage.seconds != null && `${Math.round(usage.seconds)} s`,
  ]
    .filter(Boolean)
    .join(', ')
}

const labels: Record<string, string> = {
  fire_safety: 'Fire safety',
  accessibility: 'Accessibility',
  general_compliance: 'General building code',
  residential_code: 'Residential code',
  commercial_code: 'Commercial code',
  electrical_code: 'Electrical',
  plumbing_code: 'Plumbing',
  mechanical_code: 'Heating and ventilation',
}

export const checkLabel = (key: string) =>
  labels[key] ?? key.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase())

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? '' : 's'}`
}

/**
 * What the analysis did and did not check. A check that could not run is shown
 * as such, so an empty findings list is never mistaken for a clean result.
 */
export function AnalysisCoverage({ coverage }: { coverage?: Record<string, CheckCoverage> }) {
  const entries = Object.entries(coverage ?? {})
  if (entries.length === 0) return null

  const assessed = entries.filter(([, c]) => c.status === 'assessed').length

  return (
    <Card className="border-2">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <CircleDashed className="h-4 w-4 text-muted-foreground" />
          <CardTitle className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            What was checked
          </CardTitle>
          <span className="text-xs text-muted-foreground">
            {assessed} of {entries.length} checks assessed
          </span>
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        <ul className="divide-y rounded-md border">
          {entries.map(([key, c]) => {
            const discarded = c.discarded ?? []
            const open = c.not_assessed ?? []
            return (
              <li key={key} className="px-4 py-3">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  {c.status === 'assessed' ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-success" />
                  ) : c.status === 'failed' ? (
                    <XCircle className="h-4 w-4 shrink-0 text-destructive" />
                  ) : (
                    <CircleSlash className="h-4 w-4 shrink-0 text-chart-5" />
                  )}
                  <span className="text-sm font-semibold">{checkLabel(key)}</span>
                  <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
                    {c.status === 'assessed' ? 'Assessed' : c.status === 'failed' ? 'Did not complete' : 'Not assessed'}
                  </Badge>
                  {c.method && (
                    <Badge variant="secondary" className="h-4 px-1.5 text-[10px]">
                      {c.method === 'rules'
                        ? 'Rule checks'
                        : c.method === 'rules_and_model'
                          ? 'Rules + model, citations verified'
                          : 'Model, citations verified'}
                    </Badge>
                  )}
                  <div className="flex-1" />
                  {c.status === 'assessed' && (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {plural(c.findings ?? 0, 'finding')}
                    </span>
                  )}
                </div>

                {c.status !== 'assessed' && c.reason && (
                  <p className="mt-1.5 pl-6 text-xs leading-relaxed text-muted-foreground">
                    {c.reason}
                    {c.action === 'add_regulation' && (
                      <>
                        {' '}
                        <Link href="/knowledge-base" className="font-semibold text-primary underline underline-offset-2">
                          Open the knowledge base
                        </Link>
                      </>
                    )}
                  </p>
                )}

                {c.status === 'assessed' && (
                  <p className="mt-1.5 pl-6 text-xs leading-relaxed text-muted-foreground">
                    {[
                      c.facts_read != null && `${plural(c.facts_read, 'fact')} read from the drawings`,
                      c.files_read != null && `${plural(c.files_read, 'drawing file')} read`,
                      c.regulations_used != null && `${plural(c.regulations_used, 'regulation excerpt')}`,
                      c.sources?.length && `from ${c.sources.join('; ')}`,
                      c.model &&
                        `model: ${c.model}${c.provider === 'ollama' ? ' (local)' : c.effort ? `, ${c.effort} effort` : ''}`,
                      usageLabel(c.usage),
                      c.method === 'rules_and_model' &&
                        `${c.rule_findings ?? 0} from rules, ${c.model_findings ?? 0} from the model`,
                      c.rulebooks?.length &&
                        `rulebook ${c.rulebooks.map(b => `${b.regulation} v${b.version}`).join(', ')}`,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                    {c.truncated && ' · The answer was cut short, so some items may be missing.'}
                  </p>
                )}

                {c.status === 'assessed' && c.model_pass?.reason && (
                  <p className="mt-1.5 pl-6 text-xs leading-relaxed text-muted-foreground">
                    <span className="font-semibold text-foreground">Model review did not run.</span>{' '}
                    {c.model_pass.reason}
                    {c.model_pass.action === 'add_regulation' && (
                      <>
                        {' '}
                        <Link href="/knowledge-base" className="font-semibold text-primary underline underline-offset-2">
                          Open the knowledge base
                        </Link>
                      </>
                    )}
                  </p>
                )}

                {(open.length > 0 || discarded.length > 0) && (
                  <details className="mt-2 pl-6 text-xs">
                    <summary className="cursor-pointer select-none font-medium text-foreground/80">
                      {[
                        open.length > 0 && `${plural(open.length, 'requirement')} could not be judged`,
                        discarded.length > 0 && `${plural(discarded.length, 'unverified finding')} left out`,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </summary>
                    {open.length > 0 && (
                      <ul className="mt-2 space-y-1.5">
                        {open.map((item, i) => (
                          <li key={i} className="leading-relaxed">
                            <span className="font-medium">{item.topic}</span>
                            {item.reason && <span className="text-muted-foreground"> — {item.reason}</span>}
                          </li>
                        ))}
                      </ul>
                    )}
                    {discarded.length > 0 && (
                      <>
                        <p className="mt-3 text-muted-foreground">
                          Left out because the cited regulation text or drawing fact could not be confirmed:
                        </p>
                        <ul className="mt-1.5 space-y-1.5">
                          {discarded.map((item, i) => (
                            <li key={i} className="leading-relaxed">
                              <span className="font-medium">{item.title}</span>
                              <span className="text-muted-foreground"> — {item.reason}</span>
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                  </details>
                )}
              </li>
            )
          })}
        </ul>
      </CardContent>
    </Card>
  )
}

interface Citation {
  source: string
  quote: string
  regulation_id?: string
}
interface Fact {
  id: string
  text: string
  file: string
  layer?: string | null
}

/** Under a finding: the regulation words it relies on and the drawing facts it rests on. */
export interface FindingRuleRef {
  id: string
  version: number
  rulebook: string
  rulebook_version: string
  basis: 'regulation' | 'practice'
  citation?: { clause: string; quote: string; verified?: boolean; source?: string } | null
}

/** Which rule of the library produced a finding, in which version, and what it rests on. */
export function FindingRule({ metadata }: { metadata?: any }) {
  const rule: FindingRuleRef | undefined = metadata?.rule
  if (!rule?.id) return null
  return (
    <div className="mt-1 rounded-md border bg-muted/40 p-3 text-xs">
      <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
        <BookMarked className="h-3.5 w-3.5 shrink-0 text-primary" />
        <Link href={`/rules#${rule.id}`} className="font-semibold text-foreground underline-offset-2 hover:underline">
          Rule {rule.id}
        </Link>
        <span>
          version {rule.version} · rulebook {rule.rulebook_version}
        </span>
        <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
          {rule.basis === 'regulation' ? 'Based on the regulation' : 'House rule'}
        </Badge>
      </p>
      {rule.citation ? (
        <div className="mt-2">
          <blockquote className="border-l-2 border-primary/50 pl-2 italic leading-relaxed">
            “{rule.citation.quote}”
          </blockquote>
          <p className="mt-1 break-words text-[11px] text-muted-foreground">
            {rule.citation.clause}
            {rule.citation.verified
              ? ` · found in ${rule.citation.source ?? 'your knowledge base'}`
              : ' · not found in your knowledge base, so check it against your copy of the regulation'}
          </p>
        </div>
      ) : (
        <p className="mt-1 text-[11px] text-muted-foreground">
          A rule of good practice, not a clause of the regulation. Treat it as a prompt to check.
        </p>
      )}
    </div>
  )
}

export function FindingEvidence({ metadata }: { metadata?: any }) {
  const citation: Citation | undefined = metadata?.citation
  const facts: Fact[] = Array.isArray(metadata?.facts) ? metadata.facts : []
  if (!citation && facts.length === 0) return null
  const numbers = metadata?.numeric_check as
    | { kind: string; limit_m: number; measured_m: number; result: string }
    | null
    | undefined

  return (
    <div className="mt-1 grid gap-2 rounded-md border bg-muted/40 p-3 text-xs sm:grid-cols-2">
      <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground sm:col-span-2">
        {numbers ? (
          <>
            <Ruler className="h-3.5 w-3.5 shrink-0 text-primary" />
            <span>
              <span className="font-semibold text-foreground">Numbers checked:</span> {numbers.measured_m} m on the
              drawing against a {numbers.kind} of {numbers.limit_m} m.
            </span>
          </>
        ) : (
          <span>
            <span className="font-semibold text-foreground">Citation checked.</span> The drawing fact and the quoted
            words are confirmed; the comparison between them is the model&apos;s and needs your review.
          </span>
        )}
      </p>
      {facts.length > 0 && (
        <div>
          <p className="mb-1 font-semibold uppercase tracking-wide text-muted-foreground">On the drawing</p>
          <ul className="space-y-1">
            {facts.map(f => (
              <li key={f.id} className="leading-relaxed">
                <span className="font-medium">{f.text}</span>
                <span className="block break-words text-[11px] text-muted-foreground">
                  {f.file}
                  {f.layer ? ` · layer ${f.layer}` : ''}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {citation && (
        <div>
          <p className="mb-1 font-semibold uppercase tracking-wide text-muted-foreground">Regulation</p>
          <blockquote className="border-l-2 border-primary/50 pl-2 italic leading-relaxed">
            “{citation.quote}”
          </blockquote>
          <p className="mt-1 break-words text-[11px] text-muted-foreground">{citation.source}</p>
        </div>
      )}
    </div>
  )
}
