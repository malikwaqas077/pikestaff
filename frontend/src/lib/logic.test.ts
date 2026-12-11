import { describe, expect, it } from 'vitest'
import { buildLogic, parseLogic, toText } from './logic'

const options = { binding: [{ key: 'ring', label: 'Ring', attrs: {} }], cover: [{ key: 'pvc_coated', label: 'PVC-coated', attrs: {} }] }

describe('condition text (ADM-04)', () => {
  it('reads a simple condition in plain English', () => {
    expect(toText({ '==': [{ var: 'spec.binding' }, 'ring'] }, options)).toBe('Binding is Ring')
  })
  it('reads and / booleans / numbers', () => {
    const t = toText({ and: [{ var: 'spec.eco_build' }, { '>=': [{ var: 'spec.books' }, 200] }] })
    expect(t).toBe('Eco build is on and Number of books is at least 200')
  })
  it('names rates instead of showing raw JSON', () => {
    expect(toText({ '>': [{ var: 'derived.max_gsm' }, { var: 'rates.heavy_fabric_gsm' }] })).toContain('rate “heavy_fabric_gsm”')
  })
  it('treats a missing condition as always', () => {
    expect(toText(true)).toBe('always')
  })
})

describe('builder round trip', () => {
  it('builds JSON Logic a non-programmer can make: if binding is ring', () => {
    const logic = buildLogic({ join: 'and', clauses: [{ variable: 'spec.binding', op: '==', value: 'ring' }] })
    expect(logic).toEqual({ '==': [{ var: 'spec.binding' }, 'ring'] })
    expect(parseLogic(logic)).toEqual({ join: 'and', clauses: [{ variable: 'spec.binding', op: '==', value: 'ring' }] })
  })
  it('parses numbers and multi-clause or', () => {
    const b = { join: 'or' as const, clauses: [{ variable: 'spec.books', op: '>' as const, value: '500' }, { variable: 'spec.mock_up', op: 'true' as const, value: '' }] }
    const logic = buildLogic(b)
    expect(logic).toEqual({ or: [{ '>': [{ var: 'spec.books' }, 500] }, { var: 'spec.mock_up' }] })
    expect(parseLogic(logic)?.clauses).toHaveLength(2)
  })
  it('falls back to JSON for arithmetic', () => {
    expect(parseLogic({ '>': [{ var: 'derived.gsm_ratio' }, { '*': [2, 1] }] })).toBeNull()
  })
})
