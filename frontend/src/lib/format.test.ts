import { describe, expect, it } from 'vitest'
import { dec, gbp, signedGbp } from './format'

describe('format', () => {
  it('formats pounds', () => {
    expect(gbp('1330.55')).toBe('£1,330.55')
    expect(gbp(null)).toBe('–')
  })
  it('signs differences', () => {
    expect(signedGbp('12.5')).toBe('+£12.50')
    expect(signedGbp('-3')).toBe('−£3.00')
  })
  it('trims decimals', () => {
    expect(dec('3.2940')).toBe('3.294')
    expect(dec('35.00')).toBe('35')
  })
})
