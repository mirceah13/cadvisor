import { describe, expect, it } from '@jest/globals'
import { checkLabel, usageLabel } from '@/components/analysis-coverage'

describe('usageLabel', () => {
  it('says how much the model read and wrote, what it cost and how long it took', () => {
    expect(usageLabel({ calls: 1, input_tokens: 12340, output_tokens: 2100, cost_usd: 0.0457, seconds: 37.6 }))
      .toBe('12,340 tokens in, 2,100 out, $0.05, 38 s')
  })

  it('never shows a small cost as free', () => {
    expect(usageLabel({ calls: 1, input_tokens: 900, output_tokens: 40, cost_usd: 0.0004, seconds: 2 }))
      .toBe('900 tokens in, 40 out, under $0.01, 2 s')
  })

  it('leaves the cost out when the price of the model is not known', () => {
    expect(usageLabel({ calls: 1, input_tokens: 900, output_tokens: 40, cost_usd: null, seconds: 2 }))
      .toBe('900 tokens in, 40 out, 2 s')
  })

  it('shows nothing for a check that did not use a model', () => {
    expect(usageLabel(undefined)).toBeNull()
    expect(usageLabel(null)).toBeNull()
    expect(usageLabel({ calls: 0 })).toBeNull()
  })
})

describe('checkLabel', () => {
  it('names the checks the product knows', () => {
    expect(checkLabel('fire_safety')).toBe('Fire safety')
    expect(checkLabel('mechanical_code')).toBe('Heating and ventilation')
  })

  it('makes a readable name for a check it does not know', () => {
    expect(checkLabel('energy_performance')).toBe('Energy performance')
  })
})
