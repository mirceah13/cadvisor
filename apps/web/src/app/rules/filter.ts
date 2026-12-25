/** Finding rules on the Rules page: by words, severity and what a rule rests on, kept in the book's subjects. */

export interface Rule {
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

export interface Topic {
  id: string
  title: string
  rules: string[]
}

export interface Rulebook {
  id: string
  title: string
  jurisdiction: string
  regulation: string
  version: string
  released: string
  changelog: { version: string; date: string; changes: string[] }[]
  topics?: Topic[]
  rules: Rule[]
}

export interface Filters {
  words: string
  severity: Rule['severity'] | null
  basis: Rule['basis'] | null
}

/** Lower case and without diacritics, so "usi" finds "uși". */
export const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

export function matches(rule: Rule, filters: Filters): boolean {
  if (filters.severity && rule.severity !== filters.severity) return false
  if (filters.basis && rule.basis !== filters.basis) return false
  const words = fold(filters.words).split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const text = fold(
    [rule.id, rule.title, rule.description, rule.recommendation, rule.citation?.clause, rule.citation?.quote]
      .filter(Boolean)
      .join(' '),
  )
  return words.every(word => text.includes(word))
}

/**
 * The book's rules under its subjects, in the book's order, leaving out rules that do not
 * match and subjects left empty. A rule the book puts under no subject comes last, under `other`.
 */
export function sections(book: Rulebook, filters: Filters, other: string): { id: string; title: string; rules: Rule[] }[] {
  const byId = new Map(book.rules.map(rule => [rule.id, rule]))
  const placed = new Set<string>()
  const out = (book.topics ?? []).map(topic => ({
    id: topic.id,
    title: topic.title,
    rules: topic.rules.flatMap(id => {
      const rule = byId.get(id)
      if (!rule) return []
      placed.add(id)
      return matches(rule, filters) ? [rule] : []
    }),
  }))
  const rest = book.rules.filter(rule => !placed.has(rule.id) && matches(rule, filters))
  if (rest.length) out.push({ id: 'other', title: other, rules: rest })
  return out.filter(section => section.rules.length > 0)
}

/** The book that holds a rule, for a link such as /rules#RO-ACC-100. */
export const bookOf = (books: Rulebook[], ruleId: string) => books.find(book => book.rules.some(rule => rule.id === ruleId))
