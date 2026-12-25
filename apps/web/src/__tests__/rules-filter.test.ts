import { expect, test } from '@jest/globals'
import { bookOf, matches, sections, type Filters, type Rule, type Rulebook } from '@/app/rules/filter'

const rule = (id: string, extra: Partial<Rule> = {}): Rule => ({
  id, version: 1, check: 'accessibility', title: `Rule ${id}`, severity: 'warning', basis: 'regulation', status: 'active',
  description: '', recommendation: '', params: {}, citation: null, ...extra,
})

const book: Rulebook = {
  id: 'ro-access', title: 'Accessibility', jurisdiction: 'RO', regulation: 'NP 051-2012', version: '1.0.0', released: '2026-12-25',
  changelog: [],
  topics: [
    { id: 'doors', title: 'Uși', rules: ['RO-ACC-100', 'RO-ACC-101'] },
    { id: 'ramps', title: 'Rampe', rules: ['RO-ACC-141'] },
  ],
  rules: [
    rule('RO-ACC-100', { title: 'Uși mai înguste de {limit} m', citation: { clause: 'V.4.1. (1)', quote: 'Deschiderea liberă a ușii' } }),
    rule('RO-ACC-101', { title: 'Uși mai joase', severity: 'info' }),
    rule('RO-ACC-141', { title: 'Rampă prea abruptă', severity: 'critical' }),
    rule('RO-ACC-900', { title: 'O regulă nouă', basis: 'practice' }),
  ],
}
const none: Filters = { words: '', severity: null, basis: null }
const ids = (filters = none) => sections(book, filters, 'Other').map(s => [s.id, s.rules.map(r => r.id)])

test('rules are listed under the subjects of their book, and an unplaced rule comes last', () => {
  expect(ids()).toEqual([
    ['doors', ['RO-ACC-100', 'RO-ACC-101']],
    ['ramps', ['RO-ACC-141']],
    ['other', ['RO-ACC-900']],
  ])
})

test('words are found without diacritics, in the number, the title, the clause and the quote', () => {
  expect(ids({ ...none, words: 'usi inguste' })).toEqual([['doors', ['RO-ACC-100']]])
  expect(ids({ ...none, words: 'v.4.1' })).toEqual([['doors', ['RO-ACC-100']]])
  expect(ids({ ...none, words: 'DESCHIDEREA libera' })).toEqual([['doors', ['RO-ACC-100']]])
  expect(ids({ ...none, words: 'acc-141' })).toEqual([['ramps', ['RO-ACC-141']]])
  expect(ids({ ...none, words: 'nothing like this' })).toEqual([])
})

test('severity and basis narrow the list, and a subject left empty is not shown', () => {
  expect(ids({ ...none, severity: 'critical' })).toEqual([['ramps', ['RO-ACC-141']]])
  expect(ids({ ...none, basis: 'practice' })).toEqual([['other', ['RO-ACC-900']]])
  expect(matches(book.rules[1], { words: 'usi', severity: 'warning', basis: null })).toBe(false)
})

test('a link to a rule finds its rulebook', () => {
  expect(bookOf([{ ...book, id: 'fire', rules: [] }, book], 'RO-ACC-141')?.id).toBe('ro-access')
  expect(bookOf([book], 'RO-FIRE-001')).toBeUndefined()
})
