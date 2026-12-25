'use client'

import { useEffect, useMemo, useState } from 'react'
import { BookMarked, Check, CheckCircle2, ChevronDown, CircleSlash, History, Link2, Search, X } from 'lucide-react'
import { PageHeader } from '@/components/page-header'
import { DashboardNav } from '@/components/dashboard-nav'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/hooks/use-auth'
import { apiClient } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { bookOf, sections, type Filters, type Rule, type Rulebook } from './filter'
import { messages } from './messages'

const SEVERITY_STYLE: Record<Rule['severity'], string> = {
  critical: 'bg-destructive/10 text-destructive',
  warning: 'bg-warning/10 text-warning',
  info: 'bg-info/10 text-info',
}

/** Template placeholders such as {tag} read better as plain words, in the reader's language. */
const plain = (text: string, names: Record<string, string>) =>
  text.replace(/\{(\w+)\}/g, (_, name) => {
    const label = names[name] ?? name.replace(/_/g, ' ')
    // A value that continues the sentence (", and …") keeps its space before the bracket
    return `${/^[\s,]/.test(label) ? ' ' : ''}[${label.replace(/^[\s,]+/, '')}]`
  })

const SEVERITY_DOT: Record<Rule['severity'], string> = {
  critical: 'bg-destructive',
  warning: 'bg-warning',
  info: 'bg-info',
}

const SEVERITIES: Rule['severity'][] = ['critical', 'warning', 'info']

/** A rule's limits in words: "minimum width 0,8 m · in a dwelling 1 m". */
function useThresholds() {
  const m = useMessages(messages)
  const fmt = useFormat()
  return (rule: Rule) =>
    Object.entries(rule.params ?? {}).map(([key, value]) => {
      const shown = Array.isArray(value)
        ? value
            .map((step: any) =>
              !Array.isArray(step)
                ? String(step)
                : key === 'flow_widths_m'
                  ? m.flowStep(fmt.number(Number(step[0])), step[1])
                  : m.floorsStep(step[0], step[1]),
            )
            .join(', ')
        : value && typeof value === 'object'
          ? Object.entries(value as Record<string, number[]>)
              .map(([level, pair]) =>
                m.levelStep(level, fmt.number(pair[0]), fmt.number(pair[1]), key === 'limits_m2' ? 'm²' : 'm'),
              )
              .join(', ')
          : typeof value === 'number'
            ? fmt.number(value)
            : String(value)
      return (m.params[key] ?? `${key.replace(/_/g, ' ')} {v}`).replace('{v}', shown)
    })
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`inline-flex h-8 items-center gap-1.5 rounded-[4px] border-2 px-2.5 text-xs font-semibold transition-colors ${
        on ? 'border-primary bg-primary/10 text-foreground' : 'border-border bg-background text-muted-foreground hover:text-foreground'
      }`}
    >
      {children}
    </button>
  )
}

function RuleRow({ rule, open, onToggle }: { rule: Rule; open: boolean; onToggle: () => void }) {
  const m = useMessages(messages)
  const c = useMessages(common)
  const thresholds = useThresholds()(rule)
  const [copied, setCopied] = useState(false)
  const copy = () => {
    const link = `${window.location.origin}${window.location.pathname}#${rule.id}`
    navigator.clipboard?.writeText(link).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    })
  }
  return (
    <li id={rule.id} className={`scroll-mt-28 border-t first:border-t-0 ${open ? 'bg-muted/40' : ''}`}>
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className="grid w-full grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1 px-4 py-3 text-left hover:bg-muted/50 sm:grid-cols-[7.5rem_1fr_auto_auto] sm:px-5"
      >
        <span className="flex items-center gap-2 font-mono text-xs font-semibold">
          <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${SEVERITY_DOT[rule.severity]}`} title={label(c.severity, rule.severity)} />
          {rule.id}
        </span>
        <span className="col-span-2 row-start-2 text-sm font-semibold sm:col-span-1 sm:row-start-auto">
          {plain(rule.title, m.values)}
          {rule.status === 'retired' && (
            <span className="ml-2 rounded-[3px] border px-1.5 py-0.5 text-[10px] font-semibold uppercase text-muted-foreground">{m.retired}</span>
          )}
        </span>
        <span className="hidden max-w-[16rem] truncate text-right text-xs text-muted-foreground sm:block">
          {rule.citation ? rule.citation.clause : m.houseRule}
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-muted-foreground transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div className="grid gap-4 px-4 pb-5 pt-1 sm:px-5 sm:pl-[calc(7.5rem+2rem)]">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-[3px] px-1.5 py-0.5 text-[10px] font-semibold uppercase ${SEVERITY_STYLE[rule.severity]}`}>
              {label(c.severity, rule.severity)}
            </span>
            <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-[10px] font-semibold uppercase text-muted-foreground">
              {rule.basis === 'regulation' ? m.basedOnRegulation : m.houseRule}
            </span>
            <span className="rounded-[3px] border px-1.5 py-0.5 text-[10px] font-semibold uppercase text-muted-foreground">
              {m.version(rule.version)}
            </span>
            <button
              type="button"
              onClick={copy}
              title={m.copyLink}
              aria-label={m.copyLink}
              className="ml-auto inline-flex items-center gap-1 text-[11px] font-semibold text-muted-foreground hover:text-foreground"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-success" /> : <Link2 className="h-3.5 w-3.5" />}
              {copied ? m.copied : rule.id}
            </button>
          </div>

          <section>
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{m.whatItReports}</h4>
            <p className="mt-1 text-sm leading-relaxed">{plain(rule.description, m.values)}</p>
          </section>

          <section>
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{m.restsOn}</h4>
            {rule.citation ? (
              <>
                <blockquote className="mt-1 border-l-4 border-primary/50 pl-3 text-sm italic leading-relaxed">
                  {m.quote(rule.citation.quote)}
                </blockquote>
                <p className="mt-1.5 flex items-start gap-1.5 text-xs text-muted-foreground">
                  {rule.citation.verified ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" />
                  ) : (
                    <CircleSlash className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  )}
                  <span>
                    {rule.citation.verified
                      ? m.citationFound(rule.citation.clause, rule.citation.source)
                      : m.citationMissing(rule.citation.clause)}
                  </span>
                </p>
              </>
            ) : (
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{m.practiceNote}</p>
            )}
          </section>

          {thresholds.length > 0 && (
            <section>
              <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{m.thresholds.replace(/:$/, '')}</h4>
              <ul className="mt-1.5 flex flex-wrap gap-1.5">
                {thresholds.map(text => (
                  <li key={text} className="rounded-[3px] bg-muted px-2 py-1 text-xs">
                    {text}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{m.recommendation}</h4>
            <p className="mt-1 text-sm leading-relaxed">{plain(rule.recommendation, m.values)}</p>
          </section>
        </div>
      )}
    </li>
  )
}

export default function RulesPage() {
  const { accessToken } = useAuth()
  const [books, setBooks] = useState<Rulebook[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [bookId, setBookId] = useState<string | null>(null)
  const [filters, setFilters] = useState<Filters>({ words: '', severity: null, basis: null })
  const [open, setOpen] = useState<Set<string>>(new Set())
  const m = useMessages(messages)
  const c = useMessages(common)
  const fmt = useFormat()
  // Release dates arrive as 2026-12-24; anything else is shown as it came
  const day = (value: string) => (Number.isNaN(new Date(value).getTime()) ? value : fmt.date(value))

  useEffect(() => {
    if (!accessToken) return
    apiClient
      .get<Rulebook[]>('/rules', { headers: { Authorization: `Bearer ${accessToken}` } })
      .then(response => setBooks(Array.isArray(response) ? response : []))
      .catch(() => setFailed(true))
      .finally(() => setLoading(false))
  }, [accessToken])

  // A link such as /rules#RO-ACC-100 opens that rule in its rulebook
  useEffect(() => {
    if (loading || !books.length) return
    const show = () => {
      const id = decodeURIComponent(window.location.hash.slice(1))
      const holder = id ? bookOf(books, id) : undefined
      if (!holder) return
      setBookId(holder.id)
      setFilters({ words: '', severity: null, basis: null })
      setOpen(previous => new Set(previous).add(id))
      setTimeout(() => document.getElementById(id)?.scrollIntoView({ block: 'start' }), 50)
    }
    show()
    window.addEventListener('hashchange', show)
    return () => window.removeEventListener('hashchange', show)
  }, [loading, books])

  const book = books.find(b => b.id === bookId) ?? books[0]
  const shown = useMemo(() => (book ? sections(book, filters, m.otherSubject) : []), [book, filters, m.otherSubject])
  const shownIds = shown.flatMap(section => section.rules.map(rule => rule.id))
  const allOpen = shownIds.length > 0 && shownIds.every(id => open.has(id))
  const filtered = Boolean(filters.words.trim() || filters.severity || filters.basis)
  const toggle = (id: string) =>
    setOpen(previous => {
      const next = new Set(previous)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })

  return (
    <>
      <DashboardNav />
      <div className="assemble flex-1 space-y-6 px-4 pb-14 pt-7 sm:px-8 container max-w-6xl">
        <PageHeader title={m.title} description={m.description} />

        {loading ? (
          <Card className="p-6">
            <div className="animate-pulse space-y-3">
              <div className="h-5 w-1/3 rounded bg-muted" />
              <div className="h-4 w-1/2 rounded bg-muted" />
            </div>
          </Card>
        ) : failed || !book ? (
          <Card className="p-8 text-sm text-muted-foreground">{m.loadFailed}</Card>
        ) : (
          <>
            {/* The rulebooks: pick one */}
            <div role="tablist" className="grid gap-3 sm:grid-cols-2">
              {books.map(b => {
                const cited = b.rules.filter(r => r.citation)
                const found = cited.filter(r => r.citation?.verified).length
                const selected = b.id === book.id
                return (
                  <button
                    key={b.id}
                    role="tab"
                    type="button"
                    aria-selected={selected}
                    onClick={() => setBookId(b.id)}
                    className={`rounded-[6px] border-2 p-4 text-left transition-colors ${
                      selected ? 'border-primary bg-card shadow-sm' : 'border-border bg-card/60 hover:border-primary/50'
                    }`}
                  >
                    <span className="flex flex-wrap items-center gap-2 text-base font-semibold">
                      <BookMarked className={`h-4 w-4 ${selected ? 'text-primary' : 'text-muted-foreground'}`} />
                      {b.title}
                      <span className="rounded-[3px] bg-muted px-1.5 py-0.5 text-xs font-semibold tabular-nums">{m.version(b.version)}</span>
                    </span>
                    <span className="mt-1 block text-xs text-muted-foreground">
                      {b.regulation} · {m.released(day(b.released))} · {m.bookRules(b.rules.length)}
                      {b.rules.length > cited.length && ` · ${m.houseRules(b.rules.length - cited.length)}`}
                    </span>
                    {cited.length > 0 && (
                      <span className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
                        {found === cited.length ? (
                          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" />
                        ) : (
                          <CircleSlash className="h-3.5 w-3.5 shrink-0" />
                        )}
                        {m.clausesFound(found, cited.length)}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>

            {/* Find a rule */}
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  type="search"
                  value={filters.words}
                  onChange={event => setFilters({ ...filters, words: event.target.value })}
                  placeholder={m.search}
                  aria-label={m.search}
                  className="pl-9"
                />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Chip on={!filters.severity} onClick={() => setFilters({ ...filters, severity: null })}>
                  {m.all}
                </Chip>
                {SEVERITIES.map(severity => (
                  <Chip
                    key={severity}
                    on={filters.severity === severity}
                    onClick={() => setFilters({ ...filters, severity: filters.severity === severity ? null : severity })}
                  >
                    <span className={`h-2 w-2 rounded-full ${SEVERITY_DOT[severity]}`} />
                    {label(c.severity, severity)}
                    <span className="tabular-nums text-muted-foreground">{book.rules.filter(r => r.severity === severity).length}</span>
                  </Chip>
                ))}
                <span className="mx-1 hidden h-5 w-px bg-border sm:block" />
                {(['regulation', 'practice'] as const).map(basis => (
                  <Chip
                    key={basis}
                    on={filters.basis === basis}
                    onClick={() => setFilters({ ...filters, basis: filters.basis === basis ? null : basis })}
                  >
                    {basis === 'regulation' ? m.basedOnRegulation : m.houseRule}
                    <span className="tabular-nums text-muted-foreground">{book.rules.filter(r => r.basis === basis).length}</span>
                  </Chip>
                ))}
                <span className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
                  <span className="tabular-nums">{m.shown(shownIds.length, book.rules.length)}</span>
                  {filtered && (
                    <button
                      type="button"
                      onClick={() => setFilters({ words: '', severity: null, basis: null })}
                      className="inline-flex items-center gap-1 font-semibold hover:text-foreground"
                    >
                      <X className="h-3.5 w-3.5" />
                      {m.clear}
                    </button>
                  )}
                  {shownIds.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setOpen(allOpen ? new Set() : new Set(shownIds))}
                      className="font-semibold hover:text-foreground"
                    >
                      {allOpen ? m.collapseAll : m.expandAll}
                    </button>
                  )}
                </span>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-[13rem_1fr]">
              {/* Contents */}
              <nav aria-label={m.subjects} className="hidden self-start lg:sticky lg:top-24 lg:block">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{m.subjects}</p>
                <ul className="mt-2 space-y-0.5 border-l-2">
                  {shown.map(section => (
                    <li key={section.id}>
                      <a
                        href={`#topic-${section.id}`}
                        className="-ml-0.5 flex items-baseline justify-between gap-2 border-l-2 border-transparent py-1 pl-3 text-sm text-muted-foreground hover:border-primary hover:text-foreground"
                      >
                        <span>{section.title}</span>
                        <span className="text-xs tabular-nums">{section.rules.length}</span>
                      </a>
                    </li>
                  ))}
                  <li>
                    <a
                      href="#history"
                      className="-ml-0.5 mt-2 flex items-center gap-1.5 border-l-2 border-transparent py-1 pl-3 text-sm text-muted-foreground hover:border-primary hover:text-foreground"
                    >
                      <History className="h-3.5 w-3.5" />
                      {m.changeHistory}
                    </a>
                  </li>
                </ul>
              </nav>

              <div className="min-w-0 space-y-6">
                {shown.length === 0 && <Card className="p-8 text-sm text-muted-foreground">{m.noMatch}</Card>}

                {shown.map(section => (
                  <section key={section.id} id={`topic-${section.id}`} className="scroll-mt-24">
                    <h3 className="mb-2 flex items-baseline gap-2 text-sm font-semibold uppercase tracking-wide">
                      {section.title}
                      <span className="text-xs font-normal tabular-nums text-muted-foreground">{section.rules.length}</span>
                    </h3>
                    <Card className="overflow-hidden border-2">
                      <ul>
                        {section.rules.map(rule => (
                          <RuleRow key={rule.id} rule={rule} open={open.has(rule.id)} onToggle={() => toggle(rule.id)} />
                        ))}
                      </ul>
                    </Card>
                  </section>
                ))}

                <section id="history" className="scroll-mt-24">
                  <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide">{m.changeHistory}</h3>
                  <Card className="divide-y border-2">
                    {book.changelog.map((entry, index) => (
                      <details key={entry.version} open={index === 0} className="group px-5 py-3">
                        <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-semibold">
                          <ChevronDown className="h-4 w-4 text-muted-foreground transition-transform group-open:rotate-180" />
                          {m.versionHeading(entry.version)}
                          <span className="font-normal text-muted-foreground">· {day(entry.date)}</span>
                        </summary>
                        <ul className="mt-2 list-disc space-y-1 pl-10 text-sm leading-relaxed text-muted-foreground">
                          {entry.changes.map((change, i) => (
                            <li key={i}>{change}</li>
                          ))}
                        </ul>
                      </details>
                    ))}
                  </Card>
                </section>
              </div>
            </div>
          </>
        )}
      </div>
    </>
  )
}
