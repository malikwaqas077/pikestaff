// Types mirroring the FastAPI responses. Money is always a string (Decimal on the server).

export type Money = string

export interface FabricLine {
  name: string
  usage: string
  composition: string
  weight_gsm: number
  roll_width_cm: number
  supply: 'pike' | 'customer'
  price_per_metre: string | null
  colourways: string[]
}

export interface QuoteSpec {
  customer_name: string
  customer_reference: string
  delivery_postcode: string
  date_required: string
  books: number
  book_type: string
  book_size: string
  custom_width_mm: number | null
  custom_height_mm: number | null
  swatch_size: string
  swatches_per_page: number | null
  edge_finish: string
  cover: string
  binding: string
  eco_build: boolean
  cover_graphics: string
  swatch_labels: boolean
  mock_up: boolean
  fabrics: FabricLine[]
  shipping: string
  notes: string
}

export type OverrideReason =
  | 'customer_relationship'
  | 'competitor_price'
  | 'complexity_underestimated'
  | 'material_price_change'
  | 'other'

export interface Override {
  target: string
  new_value: string
  reason_category: OverrideReason
  reason: string
  user?: string
}

export interface Source {
  kind: 'rate' | 'rule' | 'stage' | 'option' | 'spec' | 'override' | 'band'
  id: string
  version: number | null
  detail: string
}

export type Category = 'materials' | 'labour' | 'machine' | 'setup' | 'adjustments' | 'margin' | 'shipping'

export interface QuoteLine {
  id: string
  category: Category
  description: string
  quantity: string
  unit: string
  unit_cost: Money
  total: Money
  sources: Source[]
  overridden: boolean
  original_total: Money | null
  override_reason: string | null
}

export interface RuleFiring {
  rule_id: string
  version: number
  name: string
  severity: 'block' | 'warning' | 'info'
  message: string
}

export interface Totals {
  materials: Money
  labour: Money
  machine: Money
  setup: Money
  adjustments: Money
  base_cost: Money
  margin_pct: string
  margin: Money
  shipping: Money
  subtotal_ex_vat: Money
  vat_pct: string
  vat: Money
  total_inc_vat: Money
  price_per_book: Money
  setup_per_book: Money
}

export interface LeadTime {
  working_days_available: number
  production_days: number
  lead_time_days: number
  shortfall_days: number
  feasible: boolean
}

export interface QuoteResult {
  ok: boolean
  rules_version: number
  rates_version: number
  as_of: string
  derived: Record<string, any>
  rules_applied: RuleFiring[]
  disallowed: Record<string, string[]>
  lines: QuoteLine[]
  totals: Totals | null
  lead_time: LeadTime | null
  complexity_factor: string
  labour_multiplier: string
  validity_date: string | null
  margin_below_floor: boolean
  overrides_applied: Override[]
}

export interface Flag {
  code: string
  kind: 'statistical' | 'rule'
  title: string
  message: string
  z?: number
  median?: number
  n?: number
}

export interface Similar {
  id: number
  number: string
  customer: string
  status: string
  outcome: string
  books: number
  distinct_swatches: number
  book_type: string
  price_per_book: Money
  total: Money
  similarity: number
  synthetic: boolean
  date: string
}

export interface ApprovalReason {
  code: string
  kind: 'check' | 'threshold'
  title: string
  message: string
}

export interface ApprovalCheck {
  required: boolean
  reasons: ApprovalReason[]
}

export interface ApprovalRecord {
  state?: 'pending' | 'approved' | 'rejected' | 'sent_back' | 'voided'
  reasons?: ApprovalReason[]
  requested_by?: string
  requested_at?: string
  request_note?: string
  decided_by?: string
  decided_at?: string
  decision_note?: string
  history?: { state: string; by: string; at: string; note: string }[]
}

export interface PriceResponse {
  ml_check?: {typical:number;low:number;high:number;pct:number;threshold:number;version:string;unusual:boolean;novel:boolean}
  ml_similar?: Similar[]
  result: QuoteResult
  flags: Flag[]
  similar: Similar[]
  approval_check: ApprovalCheck
}

export type QuoteStatus = 'draft' | 'awaiting_approval' | 'approved' | 'issued' | 'rejected' | 'accepted' | 'lost'
export const QUOTE_STATUSES: QuoteStatus[] = ['draft', 'awaiting_approval', 'approved', 'issued', 'rejected', 'accepted', 'lost']

export interface QuoteSummary {
  id: number
  number: string
  status: QuoteStatus
  customer: string
  as_of: string
  books: number
  book_type: string
  distinct_swatches: number
  total_ex_vat: Money
  price_per_book: Money
  rules_version: number
  rates_version: number
  golden: boolean
  synthetic: boolean
  ok: boolean
  overridden: boolean
  lost_reason: string
  created_by: string
  created_at: string
  updated_at: string
  web_source?: 'chat' | 'form' | null
}

export interface QuoteFull extends QuoteSummary, PriceResponse {
  origin?: Origin
  spec: QuoteSpec
  overrides: Override[]
  flag_reviews: Record<string, { status: string; note: string; user: string; at: string }>
  approval: ApprovalRecord
  approved: boolean
}

export interface Option {
  key: string
  label: string
  attrs: Record<string, any>
}

export interface OptionsResponse {
  version: number
  options: Record<string, Option[]>
  disallow: { rule_id: string; version: number; field: string; values: string[]; when: any; message: string }[]
}

export interface DemoUser {
  id: string
  name: string
  role: 'designer' | 'admin' | 'approver'
}

export interface Meta {
  users: DemoUser[]
  rules_version: number
  rates_version: number
  ai_available: boolean
  ai_model: string | null
  notice: string
  today: string
}

export interface Rule {
  id: string
  version?: number
  name: string
  type: 'constraint' | 'warning' | 'derivation' | 'pricing_modifier'
  condition: any
  effect: {
    action: string
    field?: string
    values?: string[]
    limit?: string
    value?: any
    flags?: Record<string, boolean>
    amount?: any
    category?: string
    description?: string
    quantity?: any
    unit?: string
    rate?: string
  }
  message: string
  enabled?: boolean
}

export interface Rate {
  key: string
  label: string
  value: string
  unit: string
  category: string
  version?: number
  min?: string
  max?: string
}

export interface Stage {
  key: string
  label: string
  worker_min: string
  machine_min: string
  machine?: string
  driver: 'per_swatch' | 'per_book'
  extra_worker_min_per_volume?: string
  condition?: any
  version?: number
}

export interface ShippingBand {
  key: string
  label: string
  unit_label: string
  cost_per_unit: string
  capacity_kg: string
  vat_applies: boolean
  version?: number
}

export interface RulesPayload {
  options: Record<string, Option[]>
  rules: Rule[]
}

export interface RatesPayload {
  rates: Rate[]
  stages: Stage[]
  shipping: ShippingBand[]
}

export interface VersionSummary {
  kind: 'rules' | 'rates'
  version: number
  status: 'draft' | 'pending' | 'live' | 'retired' | 'rejected'
  author: string
  approver: string | null
  note: string
  review_note: string
  based_on: number | null
  created_at: string
  submitted_at: string | null
  decided_at: string | null
  effective_from: string | null
}

export interface VersionFull<P = any> extends VersionSummary {
  payload: P
}

export interface Change {
  section: string
  id: string
  change: 'added' | 'removed' | 'changed'
  fields?: string[]
  before?: any
  after?: any
}

export interface ImpactItem {
  id: number
  number: string
  customer: string
  status?: string
  golden: boolean
  synthetic?: boolean
  old: Money | null
  new: Money | null
  delta: Money | null
  pct: string | null
  why?: string[]
  reasons?: string[]
}

export interface ImpactReport {
  kind: string
  version: number
  status: string
  compared_with: { rules: number; rates: number }
  quotes_checked: number
  quotes_changed: number
  quotes_newly_blocked: number
  quotes_unblocked: number
  total_value_shift: Money
  total_value_shift_pct: string
  increases: number
  decreases: number
  biggest_movers: ImpactItem[]
  golden_changed: ImpactItem[]
  newly_blocked: ImpactItem[]
  changes: Change[]
  duration_s: number
}

export interface AuditEvent {
  id: number
  at: string
  user: string
  role: string
  action: string
  entity: string
  entity_id: string
  before: any
  after: any
  note: string
}

export interface Suggestion {
  id: number
  key: string
  attribute: string
  value: string
  matching: number
  total: number
  median_pct: number
  proposed_rule: Rule
  explanation: string
  explanation_by: string
  status: 'open' | 'dismissed' | 'drafted'
}

export interface IntakeField {
  value: any
  confidence: 'high' | 'medium' | 'low'
  source: string
}

export interface IntakeResponse {
  available: boolean
  message?: string
  error?: string
  model?: string
  spec: Partial<QuoteSpec>
  fields: Record<string, IntakeField | { confidence: string; source: string; missing: string[] }[]>
  ask_customer: string[]
  dropped: string[]
}

export interface OverrideRow {
  id: number
  quote_id: number
  quote_number: string | null
  target: string
  original: Money
  new: Money
  pct_change: number
  reason_category: string
  reason: string
  user: string
  attrs: Record<string, string>
  rule_ids: string[]
  synthetic: boolean
  created_at: string
}
export type Origin = { source: string; text: string; id?: number; received?: string; reviewed_at?: string | null; reviewed_by?: string }
