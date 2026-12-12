import clsx from 'clsx'
import { ChevronRight, Plus, Trash2 } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { type Control, type FieldErrors, type UseFormRegister, useFieldArray, useWatch } from 'react-hook-form'
import type { IntakeField, OptionsResponse } from '../api/types'
import { blankFabric, type SpecForm, splitColourways } from '../lib/spec'
import { Button, Disclosure, Field, inputCls } from './ui'

type AiMap = Record<string, IntakeField | undefined>

interface Props {
  control: Control<SpecForm>
  register: UseFormRegister<SpecForm>
  errors: FieldErrors<SpecForm>
  options: OptionsResponse | undefined
  disallowed: Record<string, string[]>
  ai: AiMap
  aiFabrics: { confidence: string; source: string; missing: string[] }[]
  /** Open every folded panel (read-only quotes: the toggles sit inside a disabled fieldset). */
  expandAll?: boolean
}

/** One numbered step of the form. The legend is the visible heading, so screen readers get the grouping too. */
function Step({ n, title, aside, children, id }: { n: number; title: string; aside?: React.ReactNode; children: React.ReactNode; id?: string }) {
  return (
    <fieldset id={id} className="min-w-0 rounded-xl border border-thread bg-white px-4 pt-3 pb-4 shadow-[0_1px_0_rgba(31,42,68,0.04)]">
      <legend className="float-left mb-3 flex w-full items-center gap-2.5">
        <span className="num flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink text-[12px] font-semibold text-white" aria-hidden>
          {n}
        </span>
        <span className="font-serif text-[16px] font-semibold">{title}</span>
        {aside && <span className="ml-auto text-[12.5px] font-normal text-ink-soft">{aside}</span>}
      </legend>
      <div className="clear-both">{children}</div>
    </fieldset>
  )
}

function Select({ field, label, register, options, disallowed, ai, hint, error, className }: {
  field: keyof SpecForm
  label: string
  register: UseFormRegister<SpecForm>
  options: OptionsResponse | undefined
  disallowed: Record<string, string[]>
  ai: AiMap
  hint?: string
  error?: string
  className?: string
}) {
  const opts = options?.options[field as string] ?? []
  const blocked = disallowed[field as string] ?? []
  const id = `f-${String(field)}`
  return (
    <Field label={label} htmlFor={id} ai={ai[field as string]} hint={hint} error={error} className={className}>
      <select id={id} {...register(field)} className={inputCls(ai[field as string], !!error)}>
        {opts.map((o) => (
          <option key={o.key} value={o.key} disabled={blocked.includes(o.key)}>
            {o.label}
            {blocked.includes(o.key) ? ' (not allowed by a rule)' : ''}
          </option>
        ))}
      </select>
    </Field>
  )
}

/** A compact on/off chip. The longer explanation is read out to screen readers and shown on hover. */
function Toggle({ field, label, hint, register, ai }: { field: keyof SpecForm; label: string; hint: string; register: UseFormRegister<SpecForm>; ai: AiMap }) {
  const a = ai[field as string]
  const hintId = useId()
  return (
    <label
      title={hint}
      className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-thread bg-white py-1.5 pr-3.5 pl-3 text-[13px] font-medium transition-colors hover:bg-linen/60 has-[:checked]:border-clay/50 has-[:checked]:bg-[#fbf5ee] has-[:checked]:text-clay has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-clay"
    >
      <input type="checkbox" {...register(field)} aria-describedby={hintId} className="h-3.5 w-3.5 accent-[#8a5a2b] focus-visible:outline-none" />
      <span>{label}</span>
      <span id={hintId} className="sr-only">
        {hint}
      </span>
      {a && (
        <span className="rounded bg-[#fdf0d5] px-1 text-[10.5px] font-semibold text-amber-ai" title={a.source ? `From the email: “${a.source}”` : ''}>
          AI · {a.confidence}
        </span>
      )}
    </label>
  )
}

const needsLook = (a?: IntakeField | null) => !!a

function FabricLine({
  i,
  register,
  errors,
  fabric,
  usageOpts,
  aiF,
  canRemove,
  onRemove,
  review,
}: {
  i: number
  register: UseFormRegister<SpecForm>
  errors: FieldErrors<SpecForm>
  fabric: SpecForm['fabrics'][number] | undefined
  usageOpts: { key: string; label: string }[]
  aiF?: { confidence: string; source: string; missing: string[] }
  canRemove: boolean
  onRemove: () => void
  review: boolean
}) {
  const fe = errors.fabrics?.[i]
  const needsAttention = !!fe || review || !!aiF
  // A brand-new line opens straight away; a filled one starts as a one-line summary.
  const [open, setOpen] = useState(!fabric?.name || needsAttention)
  useEffect(() => {
    if (needsAttention) setOpen(true)
  }, [needsAttention])
  const bodyId = useId()
  const supply = fabric?.supply
  const cols = splitColourways(fabric?.colourways ?? '')
  const usage = usageOpts.find((o) => o.key === fabric?.usage)?.label ?? fabric?.usage
  const preview = cols.length > 4 ? `${cols.slice(0, 4).join(', ')} +${cols.length - 4}` : cols.join(', ')

  return (
    <div className={clsx('rounded-lg border', aiF && aiF.confidence !== 'high' ? 'border-amber-ai/60 bg-[#fffaf0]' : fe ? 'border-alert/50' : 'border-linen bg-paper/50')}>
      <div className="flex items-center gap-2 pr-2">
        <button type="button" aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen(!open)} className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-3 py-2.5 text-left hover:bg-linen/40">
          <ChevronRight size={15} className={clsx('shrink-0 text-ink-soft transition-transform', open && 'rotate-90')} aria-hidden />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="flex items-center gap-2 text-[13.5px] font-semibold">
              <span className="truncate">{fabric?.name || `Fabric line ${i + 1}`}</span>
              {usage && <span className="shrink-0 rounded bg-white px-1.5 text-[11px] font-medium text-ink-soft ring-1 ring-thread">{usage}</span>}
              {aiF && (
                <span className="shrink-0 rounded bg-[#fdf0d5] px-1 text-[10.5px] font-semibold text-amber-ai" title={aiF.source ? `From the email: “${aiF.source}”` : ''}>
                  AI · {aiF.confidence}
                </span>
              )}
              {fe && <span className="shrink-0 text-[11.5px] font-medium text-alert">needs attention</span>}
            </span>
            {!open && (
              <span className="truncate text-[12px] text-ink-soft">
                {cols.length} colourway{cols.length === 1 ? '' : 's'}
                {preview && ` · ${preview}`}
                {' · '}
                {supply === 'customer' ? 'customer-supplied' : fabric?.price_per_metre ? `£${fabric.price_per_metre}/m` : 'no price yet'}
                {fabric?.weight_gsm ? ` · ${fabric.weight_gsm} gsm` : ''}
              </span>
            )}
          </span>
          <span className="sr-only">{open ? 'Hide details' : 'Show details'} for fabric line {i + 1}</span>
        </button>
        <Button type="button" variant="ghost" size="sm" onClick={onRemove} disabled={!canRemove} aria-label={`Remove fabric line ${i + 1}`}>
          <Trash2 size={14} />
        </Button>
      </div>
      <div id={bodyId} hidden={!open} className="border-t border-linen px-3 pt-3 pb-3">
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-6">
          <Field label="Fabric name" htmlFor={`fab-${i}-name`} error={fe?.name?.message} className="col-span-2 md:col-span-4">
            <input id={`fab-${i}-name`} {...register(`fabrics.${i}.name`)} className={inputCls(null, !!fe?.name)} />
          </Field>
          <Field label="Use" htmlFor={`fab-${i}-usage`} className="col-span-2">
            <select id={`fab-${i}-usage`} {...register(`fabrics.${i}.usage`)} className={inputCls()}>
              {usageOpts.map((o) => (
                <option key={o.key} value={o.key}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Colourways (comma separated)" htmlFor={`fab-${i}-cols`} error={fe?.colourways?.message} className={supply !== 'customer' ? 'col-span-2 md:col-span-4' : 'col-span-2 md:col-span-6'}>
            <input id={`fab-${i}-cols`} {...register(`fabrics.${i}.colourways`)} className={inputCls(null, !!fe?.colourways)} placeholder="Ink, Moss, Rust" />
          </Field>
          {supply !== 'customer' && (
            <Field label="Price per metre (£)" htmlFor={`fab-${i}-price`} error={fe?.price_per_metre?.message} className="col-span-2">
              <input id={`fab-${i}-price`} inputMode="decimal" {...register(`fabrics.${i}.price_per_metre`)} className={inputCls(null, !!fe?.price_per_metre)} />
            </Field>
          )}
          <Field label="Supply" htmlFor={`fab-${i}-supply`} className="col-span-2">
            <select id={`fab-${i}-supply`} {...register(`fabrics.${i}.supply`)} className={inputCls()}>
              <option value="pike">Pike-sourced</option>
              <option value="customer">Customer-supplied</option>
            </select>
          </Field>
          <Field label="Weight (gsm)" htmlFor={`fab-${i}-gsm`} error={fe?.weight_gsm?.message}>
            <input id={`fab-${i}-gsm`} type="number" {...register(`fabrics.${i}.weight_gsm`, { valueAsNumber: true })} className={inputCls(null, !!fe?.weight_gsm)} />
          </Field>
          <Field label="Roll width (cm)" htmlFor={`fab-${i}-roll`} error={fe?.roll_width_cm?.message}>
            <input id={`fab-${i}-roll`} type="number" {...register(`fabrics.${i}.roll_width_cm`, { valueAsNumber: true })} className={inputCls(null, !!fe?.roll_width_cm)} />
          </Field>
          <Field label="Composition" htmlFor={`fab-${i}-comp`} className="col-span-2">
            <input id={`fab-${i}-comp`} {...register(`fabrics.${i}.composition`)} className={inputCls()} placeholder="e.g. 70% wool, 30% polyamide" />
          </Field>
        </div>
        {aiF?.missing?.length ? <p className="mt-2 text-[11.5px] text-amber-ai">Ask the customer: {aiF.missing.join(', ')}</p> : null}
      </div>
    </div>
  )
}

export function SpecFormFields({ control, register, errors, options, disallowed, ai, aiFabrics, expandAll }: Props) {
  const { fields, append, remove } = useFieldArray({ control, name: 'fabrics' })
  const v = useWatch({ control }) as SpecForm
  const fabrics = v?.fabrics
  const usageOpts = options?.options.usage ?? []
  const totalColourways = (fabrics ?? []).reduce((n, f) => n + splitColourways(f?.colourways ?? '').length, 0)
  // After an AI draft every field is shown, so the designer can check each one.
  const review = !!expandAll || Object.keys(ai).length > 0 || aiFabrics.length > 0
  const label = (field: string, key: unknown) => options?.options[field]?.find((o) => o.key === key)?.label ?? (key ? String(key) : '')
  const short = (s: string) => s.replace(/\s*\(.*\)$/, '')

  const deliverySummary = [v?.delivery_postcode, short(label('shipping', v?.shipping)), v?.customer_reference && `ref ${v.customer_reference}`].filter(Boolean).join(' · ')
  const finishSummary = [
    v?.swatches_per_page ? `${v.swatches_per_page} swatches/page` : 'auto layout',
    `${short(label('edge_finish', v?.edge_finish))} edge`,
    short(label('cover_graphics', v?.cover_graphics)),
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div className="flex flex-col gap-4">
      <Step n={1} title="Customer and order" id="sec-customer">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <Field label="Customer" htmlFor="f-customer" ai={ai.customer_name} error={errors.customer_name?.message} className="sm:col-span-2">
            <input id="f-customer" {...register('customer_name')} className={inputCls(ai.customer_name, !!errors.customer_name)} placeholder="e.g. Harbour & Hale Furniture" />
          </Field>
          <Field label="Number of books" htmlFor="f-books" ai={ai.books} error={errors.books?.message}>
            <input id="f-books" type="number" min={1} max={10000} {...register('books', { valueAsNumber: true })} className={inputCls(ai.books, !!errors.books)} />
          </Field>
          <Field label="Date required" htmlFor="f-date" ai={ai.date_required} error={errors.date_required?.message}>
            <input id="f-date" type="date" {...register('date_required')} className={inputCls(ai.date_required, !!errors.date_required)} />
          </Field>
        </div>
        <Disclosure
          className="mt-3"
          label="Delivery and reference"
          summary={deliverySummary}
          forceOpen={review || needsLook(ai.customer_reference) || needsLook(ai.delivery_postcode) || needsLook(ai.shipping)}
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select field="shipping" label="Shipping" register={register} options={options} disallowed={disallowed} ai={ai} />
            <Field label="Delivery postcode" htmlFor="f-postcode" ai={ai.delivery_postcode}>
              <input id="f-postcode" {...register('delivery_postcode')} className={inputCls(ai.delivery_postcode)} />
            </Field>
            <Field label="Customer reference" htmlFor="f-ref" ai={ai.customer_reference}>
              <input id="f-ref" {...register('customer_reference')} className={inputCls(ai.customer_reference)} />
            </Field>
          </div>
        </Disclosure>
      </Step>

      <Step n={2} title="The book" id="sec-book">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Select field="book_type" label="Book type" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="book_size" label="Book size" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="swatch_size" label="Swatch size" register={register} options={options} disallowed={disallowed} ai={ai} />
          {v?.book_size === 'custom' && (
            <>
              <Field label="Custom width (mm)" htmlFor="f-cw">
                <input id="f-cw" type="number" {...register('custom_width_mm', { valueAsNumber: true })} className={inputCls()} />
              </Field>
              <Field label="Custom height (mm)" htmlFor="f-ch" className="sm:col-span-2">
                <input id="f-ch" type="number" {...register('custom_height_mm', { valueAsNumber: true })} className={inputCls()} />
              </Field>
            </>
          )}
          <Select field="cover" label="Cover" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="binding" label="Binding" register={register} options={options} disallowed={disallowed} ai={ai} className="sm:col-span-2" />
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Build options">
          <Toggle field="eco_build" label="Eco build" hint="PVC-free and glue-free; limits cover and binding" register={register} ai={ai} />
          <Toggle field="swatch_labels" label="Swatch labels" hint="Printed label on every swatch" register={register} ai={ai} />
          <Toggle field="mock_up" label="Mock-up first" hint="One-off mock-up before the run" register={register} ai={ai} />
        </div>
        <Disclosure
          className="mt-3"
          label="Finishing and layout"
          summary={finishSummary}
          forceOpen={review || !!errors.swatches_per_page || needsLook(ai.edge_finish) || needsLook(ai.cover_graphics)}
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select field="edge_finish" label="Edge finish" register={register} options={options} disallowed={disallowed} ai={ai} />
            <Select field="cover_graphics" label="Cover graphics" register={register} options={options} disallowed={disallowed} ai={ai} />
            <Field label="Swatches per page" htmlFor="f-spp" hint="Blank = fit as many as the page allows">
              <input id="f-spp" type="number" min={1} max={60} placeholder="auto" {...register('swatches_per_page', { setValueAs: (x) => (x === '' || x === null ? null : Number(x)) })} className={inputCls()} />
            </Field>
          </div>
        </Disclosure>
      </Step>

      <Step
        n={3}
        title="Fabrics and colourways"
        id="sec-fabrics"
        aside={
          <>
            <span className="num font-semibold text-ink">{totalColourways}</span> distinct swatches
          </>
        }
      >
        {errors.fabrics?.root?.message && <p className="mb-2 text-[12px] text-alert">{errors.fabrics.root.message}</p>}
        <div className="flex flex-col gap-2">
          {fields.map((f, i) => (
            <FabricLine
              key={f.id}
              i={i}
              register={register}
              errors={errors}
              fabric={fabrics?.[i]}
              usageOpts={usageOpts}
              aiF={aiFabrics[i]}
              canRemove={fields.length > 1}
              onRemove={() => remove(i)}
              review={review}
            />
          ))}
          <div>
            <Button type="button" variant="ghost" size="sm" onClick={() => append(blankFabric(fields.length === 0 ? 'main' : 'other'))}>
              <Plus size={14} /> Add fabric line
            </Button>
          </div>
        </div>
      </Step>

      <Step n={4} title="Notes">
        <label htmlFor="f-notes" className="sr-only">
          Notes
        </label>
        <textarea id="f-notes" rows={2} {...register('notes')} className="w-full rounded-md border border-thread bg-white px-2.5 py-2 text-sm" placeholder="Anything else for this job (optional)" />
      </Step>
    </div>
  )
}
