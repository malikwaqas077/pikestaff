// JSON Logic <-> plain English, and the simple condition-builder model used on the rules screen.
import type { Option } from '../api/types'

export type Op = '==' | '!=' | '<' | '<=' | '>' | '>=' | 'in' | 'true' | 'false'
export interface Clause {
  variable: string
  op: Op
  value: string
}
export interface Built {
  join: 'and' | 'or'
  clauses: Clause[]
}

export const OP_LABEL: Record<Op, string> = {
  '==': 'is',
  '!=': 'is not',
  '<': 'is below',
  '<=': 'is at most',
  '>': 'is over',
  '>=': 'is at least',
  in: 'is one of',
  true: 'is on',
  false: 'is off',
}

export const OPTION_FIELDS = ['book_type', 'book_size', 'swatch_size', 'edge_finish', 'cover', 'binding', 'cover_graphics', 'shipping']

export const VARIABLES: { key: string; label: string; kind: 'option' | 'number' | 'bool' | 'text' }[] = [
  { key: 'spec.binding', label: 'Binding', kind: 'option' },
  { key: 'spec.cover', label: 'Cover', kind: 'option' },
  { key: 'spec.book_type', label: 'Book type', kind: 'option' },
  { key: 'spec.book_size', label: 'Book size', kind: 'option' },
  { key: 'spec.swatch_size', label: 'Swatch size', kind: 'option' },
  { key: 'spec.edge_finish', label: 'Edge finish', kind: 'option' },
  { key: 'spec.cover_graphics', label: 'Cover graphics', kind: 'option' },
  { key: 'spec.shipping', label: 'Shipping', kind: 'option' },
  { key: 'spec.eco_build', label: 'Eco build', kind: 'bool' },
  { key: 'spec.swatch_labels', label: 'Swatch labels', kind: 'bool' },
  { key: 'spec.mock_up', label: 'Mock-up', kind: 'bool' },
  { key: 'spec.books', label: 'Number of books', kind: 'number' },
  { key: 'spec.customer_name', label: 'Customer', kind: 'text' },
  { key: 'derived.distinct_swatches', label: 'Distinct swatches', kind: 'number' },
  { key: 'derived.volumes', label: 'Volumes per set', kind: 'number' },
  { key: 'derived.pages_per_book', label: 'Pages per book', kind: 'number' },
  { key: 'derived.max_gsm', label: 'Heaviest fabric (gsm)', kind: 'number' },
  { key: 'derived.gsm_ratio', label: 'Fabric weight ratio', kind: 'number' },
  { key: 'derived.fabric_lines', label: 'Fabric lines', kind: 'number' },
  { key: 'derived.working_days_available', label: 'Working days available', kind: 'number' },
  { key: 'derived.shortfall_days', label: 'Days short of lead time', kind: 'number' },
  { key: 'derived.max_swatches_per_page', label: 'Swatches that fit a page', kind: 'number' },
  { key: 'derived.swatch_w_mm', label: 'Swatch width (mm)', kind: 'number' },
  { key: 'derived.total_weight_kg', label: 'Total weight (kg)', kind: 'number' },
]

const VAR_LABEL: Record<string, string> = Object.fromEntries(VARIABLES.map((v) => [v.key, v.label]))

export function varLabel(v: string): string {
  if (VAR_LABEL[v]) return VAR_LABEL[v]
  const [scope, ...rest] = v.split('.')
  const tail = rest.join(' ').replace(/_/g, ' ')
  if (scope === 'rates') return `rate “${rest.join('.')}”`
  if (scope === 'option') return `${rest[0].replace(/_/g, ' ')} ${rest.slice(1).join(' ').replace(/_/g, ' ')}`.replace(' moq', ' MOQ')
  if (scope === 'flags') return `flag ${tail}`
  return tail
}

function isVar(x: any): x is { var: string } {
  return x && typeof x === 'object' && !Array.isArray(x) && 'var' in x && Object.keys(x).length === 1
}

function varName(x: { var: any }): string {
  return Array.isArray(x.var) ? String(x.var[0]) : String(x.var)
}

export function valueLabel(variable: string, value: any, options?: Record<string, Option[]>): string {
  const field = variable.startsWith('spec.') ? variable.slice(5) : ''
  if (Array.isArray(value)) return value.map((v) => valueLabel(variable, v, options)).join(', ')
  if (options && OPTION_FIELDS.includes(field)) {
    const o = options[field]?.find((x) => x.key === value)
    if (o) return o.label
  }
  if (isVar(value)) return varLabel(varName(value))
  if (typeof value === 'boolean') return value ? 'on' : 'off'
  if (value && typeof value === 'object') return toText(value, options)
  return String(value)
}

export function toText(logic: any, options?: Record<string, Option[]>): string {
  if (logic === true || logic === undefined || logic === null) return 'always'
  if (logic === false) return 'never'
  if (typeof logic !== 'object' || Array.isArray(logic)) return JSON.stringify(logic)
  const [op] = Object.keys(logic)
  const raw = logic[op]
  const args = Array.isArray(raw) ? raw : [raw]
  if (op === 'var') return `${varLabel(varName(logic))} is on`
  if (op === 'and') return args.map((a) => toText(a, options)).join(' and ')
  if (op === 'or') return args.map((a) => toText(a, options)).join(' or ')
  if (op === '!') return isVar(args[0]) ? `${varLabel(varName(args[0]))} is off` : `not (${toText(args[0], options)})`
  if (op in OP_LABEL && args.length === 2 && isVar(args[0])) {
    const v = varName(args[0])
    return `${varLabel(v)} ${OP_LABEL[op as Op]} ${valueLabel(v, args[1], options)}`
  }
  if (['<', '<='].includes(op) && args.length === 3 && isVar(args[1])) {
    return `${varLabel(varName(args[1]))} is between ${valueLabel('', args[0])} and ${valueLabel('', args[2])}`
  }
  const sym: Record<string, string> = { '+': ' + ', '-': ' − ', '*': ' × ', '/': ' ÷ ' }
  if (sym[op]) return args.map((a) => (isVar(a) ? varLabel(varName(a)) : valueLabel('', a, options))).join(sym[op])
  if (op === 'ceil') return `round up (${toText(args[0], options)})`
  return JSON.stringify(logic)
}

function parseValue(variable: string, raw: string, op: Op): any {
  const meta = VARIABLES.find((v) => v.key === variable)
  if (op === 'in') return raw.split(',').map((s) => s.trim()).filter(Boolean)
  if (meta?.kind === 'number') return raw.trim() === '' ? 0 : Number(raw)
  if (meta?.kind === 'bool') return raw === 'true'
  return raw
}

export function buildLogic(b: Built): any {
  const exprs = b.clauses.map((c) => {
    if (c.op === 'true') return { var: c.variable }
    if (c.op === 'false') return { '!': { var: c.variable } }
    return { [c.op]: [{ var: c.variable }, parseValue(c.variable, c.value, c.op)] }
  })
  if (exprs.length === 0) return true
  if (exprs.length === 1) return exprs[0]
  return { [b.join]: exprs }
}

function parseClause(x: any): Clause | null {
  if (isVar(x)) return { variable: varName(x), op: 'true', value: '' }
  if (x && typeof x === 'object' && Object.keys(x).length === 1) {
    const [op] = Object.keys(x)
    const raw = x[op]
    if (op === '!' && isVar(raw)) return { variable: varName(raw), op: 'false', value: '' }
    if (op in OP_LABEL && Array.isArray(raw) && raw.length === 2 && isVar(raw[0])) {
      const v = raw[1]
      if (v && typeof v === 'object' && !Array.isArray(v)) return null
      return { variable: varName(raw[0]), op: op as Op, value: Array.isArray(v) ? v.join(', ') : String(v) }
    }
  }
  return null
}

/** Turn a stored condition into builder rows, or null when it is too complex for the builder. */
export function parseLogic(logic: any): Built | null {
  if (logic === true || logic === undefined || logic === null) return { join: 'and', clauses: [] }
  const single = parseClause(logic)
  if (single) return { join: 'and', clauses: [single] }
  if (logic && typeof logic === 'object') {
    const [op] = Object.keys(logic)
    if ((op === 'and' || op === 'or') && Array.isArray(logic[op])) {
      const clauses = logic[op].map(parseClause)
      if (clauses.every(Boolean)) return { join: op, clauses: clauses as Clause[] }
    }
  }
  return null
}
