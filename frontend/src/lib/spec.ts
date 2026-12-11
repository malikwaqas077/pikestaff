import { z } from 'zod'
import type { FabricLine, QuoteSpec } from '../api/types'

// Form shape: colourways are edited as comma/newline separated text, price as text.
export interface FabricForm extends Omit<FabricLine, 'colourways' | 'price_per_metre'> {
  colourways: string
  price_per_metre: string
}
export interface SpecForm extends Omit<QuoteSpec, 'fabrics'> {
  fabrics: FabricForm[]
}

export const splitColourways = (s: string) =>
  s
    .split(/[,\n]/)
    .map((x) => x.trim())
    .filter(Boolean)

const fabricSchema = z
  .object({
    name: z.string().trim().min(1, 'Name the fabric'),
    usage: z.string(),
    composition: z.string(),
    weight_gsm: z.number({ error: 'Enter the weight' }).int().min(50, 'At least 50 gsm').max(2000, 'At most 2000 gsm'),
    roll_width_cm: z.number({ error: 'Enter the roll width' }).int().min(50, 'At least 50 cm').max(400, 'At most 400 cm'),
    supply: z.enum(['pike', 'customer']),
    price_per_metre: z.string(),
    colourways: z.string().refine((s) => splitColourways(s).length > 0, 'Add at least one colourway'),
  })
  .superRefine((f, ctx) => {
    if (f.supply === 'pike') {
      const n = Number(f.price_per_metre)
      if (f.price_per_metre.trim() === '' || Number.isNaN(n) || n < 0) ctx.addIssue({ code: 'custom', path: ['price_per_metre'], message: 'Pike-sourced fabric needs a price per metre' })
    }
  })

export const specSchema = z.object({
  customer_name: z.string().trim().min(1, 'Enter the customer'),
  customer_reference: z.string(),
  delivery_postcode: z.string(),
  date_required: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Pick a date'),
  books: z.number({ error: 'Enter the number of books' }).int().min(1, 'At least 1 book').max(10000, 'At most 10,000 books'),
  book_type: z.string(),
  book_size: z.string(),
  custom_width_mm: z.number().nullable(),
  custom_height_mm: z.number().nullable(),
  swatch_size: z.string(),
  swatches_per_page: z.number().nullable(),
  edge_finish: z.string(),
  cover: z.string(),
  binding: z.string(),
  eco_build: z.boolean(),
  cover_graphics: z.string(),
  swatch_labels: z.boolean(),
  mock_up: z.boolean(),
  fabrics: z.array(fabricSchema).min(1, 'Add at least one fabric line'),
  shipping: z.string(),
  notes: z.string(),
})

const nanToNull = (n: number | null | undefined) => (n === null || n === undefined || Number.isNaN(n) ? null : n)

export function toSpec(f: SpecForm): QuoteSpec {
  return {
    ...f,
    custom_width_mm: f.book_size === 'custom' ? nanToNull(f.custom_width_mm) : null,
    custom_height_mm: f.book_size === 'custom' ? nanToNull(f.custom_height_mm) : null,
    swatches_per_page: nanToNull(f.swatches_per_page),
    fabrics: f.fabrics.map((x) => ({
      ...x,
      composition: x.composition ?? '',
      price_per_metre: x.supply === 'customer' || x.price_per_metre.trim() === '' ? null : x.price_per_metre.trim(),
      colourways: splitColourways(x.colourways),
    })),
  }
}

export function fromSpec(s: QuoteSpec): SpecForm {
  return {
    ...s,
    custom_width_mm: s.custom_width_mm ?? null,
    custom_height_mm: s.custom_height_mm ?? null,
    swatches_per_page: s.swatches_per_page ?? null,
    fabrics: s.fabrics.map((x) => ({ ...x, composition: x.composition ?? '', price_per_metre: x.price_per_metre ?? '', colourways: x.colourways.join(', ') })),
  }
}

export function blankFabric(usage = 'main'): FabricForm {
  return { name: '', usage, composition: '', weight_gsm: 400, roll_width_cm: 140, supply: 'pike', price_per_metre: '', colourways: '' }
}

export function defaultSpec(today: string): SpecForm {
  const d = new Date(`${today}T00:00:00`)
  d.setDate(d.getDate() + 21)
  return {
    customer_name: '',
    customer_reference: '',
    delivery_postcode: '',
    date_required: d.toISOString().slice(0, 10),
    books: 50,
    book_type: 'swatch_book',
    book_size: 'a4',
    custom_width_mm: null,
    custom_height_mm: null,
    swatch_size: '100x100',
    swatches_per_page: null,
    edge_finish: 'pinked',
    cover: 'bookcloth_wrapped',
    binding: 'screw_post',
    eco_build: false,
    cover_graphics: 'foil_block',
    swatch_labels: true,
    mock_up: false,
    fabrics: [blankFabric('main'), blankFabric('contrast'), blankFabric('cushion')],
    shipping: 'uk_courier',
    notes: '',
  }
}

/** Merge an AI-extracted partial spec onto the defaults. Unknown fields were already dropped server-side. */
export function mergeIntake(base: SpecForm, partial: Partial<QuoteSpec>): SpecForm {
  const out: SpecForm = { ...base }
  for (const [k, v] of Object.entries(partial)) {
    if (k === 'fabrics' || v === undefined || v === null) continue
    ;(out as any)[k] = v
  }
  if (partial.fabrics?.length) {
    out.fabrics = partial.fabrics.map((f: any) => ({
      ...blankFabric(f.usage ?? 'other'),
      ...f,
      weight_gsm: f.weight_gsm ?? NaN,
      roll_width_cm: f.roll_width_cm ?? NaN,
      price_per_metre: f.price_per_metre ?? '',
      colourways: (f.colourways ?? []).join(', '),
    }))
  }
  return out
}
