import { Plus, Trash2 } from 'lucide-react'
import { type Control, type FieldErrors, type UseFormRegister, useFieldArray, useWatch } from 'react-hook-form'
import type { IntakeField, OptionsResponse } from '../api/types'
import { blankFabric, type SpecForm, splitColourways } from '../lib/spec'
import { Button, Field, inputCls } from './ui'

type AiMap = Record<string, IntakeField | undefined>

interface Props {
  control: Control<SpecForm>
  register: UseFormRegister<SpecForm>
  errors: FieldErrors<SpecForm>
  options: OptionsResponse | undefined
  disallowed: Record<string, string[]>
  ai: AiMap
  aiFabrics: { confidence: string; source: string; missing: string[] }[]
}

function Section({ title, children, id }: { title: string; children: React.ReactNode; id?: string }) {
  return (
    <fieldset id={id} className="rounded-xl border border-thread bg-white p-4">
      <legend className="px-1 font-serif text-[15px] font-semibold">{title}</legend>
      {children}
    </fieldset>
  )
}

function Select({ field, label, register, options, disallowed, ai, hint, error }: {
  field: keyof SpecForm
  label: string
  register: UseFormRegister<SpecForm>
  options: OptionsResponse | undefined
  disallowed: Record<string, string[]>
  ai: AiMap
  hint?: string
  error?: string
}) {
  const opts = options?.options[field as string] ?? []
  const blocked = disallowed[field as string] ?? []
  const id = `f-${String(field)}`
  return (
    <Field label={label} htmlFor={id} ai={ai[field as string]} hint={hint} error={error}>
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

function Toggle({ field, label, hint, register, ai }: { field: keyof SpecForm; label: string; hint?: string; register: UseFormRegister<SpecForm>; ai: AiMap }) {
  const a = ai[field as string]
  return (
    <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-thread bg-white px-3 py-2 has-[:checked]:border-clay/50 has-[:checked]:bg-[#fbf5ee]">
      <input type="checkbox" {...register(field)} className="mt-0.5 h-4 w-4 accent-[#8a5a2b]" />
      <span className="flex flex-col">
        <span className="text-[13px] font-medium">
          {label}
          {a && <span className="ml-1.5 rounded bg-[#fdf0d5] px-1 text-[10.5px] font-semibold text-amber-ai" title={a.source ? `From the email: “${a.source}”` : ''}>AI · {a.confidence}</span>}
        </span>
        {hint && <span className="text-[11.5px] text-ink-soft">{hint}</span>}
      </span>
    </label>
  )
}

export function SpecFormFields({ control, register, errors, options, disallowed, ai, aiFabrics }: Props) {
  const { fields, append, remove } = useFieldArray({ control, name: 'fabrics' })
  const bookSize = useWatch({ control, name: 'book_size' })
  const fabrics = useWatch({ control, name: 'fabrics' })
  const usageOpts = options?.options.usage ?? []
  const totalColourways = (fabrics ?? []).reduce((n, f) => n + splitColourways(f?.colourways ?? '').length, 0)

  return (
    <div className="flex flex-col gap-4">
      <Section title="Customer and delivery" id="sec-customer">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Customer" htmlFor="f-customer" ai={ai.customer_name} error={errors.customer_name?.message} className="lg:col-span-2">
            <input id="f-customer" {...register('customer_name')} className={inputCls(ai.customer_name, !!errors.customer_name)} placeholder="e.g. Harbour & Hale Furniture" />
          </Field>
          <Field label="Customer reference" htmlFor="f-ref" ai={ai.customer_reference}>
            <input id="f-ref" {...register('customer_reference')} className={inputCls(ai.customer_reference)} />
          </Field>
          <Field label="Delivery postcode" htmlFor="f-postcode" ai={ai.delivery_postcode}>
            <input id="f-postcode" {...register('delivery_postcode')} className={inputCls(ai.delivery_postcode)} />
          </Field>
          <Field label="Date required" htmlFor="f-date" ai={ai.date_required} error={errors.date_required?.message} hint="Checked against the lead time">
            <input id="f-date" type="date" {...register('date_required')} className={inputCls(ai.date_required, !!errors.date_required)} />
          </Field>
          <Field label="Number of books" htmlFor="f-books" ai={ai.books} error={errors.books?.message}>
            <input id="f-books" type="number" min={1} max={10000} {...register('books', { valueAsNumber: true })} className={inputCls(ai.books, !!errors.books)} />
          </Field>
          <Select field="shipping" label="Shipping" register={register} options={options} disallowed={disallowed} ai={ai} />
        </div>
      </Section>

      <Section title="Book" id="sec-book">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select field="book_type" label="Book type" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="book_size" label="Book size" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="swatch_size" label="Swatch size" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Field label="Swatches per page" htmlFor="f-spp" hint="Leave blank to fit as many as the page allows">
            <input id="f-spp" type="number" min={1} max={60} placeholder="auto" {...register('swatches_per_page', { setValueAs: (v) => (v === '' || v === null ? null : Number(v)) })} className={inputCls()} />
          </Field>
          {bookSize === 'custom' && (
            <>
              <Field label="Custom width (mm)" htmlFor="f-cw">
                <input id="f-cw" type="number" {...register('custom_width_mm', { valueAsNumber: true })} className={inputCls()} />
              </Field>
              <Field label="Custom height (mm)" htmlFor="f-ch">
                <input id="f-ch" type="number" {...register('custom_height_mm', { valueAsNumber: true })} className={inputCls()} />
              </Field>
            </>
          )}
          <Select field="edge_finish" label="Edge finish" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="cover" label="Cover" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="binding" label="Binding" register={register} options={options} disallowed={disallowed} ai={ai} />
          <Select field="cover_graphics" label="Cover graphics" register={register} options={options} disallowed={disallowed} ai={ai} />
        </div>
        <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <Toggle field="eco_build" label="Eco build" hint="PVC-free and glue-free; limits cover and binding" register={register} ai={ai} />
          <Toggle field="swatch_labels" label="Swatch labels" hint="Printed label on every swatch" register={register} ai={ai} />
          <Toggle field="mock_up" label="Mock-up first" hint="One-off mock-up before the run" register={register} ai={ai} />
        </div>
      </Section>

      <Section title={`Fabrics and colourways · ${totalColourways} distinct swatches`} id="sec-fabrics">
        {errors.fabrics?.root?.message && <p className="mb-2 text-[12px] text-alert">{errors.fabrics.root.message}</p>}
        <div className="flex flex-col gap-3">
          {fields.map((f, i) => {
            const fe = errors.fabrics?.[i]
            const supply = fabrics?.[i]?.supply
            const count = splitColourways(fabrics?.[i]?.colourways ?? '').length
            const aiF = aiFabrics[i]
            return (
              <div key={f.id} className={`rounded-lg border p-3 ${aiF && aiF.confidence !== 'high' ? 'border-amber-ai/60 bg-[#fffaf0]' : 'border-linen bg-paper/60'}`}>
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-[13px] font-semibold">
                    Fabric line {i + 1}
                    <span className="rounded bg-white px-1.5 text-[11.5px] font-medium text-ink-soft ring-1 ring-thread">{count} colourways</span>
                    {aiF && (
                      <span className="rounded bg-[#fdf0d5] px-1 text-[10.5px] font-semibold text-amber-ai" title={aiF.source ? `From the email: “${aiF.source}”` : ''}>
                        AI · {aiF.confidence}
                      </span>
                    )}
                  </div>
                  <Button type="button" variant="ghost" size="sm" onClick={() => remove(i)} disabled={fields.length <= 1} aria-label={`Remove fabric line ${i + 1}`}>
                    <Trash2 size={14} /> Remove
                  </Button>
                </div>
                <div className="grid grid-cols-2 gap-2.5 md:grid-cols-6">
                  <Field label="Fabric name" htmlFor={`fab-${i}-name`} error={fe?.name?.message} className="col-span-2">
                    <input id={`fab-${i}-name`} {...register(`fabrics.${i}.name`)} className={inputCls(null, !!fe?.name)} />
                  </Field>
                  <Field label="Use" htmlFor={`fab-${i}-usage`}>
                    <select id={`fab-${i}-usage`} {...register(`fabrics.${i}.usage`)} className={inputCls()}>
                      {usageOpts.map((o) => (
                        <option key={o.key} value={o.key}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Weight (gsm)" htmlFor={`fab-${i}-gsm`} error={fe?.weight_gsm?.message}>
                    <input id={`fab-${i}-gsm`} type="number" {...register(`fabrics.${i}.weight_gsm`, { valueAsNumber: true })} className={inputCls(null, !!fe?.weight_gsm)} />
                  </Field>
                  <Field label="Roll width (cm)" htmlFor={`fab-${i}-roll`} error={fe?.roll_width_cm?.message}>
                    <input id={`fab-${i}-roll`} type="number" {...register(`fabrics.${i}.roll_width_cm`, { valueAsNumber: true })} className={inputCls(null, !!fe?.roll_width_cm)} />
                  </Field>
                  <Field label="Supply" htmlFor={`fab-${i}-supply`}>
                    <select id={`fab-${i}-supply`} {...register(`fabrics.${i}.supply`)} className={inputCls()}>
                      <option value="pike">Pike-sourced</option>
                      <option value="customer">Customer-supplied</option>
                    </select>
                  </Field>
                  <Field label="Composition" htmlFor={`fab-${i}-comp`} className="col-span-2">
                    <input id={`fab-${i}-comp`} {...register(`fabrics.${i}.composition`)} className={inputCls()} placeholder="e.g. 70% wool, 30% polyamide" />
                  </Field>
                  {supply !== 'customer' && (
                    <Field label="Price per metre (£)" htmlFor={`fab-${i}-price`} error={fe?.price_per_metre?.message}>
                      <input id={`fab-${i}-price`} inputMode="decimal" {...register(`fabrics.${i}.price_per_metre`)} className={inputCls(null, !!fe?.price_per_metre)} />
                    </Field>
                  )}
                  <Field label="Colourways (comma separated)" htmlFor={`fab-${i}-cols`} error={fe?.colourways?.message} className={supply !== 'customer' ? 'col-span-2 md:col-span-3' : 'col-span-2 md:col-span-4'}>
                    <input id={`fab-${i}-cols`} {...register(`fabrics.${i}.colourways`)} className={inputCls(null, !!fe?.colourways)} placeholder="Ink, Moss, Rust" />
                  </Field>
                </div>
                {aiF?.missing?.length ? <p className="mt-2 text-[11.5px] text-amber-ai">Ask the customer: {aiF.missing.join(', ')}</p> : null}
              </div>
            )
          })}
          <div>
            <Button type="button" variant="secondary" size="sm" onClick={() => append(blankFabric(fields.length === 0 ? 'main' : 'other'))}>
              <Plus size={14} /> Add fabric line
            </Button>
          </div>
        </div>
      </Section>

      <Section title="Notes">
        <label htmlFor="f-notes" className="sr-only">
          Notes
        </label>
        <textarea id="f-notes" rows={2} {...register('notes')} className="w-full rounded-md border border-thread bg-white px-2.5 py-2 text-sm" placeholder="Anything else for this job" />
      </Section>
    </div>
  )
}
