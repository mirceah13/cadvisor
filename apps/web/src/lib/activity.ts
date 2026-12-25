// The audit trail in words: what one record says, and what an analysis run was given.

import { pick, type Lang } from '@/lib/i18n/core'
import { messages } from './activity.messages'

export interface ActivityEntry {
  id: string
  at: string
  action: string
  label: string
  actor: string | null
  actor_name: string | null
  resource_type: string | null
  resource_id: string | null
  ip_address: string | null
  details: Record<string, any>
}

export interface ActivityPage {
  entries: ActivityEntry[]
  total: number
  actions: Record<string, string>
}

export interface RunInputs {
  files: { id: string; name: string; sha256: string; size_bytes?: number | null }[]
  declared: Record<string, unknown>
  rulebooks: { id: string; version: string }[]
  regulations: { id: string; title: string; excerpts: number }[]
  prompt_version: string
}

type Words = (typeof messages)[Lang]

function shown(value: unknown, t: Words): string {
  if (value === null || value === undefined || value === '') return t.nothing
  if (typeof value === 'boolean') return value ? t.yes : t.no
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value)
  return text.length > 60 ? text.slice(0, 57) + '…' : text
}

/** "role: viewer → reviewer", one line per changed field. */
export function changeLines(changes: unknown, lang: Lang = 'en'): string[] {
  if (!changes || typeof changes !== 'object') return []
  const t = pick(messages, lang)
  // a role is named in the reader's language; other values are shown as recorded
  const value = (field: string, v: unknown) =>
    field === 'role' && typeof v === 'string' ? t.roles[v] ?? v : shown(v, t)
  return Object.entries(changes as Record<string, { from?: unknown; to?: unknown }>).map(
    ([field, change]) =>
      `${t.fields[field] ?? field.replace(/^declared\./, '').replace(/_/g, ' ')}: ${value(field, change?.from)} → ${value(field, change?.to)}`
  )
}

/** What the record is about: the thing's name, never an id. */
export function subject(entry: ActivityEntry, lang: Lang = 'en'): string | null {
  const d = entry.details || {}
  const t = pick(messages, lang)
  const kind = entry.action.split('.')[0]
  if (kind === 'member') return d.member ? `${d.member}${d.role && !d.changes ? ` (${t.roles[d.role] ?? d.role})` : ''}` : null
  if (kind === 'finding') return d.title ?? null
  if (kind === 'regulation') return d.title ?? null
  if (kind === 'analysis' || kind === 'report') return d.submission ?? d.name ?? null
  if (kind === 'auth') return d.organization ?? null
  return d.name ?? null
}

/** The extra facts worth a second line: counts, hashes, what changed. */
export function detailLines(entry: ActivityEntry, lang: Lang = 'en'): string[] {
  const d = entry.details || {}
  const t = pick(messages, lang)
  const lines = changeLines(d.changes, lang)
  switch (entry.action) {
    case 'file.uploaded':
    case 'file.deleted':
    case 'file.replaced':
    case 'report.generated':
      if (d.sha256) lines.push(t.fingerprint(String(d.sha256).slice(0, 12)))
      break
    case 'submission.deleted':
      lines.push(t.keptWith(d.files ?? 0, d.analysis_runs ?? 0))
      break
    case 'analysis.completed':
      lines.push(t.findings(d.findings ?? 0))
      if (Array.isArray(d.rulebooks) && d.rulebooks.length)
        lines.push(t.ruleBooks(d.rulebooks.map((b: any) => `${b.id} ${b.version}`).join(', ')))
      break
    case 'analysis.failed':
      if (d.error) lines.push(String(d.error))
      break
    case 'analysis.run_deleted':
      lines.push(t.findingsRemoved(d.findings ?? 0, d.reviewed ?? 0))
      break
    case 'regulation.deleted':
      lines.push(t.excerptsRemoved(d.excerpts ?? 0))
      break
  }
  if (d.comment) lines.push(t.comment(shown(d.comment, t)))
  return lines
}

export function actorName(entry: ActivityEntry): string {
  return entry.actor_name || entry.actor || 'CADVisor'
}

/** Sentences for the "what this run used" list. */
export function runUsed(inputs: RunInputs | null | undefined, lang: Lang = 'en'): string[] {
  if (!inputs) return []
  const t = pick(messages, lang)
  const lines: string[] = []
  const files = inputs.files || []
  lines.push(
    files.length
      ? t.drawings(files.length, files.map((f) => `${f.name} (${f.sha256.slice(0, 12)})`).join(', '))
      : t.noDrawings
  )
  const declared = Object.entries(inputs.declared || {}).filter(([, v]) => v !== null && v !== '')
  lines.push(
    declared.length
      ? t.buildingDetails(declared.map(([k, v]) => `${t.fields[k] ?? k.replace(/_/g, ' ')} ${shown(v, t)}`).join(', '))
      : t.noBuildingDetails
  )
  if (inputs.rulebooks?.length)
    lines.push(t.ruleBooksUsed(inputs.rulebooks.map((b) => t.ruleBookVersion(b.id, b.version)).join(', ')))
  lines.push(
    inputs.regulations?.length
      ? t.regulations(inputs.regulations.map((r) => t.regulationExcerpts(r.title, r.excerpts)).join(', '))
      : t.noRegulations
  )
  return lines
}
