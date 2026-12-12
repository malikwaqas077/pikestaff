import { useMutation, useQuery } from '@tanstack/react-query'
import { AlertTriangle, Check, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { get, post } from '../api/client'
import type { Option, Rule } from '../api/types'
import { gbp } from '../lib/format'
import { toText } from '../lib/logic'
import { Badge, Button, Card } from './ui'

type Tried = {
  quotes: number
  applies: number
  blocks: number
  repriced: number
  examples: { id: number; number: string; customer: string; outcome: string; message: string; delta: string | null }[]
}
type Drafted = {
  model: string
  prompt: string
  rule: Rule
  explanation: string
  assumptions: string[]
  needs: string[]
  error: string | null
  tried: Tried | null
}
type Failed = { error: string; unavailable?: boolean }

const TYPE_LABEL: Record<string, string> = { constraint: 'Blocks or limits', warning: 'Warning', derivation: 'Sets a flag', pricing_modifier: 'Changes the price' }

/**
 * Describe a rule in plain English; the AI drafts it, the engine reads it back, and it is
 * tried on the saved quotes. Only "Yes, this is right" moves it into the rule editor, and the
 * draft still needs the impact check and someone else's approval before it is live.
 */
export function DescribeRule({ options, taken, effectText, onAccept }: { options: Record<string, Option[]>; taken: string[]; effectText: (r: Rule) => string; onAccept: (r: Rule) => void }) {
  const [text, setText] = useState('')
  const [feedback, setFeedback] = useState('')
  const [correcting, setCorrecting] = useState(false)
  const [result, setResult] = useState<Drafted | Failed | null>(null)
  const examples = useQuery({ queryKey: ['describe-examples'], queryFn: () => get<string[]>('rules/describe/examples') })

  const draft = useMutation({
    mutationFn: (body: { text: string; previous?: Rule; feedback?: string }) => post<Drafted | Failed>('rules/describe', { ...body, taken }),
    onSuccess: (r) => {
      setResult(r)
      setCorrecting(false)
      setFeedback('')
    },
  })
  const drafted = result && 'rule' in result ? result : null
  const reset = () => {
    setResult(null)
    setCorrecting(false)
    setFeedback('')
  }

  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          <Sparkles size={15} className="text-amber-ai" aria-hidden /> Describe a rule in plain English
        </span>
      }
    >
      <div className="grid gap-3">
        <p className="text-[13px] text-ink-soft">
          Say what should happen, as you would to a colleague. The AI drafts the rule, the engine reads it back to you and tries it on the saved quotes. Nothing changes until you confirm
          it, save the draft and someone else approves it.
        </p>
        <label className="grid gap-1 text-[13px]">
          <span className="font-medium">What should the rule do?</span>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={2}
            maxLength={2000}
            placeholder="e.g. Waterfalls can't be made in A3, block them"
            className="rounded-lg border border-thread bg-paper px-3 py-2 text-[14px] focus:border-ink focus:outline-none"
          />
        </label>
        {!!examples.data?.length && (
          <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
            <span className="text-ink-soft">Try:</span>
            {examples.data.map((e) => (
              <button key={e} type="button" onClick={() => setText(e)} className="max-w-full truncate rounded-full border border-thread px-2.5 py-1 text-left hover:bg-linen" title={e}>
                {e.length > 70 ? e.slice(0, 68) + '…' : e}
              </button>
            ))}
          </div>
        )}
        <div className="flex gap-2">
          <Button disabled={text.trim().length < 3 || draft.isPending} onClick={() => draft.mutate({ text: text.trim() })}>
            <Sparkles size={14} /> {draft.isPending && !correcting ? 'Drafting…' : 'Draft the rule'}
          </Button>
          {result && (
            <Button variant="ghost" onClick={reset}>
              Clear
            </Button>
          )}
        </div>
        {draft.error && <p role="alert" className="text-sm text-alert">{draft.error.message}</p>}
        {result && !drafted && (
          <p role="alert" className="rounded-lg bg-warn-soft p-3 text-sm text-warn">
            {result.error}
          </p>
        )}

        {drafted && (
          <section aria-label="Drafted rule" className="grid gap-3 rounded-xl border border-amber-ai/40 bg-[#fffaf0] p-4">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-serif text-[16px] font-semibold">Is this what you meant?</h3>
              <Badge tone="neutral">{drafted.rule.id}</Badge>
              <Badge tone="clay">{TYPE_LABEL[drafted.rule.type] ?? drafted.rule.type}</Badge>
              <span className="ml-auto text-[11.5px] text-ink-soft">
                AI draft · {drafted.model} · {drafted.prompt}
              </span>
            </div>

            <div className="rounded-lg bg-white p-3">
              <p className="text-[12px] font-semibold tracking-wide text-ink-soft uppercase">How the engine reads it</p>
              <p className="mt-1 text-[15px] font-medium">{drafted.rule.name}</p>
              <p className="mt-1 text-[14px]">
                <span className="text-ink-soft">If</span> {toText(drafted.rule.condition, options)} <span className="text-ink-soft">then</span> {effectText(drafted.rule)}.
              </p>
              <p className="mt-1 text-[13px] text-ink-soft italic">The designer sees: “{drafted.rule.message}”</p>
            </div>

            <p className="text-[13px]">
              <span className="font-medium">AI's explanation: </span>
              {drafted.explanation}
            </p>
            {!!drafted.assumptions.length && (
              <div className="text-[13px]">
                <p className="font-medium">Check these assumptions</p>
                <ul className="mt-1 list-disc pl-5 text-ink-soft">
                  {drafted.assumptions.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </div>
            )}
            {(drafted.error || drafted.needs.length > 0) && (
              <div role="alert" className="flex gap-2 rounded-lg bg-alert-soft p-3 text-[13px] text-alert">
                <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
                <div>
                  {drafted.error && <p className="font-medium">{drafted.error}</p>}
                  {drafted.needs.map((n) => (
                    <p key={n}>Missing: {n}</p>
                  ))}
                </div>
              </div>
            )}

            {drafted.tried && (
              <div className="rounded-lg bg-white p-3 text-[13px]">
                <p>
                  <span className="font-medium">Tried on {drafted.tried.quotes} saved quotes:</span> it applies to <strong>{drafted.tried.applies}</strong>
                  {drafted.tried.blocks > 0 && (
                    <>
                      , blocks <strong>{drafted.tried.blocks}</strong>
                    </>
                  )}
                  {drafted.tried.repriced > 0 && (
                    <>
                      , changes the price of <strong>{drafted.tried.repriced}</strong>
                    </>
                  )}
                  .{drafted.tried.applies === 0 && ' If you expected it to catch some of them, the condition may be too narrow.'}
                </p>
                {!!drafted.tried.examples.length && (
                  <ul className="mt-2 grid gap-1 text-[12.5px]">
                    {drafted.tried.examples.map((x) => (
                      <li key={x.id} className="flex flex-wrap gap-x-2">
                        <Link to={`/quotes/${x.id}`} className="font-mono underline">
                          {x.number}
                        </Link>
                        <span className="text-ink-soft">{x.customer}</span>
                        <Badge tone={x.outcome === 'blocked' ? 'alert' : x.outcome === 'price changes' ? 'clay' : 'warn'}>{x.outcome}</Badge>
                        {x.delta && <span className="num">{gbp(x.delta)}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {correcting ? (
              <div className="grid gap-2">
                <label className="grid gap-1 text-[13px]">
                  <span className="font-medium">What should change?</span>
                  <textarea
                    autoFocus
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    rows={2}
                    maxLength={2000}
                    placeholder="e.g. It should also apply to A4, not just A3"
                    className="rounded-lg border border-thread bg-white px-3 py-2 text-[14px] focus:border-ink focus:outline-none"
                  />
                </label>
                <div className="flex gap-2">
                  <Button disabled={!feedback.trim() || draft.isPending} onClick={() => draft.mutate({ text: text.trim(), previous: drafted.rule, feedback: feedback.trim() })}>
                    <Sparkles size={14} /> {draft.isPending ? 'Redrafting…' : 'Redraft'}
                  </Button>
                  <Button variant="ghost" onClick={() => setCorrecting(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={!!drafted.error}
                  title={drafted.error ? 'Fix the problem above first' : undefined}
                  onClick={() => {
                    onAccept(drafted.rule)
                    reset()
                    setText('')
                  }}
                >
                  <Check size={14} /> Yes, this is right
                </Button>
                <Button variant="secondary" onClick={() => setCorrecting(true)}>
                  Not quite, change it
                </Button>
                <Button variant="ghost" onClick={reset}>
                  <X size={14} /> Discard
                </Button>
              </div>
            )}
          </section>
        )}
      </div>
    </Card>
  )
}
