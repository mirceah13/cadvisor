'use client'

import Link from 'next/link'
import { BookMarked, CheckCircle2, CircleDashed, CircleSlash, Ruler, XCircle } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { useFormat, useLang, useMessages } from '@/lib/i18n'
import { formatter, pick, type Lang } from '@/lib/i18n/core'
import { label } from '@/lib/i18n/common'
import { messages } from './analysis-coverage.messages'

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
export function usageLabel(usage?: ModelUsage | null, lang: Lang = 'en') {
  if (!usage || usage.input_tokens == null) return null
  const m = pick(messages, lang)
  const fmt = formatter(lang)
  const cost = usage.cost_usd
  return [
    m.usageTokens(fmt.number(usage.input_tokens), fmt.number(usage.output_tokens ?? 0)),
    cost != null && m.usageCost(cost),
    usage.seconds != null && m.usageSeconds(Math.round(usage.seconds)),
  ]
    .filter(Boolean)
    .join(', ')
}

/** The name of a check; one the product does not know is shown as the server names it. */
export const checkLabel = (key: string, lang: Lang = 'en') =>
  pick(messages, lang).checks[key] ?? key.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase())

/**
 * What the analysis did and did not check. A check that could not run is shown
 * as such, so an empty findings list is never mistaken for a clean result.
 */
export function AnalysisCoverage({ coverage }: { coverage?: Record<string, CheckCoverage> }) {
  const m = useMessages(messages)
  const { lang } = useLang()
  const entries = Object.entries(coverage ?? {})
  if (entries.length === 0) return null

  const assessed = entries.filter(([, c]) => c.status === 'assessed').length

  return (
    <Card className="border-2">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <CircleDashed className="h-4 w-4 text-muted-foreground" />
          <CardTitle className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            {m.title}
          </CardTitle>
          <span className="text-xs text-muted-foreground">
            {m.assessedOf(assessed, entries.length)}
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
                  <span className="text-sm font-semibold">{checkLabel(key, lang)}</span>
                  <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
                    {c.status === 'assessed' ? m.statusAssessed : c.status === 'failed' ? m.statusFailed : m.statusNotAssessed}
                  </Badge>
                  {c.method && (
                    <Badge variant="secondary" className="h-4 px-1.5 text-[10px]">
                      {c.method === 'rules'
                        ? m.methodRules
                        : c.method === 'rules_and_model'
                          ? m.methodRulesAndModel
                          : m.methodModel}
                    </Badge>
                  )}
                  <div className="flex-1" />
                  {c.status === 'assessed' && (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {m.findings(c.findings ?? 0)}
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
                          {m.openKnowledgeBase}
                        </Link>
                      </>
                    )}
                  </p>
                )}

                {c.status === 'assessed' && (
                  <p className="mt-1.5 pl-6 text-xs leading-relaxed text-muted-foreground">
                    {[
                      c.facts_read != null && m.factsRead(c.facts_read),
                      c.files_read != null && m.filesRead(c.files_read),
                      c.regulations_used != null && m.excerpts(c.regulations_used),
                      c.sources?.length && m.sourcesFrom(c.sources.join('; ')),
                      c.model && m.model(c.model, c.provider === 'ollama', c.effort),
                      usageLabel(c.usage, lang),
                      c.method === 'rules_and_model' && m.split(c.rule_findings ?? 0, c.model_findings ?? 0),
                      c.rulebooks?.length &&
                        m.rulebooks(c.rulebooks.map(b => `${b.regulation} v${b.version}`).join(', ')),
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                    {c.truncated && ` · ${m.truncated}`}
                  </p>
                )}

                {c.status === 'assessed' && c.model_pass?.reason && (
                  <p className="mt-1.5 pl-6 text-xs leading-relaxed text-muted-foreground">
                    <span className="font-semibold text-foreground">{m.modelDidNotRun}</span>{' '}
                    {c.model_pass.reason}
                    {c.model_pass.action === 'add_regulation' && (
                      <>
                        {' '}
                        <Link href="/knowledge-base" className="font-semibold text-primary underline underline-offset-2">
                          {m.openKnowledgeBase}
                        </Link>
                      </>
                    )}
                  </p>
                )}

                {(open.length > 0 || discarded.length > 0) && (
                  <details className="mt-2 pl-6 text-xs">
                    <summary className="cursor-pointer select-none font-medium text-foreground/80">
                      {[
                        open.length > 0 && m.couldNotBeJudged(open.length),
                        discarded.length > 0 && m.leftOut(discarded.length),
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
                          {m.leftOutWhy}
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
  const m = useMessages(messages)
  const rule: FindingRuleRef | undefined = metadata?.rule
  if (!rule?.id) return null
  return (
    <div className="mt-1 rounded-md border bg-muted/40 p-3 text-xs">
      <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
        <BookMarked className="h-3.5 w-3.5 shrink-0 text-primary" />
        <Link href={`/rules#${rule.id}`} className="font-semibold text-foreground underline-offset-2 hover:underline">
          {m.ruleId(rule.id)}
        </Link>
        <span>{m.ruleVersion(rule.version, rule.rulebook_version)}</span>
        <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
          {rule.basis === 'regulation' ? m.basisRegulation : m.basisPractice}
        </Badge>
      </p>
      {rule.citation ? (
        <div className="mt-2">
          <blockquote className="border-l-2 border-primary/50 pl-2 italic leading-relaxed">
            {m.quoted(rule.citation.quote)}
          </blockquote>
          <p className="mt-1 break-words text-[11px] text-muted-foreground">
            {rule.citation.clause}
            {rule.citation.verified
              ? ` · ${m.foundIn(rule.citation.source)}`
              : ` · ${m.notFoundInKb}`}
          </p>
        </div>
      ) : (
        <p className="mt-1 text-[11px] text-muted-foreground">
          {m.practiceNote}
        </p>
      )}
    </div>
  )
}

export function FindingEvidence({ metadata }: { metadata?: any }) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const citation: Citation | undefined = metadata?.citation
  const facts: Fact[] = Array.isArray(metadata?.facts) ? metadata.facts : []
  if (!citation && facts.length === 0) return null
  const numbers = metadata?.numeric_check as
    | { kind: string; limit_m: number; measured_m: number; result: string }
    | null
    | undefined
  // The server rounds lengths to four decimals; show them all, with the decimal mark of the language
  const metres = (value: number) => fmt.number(value, { maximumFractionDigits: 4, useGrouping: false })

  return (
    <div className="mt-1 grid gap-2 rounded-md border bg-muted/40 p-3 text-xs sm:grid-cols-2">
      <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground sm:col-span-2">
        {numbers ? (
          <>
            <Ruler className="h-3.5 w-3.5 shrink-0 text-primary" />
            <span>
              <span className="font-semibold text-foreground">{m.numbersChecked}</span>{' '}
              {m.numbersCompared(metres(numbers.measured_m), label(m.limitKind, numbers.kind), metres(numbers.limit_m))}
            </span>
          </>
        ) : (
          <span>
            <span className="font-semibold text-foreground">{m.citationChecked}</span> {m.citationCheckedNote}
          </span>
        )}
      </p>
      {facts.length > 0 && (
        <div>
          <p className="mb-1 font-semibold uppercase tracking-wide text-muted-foreground">{m.onTheDrawing}</p>
          <ul className="space-y-1">
            {facts.map(f => (
              <li key={f.id} className="leading-relaxed">
                <span className="font-medium">{f.text}</span>
                <span className="block break-words text-[11px] text-muted-foreground">
                  {f.file}
                  {f.layer ? ` · ${m.layer(f.layer)}` : ''}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {citation && (
        <div>
          <p className="mb-1 font-semibold uppercase tracking-wide text-muted-foreground">{m.regulation}</p>
          <blockquote className="border-l-2 border-primary/50 pl-2 italic leading-relaxed">
            {m.quoted(citation.quote)}
          </blockquote>
          <p className="mt-1 break-words text-[11px] text-muted-foreground">{citation.source}</p>
        </div>
      )}
    </div>
  )
}
