import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Sparkles, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { post } from '../api/client'
import type { Flag, Similar } from '../api/types'
import { dateGB, gbp } from '../lib/format'
import { Badge, Button, Card, Modal, StatusBadge } from './ui'

/** AI-02: unusual order flags. Advisory only: they never block a quote. */
export function FlagsPanel({ flags, quoteId, reviews, bare }: { flags: Flag[]; quoteId?: number; reviews?: Record<string, { status: string; note: string; user: string }>; bare?: boolean }) {
  const qc = useQueryClient()
  const [checking, setChecking] = useState<Flag | null>(null)
  const [note, setNote] = useState('')
  const mark = useMutation({
    mutationFn: () => post(`quotes/${quoteId}/flags/${checking!.code}/check`, { note }),
    onSuccess: () => {
      setChecking(null)
      setNote('')
      qc.invalidateQueries({ queryKey: ['quote', String(quoteId)] })
    },
  })
  if (!flags.length) return bare ? <p className="text-[13px] text-ink-soft">Nothing unusual about this order compared with past quotes.</p> : null
  const Wrap = bare ? BareWrap : Card
  return (
    <Wrap title={<span className="flex items-center gap-2">Worth a second look <Badge tone="ai">AI check</Badge></span>}>
      <ul className="flex flex-col gap-2">
        {flags.map((f) => {
          const rv = reviews?.[f.code]
          return (
            <li key={f.code} className="rounded-md border border-[#f1d9a6] bg-[#fffaf0] px-3 py-2">
              <div className="flex items-start gap-2">
                <TrendingUp size={15} className="mt-0.5 shrink-0 text-amber-ai" aria-hidden />
                <div className="flex-1">
                  <div className="text-[13px] font-semibold">{f.title}</div>
                  <p className="text-[12.5px] text-ink-soft">{f.message}</p>
                  {f.kind === 'statistical' && f.n && <p className="mt-0.5 text-[11px] text-ink-soft/80">Robust z-score {f.z?.toFixed(1)} against {f.n} similar past quotes.</p>}
                  {rv && (
                    <p className="mt-1 flex items-center gap-1 text-[12px] text-moss">
                      <CheckCircle2 size={13} aria-hidden /> Checked by {rv.user}
                      {rv.note && `: ${rv.note}`}
                    </p>
                  )}
                </div>
                {quoteId && !rv && (
                  <Button size="sm" variant="secondary" onClick={() => setChecking(f)}>
                    Checked, OK
                  </Button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
      {!quoteId && <p className="mt-2 text-[11.5px] text-ink-soft">Save the quote to record that a flag was checked.</p>}
      <Modal open={!!checking} onClose={() => setChecking(null)} title="Mark flag as checked">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            mark.mutate()
          }}
          className="flex flex-col gap-3"
        >
          <p className="text-[13px]">{checking?.message}</p>
          <label className="text-[12.5px] font-medium text-ink-soft" htmlFor="flag-note">
            Note (optional)
          </label>
          <textarea id="flag-note" rows={2} value={note} onChange={(e) => setNote(e.target.value)} className="rounded-md border border-thread px-2.5 py-2 text-sm" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setChecking(null)}>
              Cancel
            </Button>
            <Button type="submit">Record as checked</Button>
          </div>
        </form>
      </Modal>
    </Wrap>
  )
}

/** Panel content without the card chrome, for use inside a tab. The title becomes a small heading. */
function BareWrap({ title, children }: { title?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div>
      {title && <h2 className="mb-2.5 font-serif text-[15px] font-semibold">{title}</h2>}
      {children}
    </div>
  )
}

/** AI-04: the three most similar past quotes. */
export function SimilarPanel({ similar, bare }: { similar: Similar[]; bare?: boolean }) {
  if (!similar.length) return bare ? <p className="text-[13px] text-ink-soft">No similar past quotes yet.</p> : null
  const Wrap = bare ? BareWrap : Card
  return (
    <Wrap title={<span className="flex items-center gap-2">Similar past quotes <Sparkles size={14} className="text-amber-ai" aria-hidden /></span>}>
      <ul className="flex flex-col divide-y divide-linen">
        {similar.map((s) => (
          <li key={s.id} className="py-2 first:pt-0 last:pb-0">
            <Link to={`/quotes/${s.id}`} className="group flex items-center gap-3 rounded">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-[13px]">
                  <span className="font-mono text-[12px] text-ink-soft">{s.number}</span>
                  <StatusBadge status={s.status} />
                  <span className="text-[11px] text-ink-soft">{dateGB(s.date)}</span>
                </div>
                <div className="truncate text-[13px] font-medium group-hover:underline">{s.customer}</div>
                <div className="text-[11.5px] text-ink-soft">
                  {s.books} books · {s.distinct_swatches} swatches · {s.outcome}
                </div>
              </div>
              <div className="text-right">
                <div className="num text-[14px] font-semibold">{gbp(s.price_per_book)}</div>
                <div className="text-[11px] text-ink-soft">per book</div>
                <div className="num text-[11px] text-ink-soft">{Math.round(s.similarity * 100)}% match</div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </Wrap>
  )
}
