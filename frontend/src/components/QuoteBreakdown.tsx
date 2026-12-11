import clsx from 'clsx'
import { AlertOctagon, AlertTriangle, CalendarClock, Info, PencilLine } from 'lucide-react'
import { Fragment } from 'react'
import type { Override, QuoteLine, QuoteResult, Source } from '../api/types'
import { CATEGORY_COLOUR, CATEGORY_LABEL, dateGB, dec, gbp } from '../lib/format'
import { CostBar } from './CostBar'
import type { OverrideTarget } from './OverrideModal'
import { Badge, Card, Stat } from './ui'

const ORDER = ['materials', 'labour', 'machine', 'setup', 'adjustments', 'margin', 'shipping']

function sourceText(s: Source) {
  const v = s.version ? ` v${s.version}` : ''
  return `${s.kind} ${s.id}${v}${s.detail ? `: ${s.detail}` : ''}`
}

function SourceChips({ sources }: { sources: Source[] }) {
  const shown = sources.filter((s) => s.kind !== 'spec').slice(0, 4)
  return (
    <span className="flex flex-wrap gap-1">
      {shown.map((s, i) => (
        <span
          key={i}
          title={sourceText(s)}
          className={clsx(
            'rounded px-1 py-px font-mono text-[10.5px] ring-1',
            s.kind === 'rule' ? 'bg-info-soft text-info ring-info/20' : s.kind === 'override' ? 'bg-[#f4e7d8] text-clay ring-clay/20' : 'bg-paper text-ink-soft ring-thread',
          )}
        >
          {s.kind === 'rule' || s.kind === 'override' ? s.id : `${s.id}${s.version ? ` v${s.version}` : ''}`}
        </span>
      ))}
      {sources.length > shown.length + sources.filter((s) => s.kind === 'spec').length && (
        <span className="text-[10.5px] text-ink-soft" title={sources.map(sourceText).join('\n')}>
          +more
        </span>
      )}
    </span>
  )
}

export function RulesPanel({ result }: { result: QuoteResult }) {
  const order = { block: 0, warning: 1, info: 2 }
  const items = [...result.rules_applied].sort((a, b) => order[a.severity] - order[b.severity])
  if (!items.length) return null
  return (
    <ul className="flex flex-col gap-1.5" aria-label="Rules applied">
      {items.map((r, i) => {
        const Icon = r.severity === 'block' ? AlertOctagon : r.severity === 'warning' ? AlertTriangle : Info
        return (
          <li
            key={i}
            className={clsx(
              'flex items-start gap-2 rounded-md px-2.5 py-1.5 text-[13px]',
              r.severity === 'block' && 'bg-alert-soft text-alert',
              r.severity === 'warning' && 'bg-warn-soft text-warn',
              r.severity === 'info' && 'bg-info-soft text-info',
            )}
          >
            <Icon size={15} className="mt-0.5 shrink-0" aria-hidden />
            <span className="flex-1 text-ink">
              <span className="sr-only">{r.severity}: </span>
              {r.message}
            </span>
            <span className="shrink-0 font-mono text-[10.5px] text-ink-soft" title={`${r.name} (rule version ${r.version})`}>
              {r.rule_id}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

/** CFG-05: quantities the engine works out, updated as the designer types. */
export function DerivedStrip({ derived }: { derived: Record<string, any> }) {
  if (!derived || derived.distinct_swatches === undefined) return null
  const metres = Object.values((derived.fabric_metres ?? {}) as Record<string, string>).reduce((n, v) => n + Number(v), 0)
  const items: [string, string][] = [
    ['Distinct swatches', String(derived.distinct_swatches)],
    ['Swatches per page', String(derived.swatches_per_page ?? '–')],
    ['Pages per book', String(derived.pages_per_book ?? '–')],
    ['Volumes per set', String(derived.volumes ?? 1)],
    ['Fabric needed', metres ? `${metres.toFixed(1)} m` : '–'],
    ['Shipping weight', derived.total_weight_kg ? `${Number(derived.total_weight_kg).toFixed(1)} kg` : '–'],
  ]
  return (
    <dl className="grid grid-cols-3 gap-x-4 gap-y-2 rounded-xl border border-thread bg-white px-4 py-3 sm:grid-cols-6" aria-label="Derived quantities" data-testid="derived">
      {items.map(([k, v]) => (
        <div key={k} className="flex flex-col">
          <dt className="text-[11px] text-ink-soft">{k}</dt>
          <dd className="num text-[15px] font-semibold">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function QuoteBreakdown({
  result,
  overrides,
  onOverride,
  readOnly,
}: {
  result: QuoteResult
  overrides: Override[]
  onOverride: (t: OverrideTarget) => void
  readOnly?: boolean
}) {
  const t = result.totals
  if (!result.ok || !t) {
    return (
      <Card title="Cannot be quoted yet" className="border-alert/40">
        <p className="mb-3 text-[13px] text-ink-soft">This combination breaks a rule. Change the highlighted options and the price will appear.</p>
        <RulesPanel result={result} />
      </Card>
    )
  }
  const byCat = ORDER.map((c) => ({ c, lines: result.lines.filter((l) => l.category === c) })).filter((g) => g.lines.length)
  const ovTargets = new Set(overrides.map((o) => o.target))
  const lt = result.lead_time

  const lineTarget = (l: QuoteLine): OverrideTarget => ({ target: l.id, label: l.description, current: l.original_total ?? l.total, unit: 'gbp' })

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="text-[11.5px] font-medium tracking-wide text-ink-soft uppercase">Quote total, ex VAT</div>
            <div className="num font-serif text-[40px] leading-none font-semibold tracking-tight" data-testid="total-ex-vat">
              {gbp(t.subtotal_ex_vat)}
            </div>
            <div className="mt-1.5 text-[13px] text-ink-soft">
              <span className="num font-semibold text-ink">{gbp(t.price_per_book)}</span> per book · {gbp(t.total_inc_vat)} inc VAT
              {Number(t.vat) === 0 && ' (no VAT on export shipping)'}
            </div>
          </div>
          <div className="flex gap-6">
            <Stat label="Setup per book" value={gbp(t.setup_per_book)} />
            <Stat label="Margin" value={`${dec(t.margin_pct)}%`} sub={gbp(t.margin)} tone={result.margin_below_floor ? 'alert' : undefined} />
            {lt && <Stat label="Lead time" value={`${lt.lead_time_days} days`} sub={`${lt.working_days_available} working days available`} tone={lt.shortfall_days > 0 ? 'alert' : 'ok'} />}
          </div>
        </div>
        <div className="mt-4">
          <CostBar totals={t} />
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px] text-ink-soft">
          <Badge tone="neutral">rules v{result.rules_version}</Badge>
          <Badge tone="neutral">rates v{result.rates_version}</Badge>
          <Badge tone="neutral" title="Complexity factor multiplies labour minutes">complexity ×{dec(result.complexity_factor)}</Badge>
          {Number(result.labour_multiplier) !== 1 && <Badge tone="ok">volume break ×{dec(result.labour_multiplier)}</Badge>}
          <span className="ml-auto flex items-center gap-1">
            <CalendarClock size={13} aria-hidden /> Valid until {dateGB(result.validity_date)}
          </span>
        </div>
      </Card>

      {result.rules_applied.length > 0 && (
        <Card title={`Rules applied (${result.rules_applied.length})`}>
          <RulesPanel result={result} />
        </Card>
      )}

      <Card
        title="How the price is built"
        actions={
          !readOnly && (
            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={() => onOverride({ target: 'margin_pct', label: 'Margin %', current: dec(t.margin_pct), unit: 'pct' })}
                className={clsx('rounded-md px-2 py-1 text-[12px] font-medium ring-1', ovTargets.has('margin_pct') ? 'bg-[#f4e7d8] text-clay ring-clay/30' : 'text-ink-soft ring-thread hover:bg-linen')}
              >
                Override margin
              </button>
              <button
                type="button"
                onClick={() => onOverride({ target: 'total', label: 'Quote total', current: t.subtotal_ex_vat, unit: 'gbp' })}
                className={clsx('rounded-md px-2 py-1 text-[12px] font-medium ring-1', ovTargets.has('total') ? 'bg-[#f4e7d8] text-clay ring-clay/30' : 'text-ink-soft ring-thread hover:bg-linen')}
              >
                Override total
              </button>
            </div>
          )
        }
      >
        <div className="-mx-4 -my-4 overflow-x-auto">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Quote lines with quantity, unit cost, total and, under each line, the rates and rules it comes from</caption>
            <thead>
              <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                <th scope="col" className="py-2 pl-4 font-medium">Line</th>
                <th scope="col" className="py-2 text-right font-medium">Qty</th>
                <th scope="col" className="py-2 text-right font-medium">Unit</th>
                <th scope="col" className="py-2 pr-2 text-right font-medium">Total</th>
                {!readOnly && <th scope="col" className="w-10 py-2 pr-3"><span className="sr-only">Override</span></th>}
              </tr>
            </thead>
            <tbody>
              {byCat.map(({ c, lines }) => {
                const sub = lines.reduce((n, l) => n + Number(l.total), 0)
                return (
                  <Fragment key={c}>
                    <tr className="bg-paper/70">
                      <th scope="rowgroup" colSpan={3} className="py-1.5 pl-4 text-left text-[12px] font-semibold">
                        <span className="mr-1.5 inline-block h-2 w-2 rounded-sm align-middle" style={{ background: CATEGORY_COLOUR[c] }} aria-hidden />
                        {CATEGORY_LABEL[c]}
                      </th>
                      <td className="num py-1.5 pr-2 text-right text-[12px] font-semibold">{gbp(sub)}</td>
                      {!readOnly && <td />}
                    </tr>
                    {lines.map((l) => (
                      <tr key={l.id} className="group border-b border-linen/70 last:border-0 hover:bg-paper/50" data-line={l.id}>
                        <td className="py-1.5 pl-4">
                          <span className={clsx(l.overridden && 'font-medium text-clay')}>{l.description}</span>
                          {l.overridden && l.override_reason && <div className="text-[11px] text-clay">Override: {l.override_reason}</div>}
                          <div className="mt-0.5">
                            <SourceChips sources={l.sources} />
                          </div>
                        </td>
                        <td className="num py-1.5 pl-2 text-right whitespace-nowrap text-ink-soft">{l.unit === '%' || l.unit === '% of labour' ? '' : `${dec(l.quantity)} ${l.unit}`}</td>
                        <td className="num py-1.5 pl-2 text-right whitespace-nowrap text-ink-soft">{l.unit === '%' || l.unit === '% of labour' ? `${dec(l.quantity)}%` : gbp(l.unit_cost)}</td>
                        <td className="num py-1.5 pr-2 pl-2 text-right font-medium whitespace-nowrap">
                          {l.overridden && l.original_total && <span className="mr-1.5 text-[11.5px] font-normal text-ink-soft line-through">{gbp(l.original_total)}</span>}
                          {gbp(l.total)}
                        </td>
                        {!readOnly && (
                          <td className="py-1.5 pr-3 text-right">
                            {!['margin', 'price_override'].includes(l.id) && (
                              <button
                                type="button"
                                onClick={() => onOverride(lineTarget(l))}
                                aria-label={`Override ${l.description}`}
                                className={clsx('rounded p-1 hover:bg-linen', ovTargets.has(l.id) ? 'text-clay' : 'text-ink-soft/40 group-hover:text-ink-soft focus:text-ink-soft')}
                              >
                                <PencilLine size={14} />
                              </button>
                            )}
                          </td>
                        )}
                      </tr>
                    ))}
                  </Fragment>
                )
              })}
            </tbody>
            <tfoot className="border-t border-thread text-[13px]">
              {[
                ['Subtotal ex VAT', t.subtotal_ex_vat],
                [`VAT ${dec(t.vat_pct)}%`, t.vat],
                ['Total inc VAT', t.total_inc_vat],
              ].map(([k, v], i) => (
                <tr key={k} className={i === 2 ? 'font-semibold' : ''}>
                  <th scope="row" colSpan={3} className="py-1 pl-4 text-left font-medium">
                    {k}
                  </th>
                  <td className="num py-1 pr-2 text-right">{gbp(v)}</td>
                  {!readOnly && <td />}
                </tr>
              ))}
            </tfoot>
          </table>
        </div>
      </Card>
    </div>
  )
}
