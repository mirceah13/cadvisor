// The audit trail in words: what one record says, and what an analysis run was given.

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

const FIELD_NAMES: Record<string, string> = {
  name: 'name',
  description: 'description',
  status: 'status',
  severity: 'severity',
  role: 'role',
  plan: 'plan',
  recommendation: 'recommendation',
  building_use: 'building use',
  occupants_floor: 'people on the floor',
  occupants_building: 'people in the building',
  exits_floor: 'exits on the floor',
  escape_stairs: 'escape stairs',
  escape_doors: 'escape doors',
  building_height_m: 'building height',
  sprinklers: 'sprinklers',
}

function shown(value: unknown): string {
  if (value === null || value === undefined || value === '') return 'nothing'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  const text = typeof value === 'object' ? JSON.stringify(value) : String(value)
  return text.length > 60 ? text.slice(0, 57) + '…' : text
}

/** "role: viewer → reviewer", one line per changed field. */
export function changeLines(changes: unknown): string[] {
  if (!changes || typeof changes !== 'object') return []
  return Object.entries(changes as Record<string, { from?: unknown; to?: unknown }>).map(
    ([field, change]) =>
      `${FIELD_NAMES[field] ?? field.replace(/^declared\./, '').replace(/_/g, ' ')}: ${shown(change?.from)} → ${shown(change?.to)}`
  )
}

/** What the record is about: the thing's name, never an id. */
export function subject(entry: ActivityEntry): string | null {
  const d = entry.details || {}
  const kind = entry.action.split('.')[0]
  if (kind === 'member') return d.member ? `${d.member}${d.role && !d.changes ? ` (${d.role})` : ''}` : null
  if (kind === 'finding') return d.title ?? null
  if (kind === 'regulation') return d.title ?? null
  if (kind === 'analysis' || kind === 'report') return d.submission ?? d.name ?? null
  if (kind === 'auth') return d.organization ?? null
  return d.name ?? null
}

/** The extra facts worth a second line: counts, hashes, what changed. */
export function detailLines(entry: ActivityEntry): string[] {
  const d = entry.details || {}
  const lines = changeLines(d.changes)
  switch (entry.action) {
    case 'file.uploaded':
    case 'file.deleted':
    case 'report.generated':
      if (d.sha256) lines.push(`fingerprint ${String(d.sha256).slice(0, 12)}`)
      break
    case 'submission.deleted':
      lines.push(`${d.files ?? 0} ${d.files === 1 ? 'file' : 'files'} and ${d.analysis_runs ?? 0} analysis ${d.analysis_runs === 1 ? 'run' : 'runs'} kept with it`)
      break
    case 'analysis.completed':
      lines.push(`${d.findings ?? 0} ${d.findings === 1 ? 'finding' : 'findings'}`)
      if (Array.isArray(d.rulebooks) && d.rulebooks.length)
        lines.push('rule books ' + d.rulebooks.map((b: any) => `${b.id} ${b.version}`).join(', '))
      break
    case 'analysis.failed':
      if (d.error) lines.push(String(d.error))
      break
    case 'analysis.run_deleted':
      lines.push(`${d.findings ?? 0} findings removed, ${d.reviewed ?? 0} of them already reviewed`)
      break
    case 'regulation.deleted':
      lines.push(`${d.excerpts ?? 0} excerpts removed`)
      break
  }
  if (d.comment) lines.push(`comment: ${shown(d.comment)}`)
  return lines
}

export function actorName(entry: ActivityEntry): string {
  return entry.actor_name || entry.actor || 'CADVisor'
}

/** Sentences for the "what this run used" list. */
export function runUsed(inputs: RunInputs | null | undefined): string[] {
  if (!inputs) return []
  const lines: string[] = []
  const files = inputs.files || []
  lines.push(
    files.length
      ? `${files.length === 1 ? 'Drawing' : 'Drawings'}: ${files.map((f) => `${f.name} (${f.sha256.slice(0, 12)})`).join(', ')}`
      : 'No drawings'
  )
  const declared = Object.entries(inputs.declared || {}).filter(([, v]) => v !== null && v !== '')
  lines.push(
    declared.length
      ? `Building details: ${declared.map(([k, v]) => `${FIELD_NAMES[k] ?? k.replace(/_/g, ' ')} ${shown(v)}`).join(', ')}`
      : 'No building details were declared'
  )
  if (inputs.rulebooks?.length)
    lines.push(`Rule books: ${inputs.rulebooks.map((b) => `${b.id} version ${b.version}`).join(', ')}`)
  lines.push(
    inputs.regulations?.length
      ? `Regulations: ${inputs.regulations.map((r) => `${r.title} (${r.excerpts} excerpts)`).join(', ')}`
      : 'No regulations in the knowledge base'
  )
  return lines
}
