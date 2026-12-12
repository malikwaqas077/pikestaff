import clsx from 'clsx'
import { AlertOctagon, AlertTriangle, CalendarClock, ChevronRight, Info, PencilLine } from 'lucide-react'
import { Fragment, useState } from 'react'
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

/** CFG-05: quantities the engine works out, updated as the designer types. One quiet line. */
export function DerivedStrip({ derived }: { derived: Record<string, any> }) {
  if (!derived || derived.distinct_swatches === undefined) return null
  const metres = Object.values((derived.fabric_metres ?? {}) as Record<string, string>).reduce((n, v) => n + Number(v), 0)
  // [short label, full meaning, value]
  const items: [string, string, string][] = [
    ['Swatches', 'Distinct swatches', String(derived.distinct_swatches)],
    ['Per page', 'Swatches per page', String(derived.swatches_per_page ?? '–')],
    ['Pages', 'Pages per book', String(derived.pages_per_book ?? '–')],
    ['Volumes', 'Volumes per set', String(derived.volumes ?? 1)],
    ['Fabric', 'Fabric needed', metres ? `${metres.toFixed(1)} m` : '–'],
    ['Weight', 'Shipping weight', derived.total_weight_kg ? `${Number(derived.total_weight_kg).toFixed(1)} kg` : '–'],
  ]
  return (
    <dl className="grid grid-cols-3 gap-x-3 gap-y-2 rounded-lg bg-paper/70 px-3 py-2.5 sm:grid-cols-6" aria-label="Derived quantities" data-testid="derived">
      {items.map(([k, full, v]) => (
        <div key={k} className="flex min-w-0 flex-col" title={full}>
          <dt className="text-[11px] text-ink-soft">
            {k}
            <span className="sr-only"> ({full})</span>
          </dt>
          <dd className="num text-[14px] font-semibold">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/** The headline: total, the three numbers a designer checks, where the money goes, and what was worked out. */
export function QuoteSummary({ result, pending }: { result: QuoteResult; pending?: boolean }) {
  const t = result.totals
  if (!result.ok || !t) {
    return (
      <Card title="Cannot be quoted yet" className="border-alert/40">
        <p className="mb-3 text-[13px] text-ink-soft">This combination breaks a rule. Change the highlighted options and the price will appear.</p>
        <RulesPanel result={result} />
      </Card>
    )
  }
  const lt = result.lead_time
  return (
    <section aria-label="Quote total" className={clsx('rounded-xl border border-thread bg-white p-5 shadow-[0_1px_0_rgba(31,42,68,0.04)] transition-opacity', pending && 'opacity-70')}>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div>
          <div className="text-[11.5px] font-medium tracking-wide text-ink-soft uppercase">Quote total, ex VAT</div>
          <div className="num font-serif text-[44px] leading-none font-semibold tracking-tight" data-testid="total-ex-vat">
            {gbp(t.subtotal_ex_vat)}
          </div>
          <div className="mt-1.5 text-[13px] text-ink-soft">
            <span className="num font-semibold text-ink">{gbp(t.price_per_book)}</span> per book · {gbp(t.total_inc_vat)} inc VAT
            {Number(t.vat) === 0 && ' (no VAT on export shipping)'}
          </div>
        </div>
        <div className="flex gap-6">
          {lt && <Stat label="Lead time" value={`${lt.lead_time_days} days`} sub={`${lt.working_days_available} working days available`} tone={lt.shortfall_days > 0 ? 'alert' : 'ok'} />}
          <Stat label="Margin" value={`${dec(t.margin_pct)}%`} sub={gbp(t.margin)} tone={result.margin_below_floor ? 'alert' : undefined} />
          <Stat label="Setup / book" value={gbp(t.setup_per_book)} />
        </div>
      </div>
      <div className="mt-5">
        <CostBar totals={t} />
      </div>
      {result.derived && (
        <div className="mt-4">
          <DerivedStrip derived={result.derived} />
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[12px] text-ink-soft">
        <Badge tone="neutral">rules v{result.rules_version}</Badge>
        <Badge tone="neutral">rates v{result.rates_version}</Badge>
        <Badge tone="neutral" title="Complexity factor multiplies labour minutes">complexity ×{dec(result.complexity_factor)}</Badge>
        {Number(result.labour_multiplier) !== 1 && <Badge tone="ok">volume break ×{dec(result.labour_multiplier)}</Badge>}
        <span className="ml-auto flex items-center gap-1">
          <CalendarClock size={13} aria-hidden /> Valid until {dateGB(result.validity_date)}
        </span>
      </div>
    </section>
  )
}

/**
 * The line-by-line build-up. Each cost group shows its subtotal; open a group to see its lines,
 * the rates and rules each line comes from, and the per-line override.
 */
export function PriceTable({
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
  const ovTargets = new Set(overrides.map((o) => o.target))
  const byCat = ORDER.map((c) => ({ c, lines: result.lines.filter((l) => l.category === c) })).filter((g) => g.lines.length)
  const [open, setOpen] = useState<Record<string, boolean>>({})
  if (!result.ok || !t) return <p className="text-[13px] text-ink-soft">No price while a rule blocks this quote.</p>
  const isOpen = (c: string, lines: QuoteLine[]) => open[c] ?? lines.some((l) => l.overridden)
  const allOpen = byCat.every(({ c, lines }) => isOpen(c, lines))
  const lineTarget = (l: QuoteLine): OverrideTarget => ({ target: l.id, label: l.description, current: l.original_total ?? l.total, unit: 'gbp' })
  const cols = readOnly ? 4 : 5

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-serif text-[15px] font-semibold">How the price is built</h2>
        <button
          type="button"
          onClick={() => setOpen(Object.fromEntries(byCat.map(({ c }) => [c, !allOpen])))}
          className="text-[12px] text-ink-soft underline decoration-thread underline-offset-2 hover:text-ink"
        >
          {allOpen ? 'Collapse all' : 'Show every line'}
        </button>
        {!readOnly && (
          <div className="ml-auto flex gap-1.5">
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
        )}
      </div>
      <div className="-mx-4 overflow-x-auto">
        <table className="w-full text-[13px]">
          <caption className="sr-only">Quote lines grouped by cost type, with quantity, unit cost, total and, under each line, the rates and rules it comes from</caption>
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
              const o = isOpen(c, lines)
              const share = Number(t.subtotal_ex_vat) ? Math.round((sub / Number(t.subtotal_ex_vat)) * 100) : 0
              return (
                <Fragment key={c}>
                  <tr className="border-b border-linen/70">
                    <th scope="rowgroup" colSpan={3} className="p-0 text-left font-semibold">
                      <button
                        type="button"
                        aria-expanded={o}
                        onClick={() => setOpen({ ...open, [c]: !o })}
                        className="flex w-full items-center gap-2 py-2 pl-3 text-left text-[13px] hover:bg-paper/60"
                      >
                        <ChevronRight size={14} className={clsx('shrink-0 text-ink-soft transition-transform', o && 'rotate-90')} aria-hidden />
                        <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: CATEGORY_COLOUR[c] }} aria-hidden />
                        {CATEGORY_LABEL[c]}
                        <span className="text-[11.5px] font-normal text-ink-soft">
                          {lines.length} line{lines.length === 1 ? '' : 's'} · {share}%
                        </span>
                        {lines.some((l) => l.overridden) && <Badge tone="clay">overridden</Badge>}
                      </button>
                    </th>
                    <td className="num py-2 pr-2 text-right font-semibold">{gbp(sub)}</td>
                    {!readOnly && <td />}
                  </tr>
                  {lines.map((l) => (
                    <tr key={l.id} hidden={!o} className="group border-b border-linen/50 bg-paper/30 hover:bg-paper/60" data-line={l.id}>
                      <td className="py-1.5 pl-10">
                        <span className={clsx(l.overridden && 'font-medium text-clay')}>{l.description}</span>
                        {l.overridden && l.override_reason && <div className="text-[11px] text-clay">Override: {l.override_reason}</div>}
                        <div className="mt-0.5">
                          <SourceChips sources={l.sources} />
                        </div>
                      </td>
                      <td className="num py-1.5 pl-2 text-right whitespace-nowrap text-ink-soft">{l.unit === '%' || l.unit === '% of labour' ? '' : `${dec(l.quantity)} ${l.unit}`}</td>
                      <td className="num py-1.5 pl-2 text-right whitespace-nowrap text-ink-soft">{l.unit === '%' || l.unit === '% of labour' ? `${dec(l.quantity)}%` : gbp(l.unit_cost)}</td>
                      <td className="num py-1.5 pr-2 pl-2 text-right whitespace-nowrap">
                        {l.overridden && l.original_total && <span className="mr-1.5 text-[11.5px] text-ink-soft line-through">{gbp(l.original_total)}</span>}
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
          <tfoot className="text-[13px]">
            {[
              ['Subtotal ex VAT', t.subtotal_ex_vat],
              [`VAT ${dec(t.vat_pct)}%`, t.vat],
              ['Total inc VAT', t.total_inc_vat],
            ].map(([k, v], i) => (
              <tr key={k} className={clsx(i === 0 && 'border-t border-thread', i === 2 && 'font-semibold')}>
                <th scope="row" colSpan={3} className="py-1 pl-4 text-left font-medium">
                  {k}
                </th>
                <td className="num py-1 pr-2 text-right">{gbp(v)}</td>
                {cols === 5 && <td />}
              </tr>
            ))}
          </tfoot>
        </table>
      </div>
    </div>
  )
}
