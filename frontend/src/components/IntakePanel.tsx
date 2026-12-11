import { useMutation, useQuery } from '@tanstack/react-query'
import { ChevronDown, Mail, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { get, post } from '../api/client'
import type { IntakeResponse } from '../api/types'
import { useSession } from '../lib/session'
import { Badge, Button, Spinner } from './ui'

/** AI-01: paste a customer email, get a draft spec. The designer checks every field before pricing. */
export function IntakePanel({ onResult }: { onResult: (r: IntakeResponse) => void }) {
  const { meta } = useSession()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const samples = useQuery({ queryKey: ['intake-samples'], queryFn: () => get<{ key: string; title: string; text: string }[]>('intake/samples'), enabled: open })
  const run = useMutation({ mutationFn: (t: string) => post<IntakeResponse>('intake', { text: t }), onSuccess: (r) => r.available && onResult(r) })
  const r = run.data

  return (
    <section className="rounded-xl border border-[#f1d9a6] bg-gradient-to-br from-[#fffaf0] to-white">
      <h2>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left"
        >
          <Sparkles size={17} className="text-amber-ai" aria-hidden />
          <span className="font-serif text-[15px] font-semibold">Start from a customer email</span>
          <Badge tone="ai">AI draft</Badge>
          <span className="hidden text-[12.5px] text-ink-soft md:inline">Paste an enquiry, check the fields it fills, then price.</span>
          <ChevronDown size={16} className={`ml-auto text-ink-soft transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </h2>
      {open && (
        <div className="border-t border-[#f1d9a6] px-4 pt-3 pb-4">
          {meta && !meta.ai_available && (
            <p className="mb-2 rounded-md bg-warn-soft px-3 py-2 text-[12.5px] text-warn">AI intake is switched off on this server (no API key). Fill the form by hand; everything else works.</p>
          )}
          <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[12px] text-ink-soft">
            <Mail size={13} aria-hidden /> Try a synthetic enquiry:
            {samples.data?.map((s) => (
              <button key={s.key} type="button" onClick={() => setText(s.text)} className="rounded-full bg-white px-2 py-0.5 text-[12px] font-medium text-ink ring-1 ring-thread hover:bg-linen">
                {s.title}
              </button>
            ))}
          </div>
          <label htmlFor="intake-text" className="sr-only">
            Customer email
          </label>
          <textarea
            id="intake-text"
            rows={7}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Paste the customer's email here. It is sent to the model once and is not stored."
            className="w-full rounded-md border border-thread bg-white px-3 py-2 font-mono text-[12.5px] leading-relaxed"
          />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Button type="button" variant="clay" disabled={text.trim().length < 10 || run.isPending} onClick={() => run.mutate(text)}>
              <Sparkles size={15} /> Draft the spec
            </Button>
            {run.isPending && <Spinner label="Reading the email…" />}
            <span className="text-[11.5px] text-ink-soft">
              The model only fills spec fields. It never sets prices; the rules engine does that. {meta?.ai_model && `Model: ${meta.ai_model}.`}
            </span>
          </div>
          {r && !r.available && <p className="mt-3 rounded-md bg-warn-soft px-3 py-2 text-[13px] text-warn" role="status">{r.message}</p>}
          {r?.available && (
            <div className="mt-3 grid gap-3 md:grid-cols-2" role="status">
              <div className="rounded-md bg-white p-3 ring-1 ring-thread">
                <div className="mb-1 text-[12.5px] font-semibold">Filled {Object.keys(r.spec).length} fields</div>
                <p className="text-[12px] text-ink-soft">
                  Fields marked <Badge tone="ai">AI · medium</Badge> or <Badge tone="ai">AI · low</Badge> need checking. Hover a badge to see the words it came from.
                </p>
                {r.dropped.length > 0 && (
                  <p className="mt-2 text-[12px] text-ink-soft">
                    Ignored {r.dropped.length} value{r.dropped.length > 1 ? 's' : ''} that did not match a valid option: {r.dropped.join('; ')}
                  </p>
                )}
              </div>
              <div className="rounded-md bg-white p-3 ring-1 ring-thread">
                <div className="mb-1 text-[12.5px] font-semibold">Ask the customer</div>
                {r.ask_customer.length ? (
                  <ul className="list-disc pl-4 text-[12.5px]">
                    {r.ask_customer.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[12px] text-ink-soft">Nothing missing.</p>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
