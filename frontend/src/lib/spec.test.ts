import { describe, expect, it } from 'vitest'
import { defaultSpec, fromSpec, mergeIntake, specSchema, splitColourways, toSpec } from './spec'

describe('spec form', () => {
  it('splits colourways on commas and new lines', () => {
    expect(splitColourways('Ink, Moss\nRust,, ')).toEqual(['Ink', 'Moss', 'Rust'])
  })
  it('rejects a blank form with field messages', () => {
    const r = specSchema.safeParse(defaultSpec('2026-12-11'))
    expect(r.success).toBe(false)
    const paths = r.error!.issues.map((i) => i.path.join('.'))
    expect(paths).toContain('customer_name')
    expect(paths).toContain('fabrics.0.name')
  })
  it('requires a price for Pike-sourced fabric but not customer-supplied', () => {
    const f = defaultSpec('2026-12-11')
    f.customer_name = 'Test (synthetic)'
    f.fabrics = [{ ...f.fabrics[0], name: 'A', colourways: 'Ink', supply: 'pike', price_per_metre: '' }]
    expect(specSchema.safeParse(f).success).toBe(false)
    f.fabrics[0].supply = 'customer'
    expect(specSchema.safeParse(f).success).toBe(true)
    expect(toSpec(f).fabrics[0].price_per_metre).toBeNull()
  })
  it('round-trips through the API shape', () => {
    const f = defaultSpec('2026-12-11')
    f.fabrics = [{ ...f.fabrics[0], name: 'A', colourways: 'Ink, Moss', price_per_metre: '9.80' }]
    const s = toSpec(f)
    expect(s.fabrics[0].colourways).toEqual(['Ink', 'Moss'])
    expect(fromSpec(s).fabrics[0].colourways).toBe('Ink, Moss')
  })
  it('merges an AI draft without inventing missing fields', () => {
    const base = defaultSpec('2026-12-11')
    const m = mergeIntake(base, { books: 60, cover: undefined as any, fabrics: [{ name: 'Alder', usage: 'main', colourways: ['Ink'] } as any] })
    expect(m.books).toBe(60)
    expect(m.cover).toBe(base.cover)
    expect(m.fabrics[0].name).toBe('Alder')
    expect(Number.isNaN(m.fabrics[0].weight_gsm)).toBe(true) // left empty for the designer to fill
  })
})
