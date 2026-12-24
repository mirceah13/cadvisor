import { describe, expect, it } from '@jest/globals'
import { byReason } from '@/components/run-changes'

const finding = (id: string, why: string) => ({
  id, title: id, severity: 'info', source: 'rule' as const, rule: 'R1', drawing: 'plan.dwg', why,
})

describe('byReason', () => {
  it('says one cause once, however many findings it explains, in the order they came', () => {
    const groups = byReason([finding('a', 'plan.dxf was not part of this run.'), finding('b', 'The model varies.'),
                             finding('c', 'plan.dxf was not part of this run.')])
    expect(groups.map((g) => [g.why, g.findings.map((f) => f.id)])).toEqual([
      ['plan.dxf was not part of this run.', ['a', 'c']],
      ['The model varies.', ['b']],
    ])
  })

  it('has nothing to show for no differences', () => {
    expect(byReason([])).toEqual([])
  })
})
