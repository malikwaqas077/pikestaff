import { useEffect, useMemo, useState } from 'react'
import type { RatesPayload } from '../api/types'
import { DraftBar, useEditable } from '../components/DraftBar'
import { Card, Spinner } from '../components/ui'
import { dec, humanise } from '../lib/format'
import { useSession } from '../lib/session'

const CAT_ORDER = ['labour', 'machine', 'material', 'setup', 'adjustment', 'margin', 'shipping', 'tax', 'constraint', 'scheduling', 'quote', 'approval']

function strip(p: RatesPayload): RatesPayload {
  // The server assigns per-item versions; send the values only.
  return {
    rates: p.rates.map(({ version: _v, ...r }) => r),
    stages: p.stages.map(({ version: _v, ...s }) => s),
    shipping: p.shipping.map(({ version: _v, ...b }) => b),
  }
}

/** ADM-01/02: rates by category with units, versions and bounds. Edits go into a draft, never live. */
export function AdminRates() {
  const { user } = useSession()
  const { editing, setEditing, doc, drafts } = useEditable<RatesPayload>('rates')
  const [work, setWork] = useState<RatesPayload | null>(null)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    if (doc.data) setWork(structuredClone(doc.data.payload))
  }, [doc.data])

  const dirty = useMemo(() => !!work && !!doc.data && JSON.stringify(strip(work)) !== JSON.stringify(strip(doc.data.payload)), [work, doc.data])
  const canEdit = user?.role === 'admin'

  if (!work || !doc.data) return <Spinner />
  const orig = new Map(doc.data.payload.rates.map((r) => [r.key, r.value]))
  const cats = [...new Set(work.rates.map((r) => r.category))].sort((a, b) => CAT_ORDER.indexOf(a) - CAT_ORDER.indexOf(b))
  const f = filter.toLowerCase()

  const setRate = (key: string, value: string) => setWork({ ...work, rates: work.rates.map((r) => (r.key === key ? { ...r, value } : r)) })
  const setStage = (key: string, field: 'worker_min' | 'machine_min', value: string) => setWork({ ...work, stages: work.stages.map((s) => (s.key === key ? { ...s, [field]: value } : s)) })
  const setBand = (key: string, field: 'cost_per_unit' | 'capacity_kg', value: string) => setWork({ ...work, shipping: work.shipping.map((b) => (b.key === key ? { ...b, [field]: value } : b)) })

  const outOfRange = (r: RatesPayload['rates'][number]) => {
    const n = Number(r.value)
    return Number.isNaN(n) || (r.min !== undefined && n < Number(r.min)) || (r.max !== undefined && n > Number(r.max))
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="font-serif text-2xl font-semibold tracking-tight">Rates</h1>
          <p className="text-[13px] text-ink-soft">The numbers behind every price. Each has a unit, a sensible range and its own version. Changes are drafted, checked for impact, then approved.</p>
        </div>
        <label className="flex items-center gap-2 text-[13px]">
          <span className="text-ink-soft">Filter</span>
          <input value={filter} onChange={(e) => setFilter(e.target.value)} className="h-8 w-48 rounded-md border border-thread px-2" placeholder="e.g. worker" />
        </label>
      </div>
      <DraftBar kind="rates" editing={editing} setEditing={setEditing} drafts={drafts} live={doc.data} payload={work ? strip(work) : null} dirty={dirty} onSaved={() => {}} />

      <div className="grid gap-4 lg:grid-cols-2">
        {cats.map((c) => {
          const rows = work.rates.filter((r) => r.category === c && (!f || r.key.includes(f) || r.label.toLowerCase().includes(f)))
          if (!rows.length) return null
          return (
            <Card key={c} title={humanise(c)}>
              <table className="-mx-4 -my-4 w-[calc(100%+2rem)] text-[13px]">
                <caption className="sr-only">{humanise(c)} rates</caption>
                <thead>
                  <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                    <th scope="col" className="py-1.5 pl-4 font-medium">Rate</th>
                    <th scope="col" className="py-1.5 font-medium">Value</th>
                    <th scope="col" className="py-1.5 font-medium">Unit</th>
                    <th scope="col" className="py-1.5 pr-4 text-right font-medium">Range · ver</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const changed = orig.get(r.key) !== r.value
                    const bad = outOfRange(r)
                    return (
                      <tr key={r.key} className={`border-b border-linen/60 last:border-0 ${changed ? 'bg-[#eef6ea]' : ''}`}>
                        <td className="py-1.5 pl-4">
                          <div className="font-medium">{r.label}</div>
                          <div className="font-mono text-[11px] text-ink-soft">{r.key}</div>
                        </td>
                        <td className="py-1.5">
                          <input
                            aria-label={`${r.label} value`}
                            value={r.value}
                            disabled={!canEdit}
                            inputMode="decimal"
                            onChange={(e) => setRate(r.key, e.target.value)}
                            aria-invalid={bad}
                            className={`num h-8 w-24 rounded-md border px-2 text-right ${bad ? 'border-alert bg-alert-soft' : changed ? 'border-clay' : 'border-thread'} disabled:bg-paper`}
                          />
                          {changed && <div className="text-[10.5px] text-clay">was {dec(orig.get(r.key) ?? '')}</div>}
                        </td>
                        <td className="py-1.5 text-[12px] text-ink-soft">{r.unit}</td>
                        <td className="num py-1.5 pr-4 text-right text-[11.5px] text-ink-soft">
                          {r.min !== undefined ? `${dec(r.min)}–${dec(r.max ?? '')}` : ''} · v{r.version}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </Card>
          )
        })}
      </div>

      <Card title="Production stages (minutes per swatch or per book)">
        <div className="-mx-4 -my-4 overflow-x-auto">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Production stages with worker and machine minutes</caption>
            <thead>
              <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                <th scope="col" className="py-1.5 pl-4 font-medium">Stage</th>
                <th scope="col" className="py-1.5 font-medium">Driver</th>
                <th scope="col" className="py-1.5 font-medium">Worker min</th>
                <th scope="col" className="py-1.5 font-medium">Machine min</th>
                <th scope="col" className="py-1.5 font-medium">Machine</th>
                <th scope="col" className="py-1.5 pr-4 text-right font-medium">Ver</th>
              </tr>
            </thead>
            <tbody>
              {work.stages.map((s) => (
                <tr key={s.key} className="border-b border-linen/60 last:border-0">
                  <td className="py-1.5 pl-4 font-medium">{s.label}</td>
                  <td className="py-1.5 text-[12px] text-ink-soft">{s.driver.replace('_', ' ')}</td>
                  {(['worker_min', 'machine_min'] as const).map((k) => (
                    <td key={k} className="py-1.5">
                      <input aria-label={`${s.label} ${k.replace('_', ' ')}`} value={s[k]} disabled={!canEdit} onChange={(e) => setStage(s.key, k, e.target.value)} className="num h-8 w-20 rounded-md border border-thread px-2 text-right disabled:bg-paper" />
                    </td>
                  ))}
                  <td className="py-1.5 font-mono text-[11.5px] text-ink-soft">{s.machine ?? '–'}</td>
                  <td className="py-1.5 pr-4 text-right text-[11.5px] text-ink-soft">v{s.version}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Shipping bands">
        <div className="-mx-4 -my-4 overflow-x-auto">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Shipping bands</caption>
            <thead>
              <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                <th scope="col" className="py-1.5 pl-4 font-medium">Band</th>
                <th scope="col" className="py-1.5 font-medium">£ per {`unit`}</th>
                <th scope="col" className="py-1.5 font-medium">Capacity (kg)</th>
                <th scope="col" className="py-1.5 font-medium">VAT</th>
                <th scope="col" className="py-1.5 pr-4 text-right font-medium">Ver</th>
              </tr>
            </thead>
            <tbody>
              {work.shipping.map((b) => (
                <tr key={b.key} className="border-b border-linen/60 last:border-0">
                  <td className="py-1.5 pl-4 font-medium">
                    {b.label} <span className="text-[11.5px] font-normal text-ink-soft">per {b.unit_label}</span>
                  </td>
                  {(['cost_per_unit', 'capacity_kg'] as const).map((k) => (
                    <td key={k} className="py-1.5">
                      <input aria-label={`${b.label} ${k.replace(/_/g, ' ')}`} value={b[k]} disabled={!canEdit} onChange={(e) => setBand(b.key, k, e.target.value)} className="num h-8 w-24 rounded-md border border-thread px-2 text-right disabled:bg-paper" />
                    </td>
                  ))}
                  <td className="py-1.5 text-[12px]">{b.vat_applies ? 'Yes' : 'No (export)'}</td>
                  <td className="py-1.5 pr-4 text-right text-[11.5px] text-ink-soft">v{b.version}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
