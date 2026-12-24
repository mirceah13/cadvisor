import { describe, expect, it } from '@jest/globals'
import { actorName, changeLines, detailLines, runUsed, subject, type ActivityEntry } from '@/lib/activity'

const entry = (action: string, details: Record<string, any>, over: Partial<ActivityEntry> = {}): ActivityEntry => ({
  id: '1', at: '2026-12-24T10:00:00+00:00', action, label: action, actor: 'ana@example.com', actor_name: 'Ana',
  resource_type: null, resource_id: null, ip_address: null, details, ...over,
})

describe('changeLines', () => {
  it('shows each changed field as old value, arrow, new value', () => {
    expect(changeLines({ role: { from: 'viewer', to: 'reviewer' }, 'declared.exits_floor': { from: null, to: 2 } }))
      .toEqual(['role: viewer → reviewer', 'exits floor: nothing → 2'])
  })

  it('shortens long text and says yes or no for switches', () => {
    const [line] = changeLines({ description: { from: 'x'.repeat(200), to: true } })
    expect(line.length).toBeLessThan(90)
    expect(line.endsWith('→ yes')).toBe(true)
  })

  it('shows nothing when nothing changed', () => {
    expect(changeLines(undefined)).toEqual([])
    expect(changeLines({})).toEqual([])
  })
})

describe('subject', () => {
  it('names the thing, never an id', () => {
    expect(subject(entry('project.created', { name: 'Bloc A' }))).toBe('Bloc A')
    expect(subject(entry('member.invited', { member: 'dan@example.com', role: 'viewer' }))).toBe('dan@example.com (viewer)')
    expect(subject(entry('finding.reviewed', { title: 'Corridor too narrow', submission_id: 'abc' }))).toBe('Corridor too narrow')
    expect(subject(entry('analysis.completed', { submission: 'Faza DTAC' }))).toBe('Faza DTAC')
    expect(subject(entry('auth.signed_in', {}))).toBeNull()
  })

  it('does not repeat the role when the record is a role change', () => {
    expect(subject(entry('member.role_changed', { member: 'dan@example.com', role: 'viewer', changes: { role: {} } })))
      .toBe('dan@example.com')
  })
})

describe('detailLines', () => {
  it('gives the fingerprint of an uploaded file', () => {
    expect(detailLines(entry('file.uploaded', { name: 'plan.dxf', sha256: 'a'.repeat(64) }))).toEqual(['fingerprint aaaaaaaaaaaa'])
  })

  it('says what a deleted submission kept, with the right plurals', () => {
    expect(detailLines(entry('submission.deleted', { files: 1, analysis_runs: 2 })))
      .toEqual(['1 file and 2 analysis runs kept with it'])
  })

  it('says how many reviewed findings went with a deleted run', () => {
    expect(detailLines(entry('analysis.run_deleted', { findings: 7, reviewed: 3 })))
      .toEqual(['7 findings removed, 3 of them already reviewed'])
  })

  it('shows the change and the comment of a review', () => {
    expect(detailLines(entry('finding.reviewed', { changes: { status: { from: 'pending', to: 'rejected' } }, comment: 'Not on this floor' })))
      .toEqual(['status: pending → rejected', 'comment: Not on this floor'])
  })
})

describe('actorName', () => {
  it('falls back from name to email to the product itself', () => {
    expect(actorName(entry('x', {}))).toBe('Ana')
    expect(actorName(entry('x', {}, { actor_name: null }))).toBe('ana@example.com')
    expect(actorName(entry('x', {}, { actor_name: null, actor: null }))).toBe('CADVisor')
  })
})

describe('runUsed', () => {
  it('lists the drawings by fingerprint, the details, the rule books and the regulations', () => {
    expect(runUsed({
      files: [{ id: '1', name: 'plan.dxf', sha256: 'b'.repeat(64) }],
      declared: { exits_floor: 2, sprinklers: false, building_use: null },
      rulebooks: [{ id: 'p118', version: '1.2.0' }],
      regulations: [{ id: '9', title: 'P 118', excerpts: 1643 }],
      prompt_version: 'abc',
    })).toEqual([
      'Drawing: plan.dxf (bbbbbbbbbbbb)',
      'Building details: exits on the floor 2, sprinklers no',
      'Rule books: p118 version 1.2.0',
      'Regulations: P 118 (1643 excerpts)',
    ])
  })

  it('says so when there was nothing to use', () => {
    expect(runUsed({ files: [], declared: {}, rulebooks: [], regulations: [], prompt_version: 'abc' }))
      .toEqual(['No drawings', 'No building details were declared', 'No regulations in the knowledge base'])
  })

  it('shows nothing for a run made before inputs were recorded', () => {
    expect(runUsed(null)).toEqual([])
  })
})

describe('in Romanian', () => {
  it('says the same things with Romanian words and counts', () => {
    expect(changeLines({ role: { from: 'viewer', to: 'reviewer' }, sprinklers: { from: null, to: true } }, 'ro'))
      .toEqual(['rol: cititor → verificator', 'sprinklere: nimic → da'])
    expect(subject(entry('member.invited', { member: 'dan@example.com', role: 'viewer' }), 'ro')).toBe('dan@example.com (cititor)')
    expect(detailLines(entry('submission.deleted', { files: 1, analysis_runs: 22 }), 'ro'))
      .toEqual(['1 fișier și 22 de rulări păstrate împreună cu ea'])
    expect(runUsed({ files: [], declared: {}, rulebooks: [], regulations: [{ id: '9', title: 'P 118', excerpts: 1643 }], prompt_version: 'abc' }, 'ro'))
      .toEqual(['Nicio planșă', 'Nu au fost declarate date despre clădire', 'Normative: P 118 (1643 de fragmente)'])
  })
})
