'use client'

import { useEffect, useState } from 'react'
import { BookMarked, CheckCircle2, CircleSlash } from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { DashboardNav } from '@/components/dashboard-nav'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'

interface Rule {
  id: string
  version: number
  check: string
  title: string
  severity: 'critical' | 'warning' | 'info'
  basis: 'regulation' | 'practice'
  status: 'active' | 'retired'
  description: string
  recommendation: string
  params: Record<string, unknown>
  citation: { clause: string; quote: string; verified?: boolean; source?: string } | null
}

interface Rulebook {
  id: string
  title: string
  jurisdiction: string
  regulation: string
  version: string
  released: string
  changelog: { version: string; date: string; changes: string[] }[]
  rules: Rule[]
}

const SEVERITY_STYLE: Record<Rule['severity'], string> = {
  critical: 'bg-destructive/10 text-destructive',
  warning: 'bg-warning/10 text-warning',
  info: 'bg-info/10 text-info',
}

/** Template placeholders such as {tag} read better as plain words in a catalogue. */
const plain = (text: string) => text.replace(/\{(\w+)\}/g, (_, name) => `[${name.replace(/_/g, ' ')}]`)

function RuleRow({ rule }: { rule: Rule }) {
  const params = Object.entries(rule.params ?? {})
  return (
    <li id={rule.id} className="scroll-mt-24 border-t px-6 py-4 first:border-t-0 target:bg-primary/5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs font-semibold">{rule.id}</span>
        <Badge variant="outline" className="h-5 px-1.5 text-[10px]">
          version {rule.version}
        </Badge>
        <span className={`rounded-[3px] px-1.5 py-0.5 text-[10px] font-semibold uppercase ${SEVERITY_STYLE[rule.severity]}`}>
          {rule.severity}
        </span>
        <Badge variant="secondary" className="h-5 px-1.5 text-[10px]">
          {rule.basis === 'regulation' ? 'Based on the regulation' : 'House rule'}
        </Badge>
        {rule.status === 'retired' && (
          <Badge variant="outline" className="h-5 px-1.5 text-[10px]">
            Retired
          </Badge>
        )}
      </div>
      <p className="mt-2 text-sm font-semibold">{plain(rule.title)}</p>
      <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{plain(rule.description)}</p>

      {rule.citation ? (
        <div className="mt-3 text-xs">
          <blockquote className="border-l-2 border-primary/50 pl-2 italic leading-relaxed">“{rule.citation.quote}”</blockquote>
          <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
            {rule.citation.verified ? (
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" />
            ) : (
              <CircleSlash className="h-3.5 w-3.5 shrink-0" />
            )}
            <span>
              {rule.citation.clause}
              {rule.citation.verified
                ? ` · found in ${rule.citation.source ?? 'your knowledge base'}`
                : ' · not found in your knowledge base'}
            </span>
          </p>
        </div>
      ) : (
        <p className="mt-2 text-[11px] text-muted-foreground">
          A rule of good practice, not a clause of the regulation. It can raise a warning at most.
        </p>
      )}

      {params.length > 0 && (
        <p className="mt-2 text-[11px] text-muted-foreground">
          <span className="font-semibold text-foreground">Thresholds:</span>{' '}
          {params.map(([key, value]) => `${key.replace(/_/g, ' ')} ${JSON.stringify(value)}`).join(' · ')}
        </p>
      )}
    </li>
  )
}

export default function RulesPage() {
  const { accessToken } = useAuth()
  const [books, setBooks] = useState<Rulebook[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!accessToken) return
    apiClient
      .get<Rulebook[]>('/rules', { headers: { Authorization: `Bearer ${accessToken}` } })
      .then(response => setBooks(Array.isArray(response) ? response : []))
      .catch(() => setFailed(true))
      .finally(() => setLoading(false))
  }, [accessToken])

  // Jump to the rule named in the address once the list is on the page
  useEffect(() => {
    if (!loading && window.location.hash) {
      document.getElementById(window.location.hash.slice(1))?.scrollIntoView()
    }
  }, [loading])

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-8 px-4 pb-14 pt-7 sm:px-8 container max-w-5xl">
        <PageHeader
          title="Rule library"
          description="The built-in checks, each with its version and what it rests on. Every finding names the rule and version that produced it."
        />

        {loading ? (
          <Card className="p-6">
            <div className="animate-pulse space-y-3">
              <div className="h-5 w-1/3 rounded bg-muted" />
              <div className="h-4 w-1/2 rounded bg-muted" />
            </div>
          </Card>
        ) : failed ? (
          <Card className="p-8 text-sm text-muted-foreground">The rule library could not be loaded. Try again shortly.</Card>
        ) : (
          books.map(book => {
            const cited = book.rules.filter(r => r.basis === 'regulation').length
            return (
              <Card key={book.id} className="border-2">
                <CardHeader className="border-b">
                  <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                    <BookMarked className="h-4 w-4" />
                    {book.title}
                    <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">
                      version {book.version}
                    </span>
                  </CardTitle>
                  <CardDescription>
                    {book.regulation} · released {book.released} · {book.rules.length} rules, {cited} based on the
                    regulation and {book.rules.length - cited} house rules
                  </CardDescription>
                </CardHeader>
                <CardContent className="p-0">
                  <ul>
                    {book.rules.map(rule => (
                      <RuleRow key={rule.id} rule={rule} />
                    ))}
                  </ul>
                  <div className="border-t px-6 py-4">
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Change history</p>
                    {book.changelog.map(entry => (
                      <div key={entry.version} className="mt-2 text-sm">
                        <p className="font-semibold">
                          Version {entry.version} <span className="font-normal text-muted-foreground">· {entry.date}</span>
                        </p>
                        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm leading-relaxed text-muted-foreground">
                          {entry.changes.map((change, i) => (
                            <li key={i}>{change}</li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )
          })
        )}
      </div>
    </>
  )
}
