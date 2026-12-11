import { useState } from 'react'
import type { Totals } from '../api/types'
import { CATEGORY_COLOUR, CATEGORY_LABEL, gbp } from '../lib/format'

const ORDER = ['materials', 'labour', 'machine', 'setup', 'adjustments', 'margin', 'shipping'] as const

/** One stacked bar of where the money goes. Legend carries the values, so colour is never the only cue. */
export function CostBar({ totals }: { totals: Totals }) {
  const [hover, setHover] = useState<string | null>(null)
  const parts = ORDER.map((k) => ({ key: k, value: Math.max(0, Number((totals as any)[k])) })).filter((p) => p.value > 0)
  const sum = parts.reduce((n, p) => n + p.value, 0) || 1
  return (
    <figure aria-label="Where the price goes">
      <div className="relative flex h-5 w-full gap-[2px]" role="img" aria-label={parts.map((p) => `${CATEGORY_LABEL[p.key]} ${gbp(p.value)}`).join(', ')}>
        {parts.map((p, i) => (
          <div
            key={p.key}
            onMouseEnter={() => setHover(p.key)}
            onMouseLeave={() => setHover(null)}
            className="h-full transition-opacity"
            style={{
              width: `${(p.value / sum) * 100}%`,
              background: CATEGORY_COLOUR[p.key],
              borderRadius: `${i === 0 ? 4 : 0}px ${i === parts.length - 1 ? 4 : 0}px ${i === parts.length - 1 ? 4 : 0}px ${i === 0 ? 4 : 0}px`,
              opacity: hover && hover !== p.key ? 0.35 : 1,
              minWidth: 3,
            }}
          />
        ))}
      </div>
      <figcaption className="mt-2.5 grid grid-cols-2 gap-x-6 gap-y-1">
        {parts.map((p) => (
          <div
            key={p.key}
            onMouseEnter={() => setHover(p.key)}
            onMouseLeave={() => setHover(null)}
            className={`flex items-center gap-1.5 text-[12px] ${hover && hover !== p.key ? 'opacity-50' : ''}`}
          >
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: CATEGORY_COLOUR[p.key] }} aria-hidden />
            <span className="text-ink-soft">{CATEGORY_LABEL[p.key]}</span>
            <span className="num ml-auto font-medium text-ink">{gbp(p.value, true)}</span>
            <span className="num w-8 text-right text-ink-soft">{Math.round((p.value / sum) * 100)}%</span>
          </div>
        ))}
      </figcaption>
    </figure>
  )
}
