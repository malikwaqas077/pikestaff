const gbpFmt = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })
const gbp0Fmt = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 })

/** Format a money string from the API. Parsing to Number only for display is safe at these sizes. */
export function gbp(v: string | number | null | undefined, whole = false): string {
  if (v === null || v === undefined || v === '') return '–'
  const n = typeof v === 'number' ? v : Number(v)
  return (whole ? gbp0Fmt : gbpFmt).format(n)
}

export function signedGbp(v: string | number | null | undefined): string {
  if (v === null || v === undefined) return '–'
  const n = Number(v)
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}${gbpFmt.format(Math.abs(n))}`
}

export function num(v: string | number | null | undefined, dp = 0): string {
  if (v === null || v === undefined) return '–'
  return Number(v).toLocaleString('en-GB', { minimumFractionDigits: dp, maximumFractionDigits: dp })
}

/** Trim a Decimal string like "3.2940" to "3.294". */
export function dec(v: string | number): string {
  const s = String(v)
  if (!s.includes('.')) return s
  return s.replace(/0+$/, '').replace(/\.$/, '')
}

export function dateGB(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }) {
  if (!iso) return '–'
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  return d.toLocaleDateString('en-GB', opts)
}

export function dateTimeGB(iso: string) {
  const d = new Date(iso)
  return `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })} ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
}

export function humanise(key: string): string {
  const s = key.replace(/_/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

export const CATEGORY_LABEL: Record<string, string> = {
  materials: 'Materials',
  labour: 'Labour',
  machine: 'Machine time',
  setup: 'Setup',
  adjustments: 'Adjustments',
  margin: 'Margin',
  shipping: 'Shipping',
}

// Validated with the dataviz palette checker (light surface): lightness, chroma, CVD and normal-vision pass.
// Setup (amber) is under 3:1 contrast, so the chart always ships with a value legend and the line table.
export const CATEGORY_COLOUR: Record<string, string> = {
  materials: '#c0652a',
  labour: '#2f6fb5',
  machine: '#1aa39a',
  setup: '#d9a21b',
  adjustments: '#7a5cc9',
  margin: '#2e8b3d',
  shipping: '#c2417a',
}

export const REASONS: { key: string; label: string }[] = [
  { key: 'customer_relationship', label: 'Customer relationship' },
  { key: 'competitor_price', label: 'Competitor price' },
  { key: 'complexity_underestimated', label: 'Complexity underestimated' },
  { key: 'material_price_change', label: 'Material price change' },
  { key: 'other', label: 'Other' },
]
