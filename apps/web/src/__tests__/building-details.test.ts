import { describe, expect, it } from '@jest/globals'
import { toForm, toPayload } from '@/components/building-details'

const blank = toForm(null)

describe('declared building details', () => {
  it('sends an unanswered question as unknown, never as zero or "no"', () => {
    expect(toPayload(blank)).toEqual({
      building_use: null, occupants_floor: null, occupants_building: null, exits_floor: null,
      escape_stairs: null, escape_doors: null, building_height_m: null, sprinklers: null,
    })
  })

  it('keeps a real zero and a real "no"', () => {
    const sent = toPayload({ ...blank, escape_stairs: '0', sprinklers: 'no' })
    expect(sent.escape_stairs).toBe(0)
    expect(sent.sprinklers).toBe(false)
  })

  it('sends counts as whole numbers and the height as typed', () => {
    const sent = toPayload({ ...blank, occupants_floor: ' 40 ', building_height_m: '12.5', building_use: '  birouri ' })
    expect(sent.occupants_floor).toBe(40)
    expect(sent.building_height_m).toBe(12.5)
    expect(sent.building_use).toBe('birouri')
  })

  it('shows saved details again exactly as they were saved', () => {
    const saved = {
      building_use: 'scoala', occupants_floor: 120, occupants_building: 480, exits_floor: 2,
      escape_stairs: 0, escape_doors: 'U1, U2', building_height_m: 9.6, sprinklers: false,
    }
    expect(toPayload(toForm(saved))).toEqual(saved)
  })

  it('shows what the server left unknown as an empty field', () => {
    expect(toForm({ building_use: 'birouri' }).sprinklers).toBe('')
    expect(toForm({ building_use: 'birouri' }).occupants_floor).toBe('')
  })
})
