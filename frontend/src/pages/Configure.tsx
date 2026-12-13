import { PriceCheck } from '../components/PriceCheck'
import { Alternatives } from '../components/Alternatives'
import { JobActuals } from '../components/Actuals'
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, CheckCheck, Copy, FilePlus2, FileText, History as HistoryIcon, RotateCcw, Save, Send, ShieldAlert, ShieldCheck, UserCheck } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ApiError, get, post, put } from '../api/client'
import type { Origin, ApprovalCheck, IntakeField, IntakeResponse, Override, PriceResponse, QuoteFull, QuoteSpec } from '../api/types'
import { FlagsPanel, SimilarPanel } from '../components/InsightPanels'
import { IntakePanel } from '../components/IntakePanel'
import { OverrideModal, type OverrideTarget } from '../components/OverrideModal'
import { PriceTable, QuoteSummary, RulesPanel } from '../components/QuoteBreakdown'
import { SpecFormFields } from '../components/SpecFormFields'
import { Badge, Button, ErrorList, Field, inputCls, Modal, Spinner, StatusBadge, Tabs } from '../components/ui'
import { dateGB, gbp, signedGbp } from '../lib/format'
import { useSession } from '../lib/session'
import { useMarkReviewed } from '../components/NewRequests'
import { defaultSpec, fromSpec, mergeIntake, type SpecForm, specSchema, toSpec } from '../lib/spec'

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

/** Disallowed option keys for the current spec, from the live disallow rules (e.g. eco build). */
function disallowedFor(spec: Partial<SpecForm>, disallow: { field: string; values: string[]; when: any }[] | undefined) {
  const out: Record<string, string[]> = {}
  for (const d of disallow ?? []) {
    const w = d.when
    let applies = false
    if (w && typeof w === 'object' && 'var' in w) applies = !!(spec as any)[String(w.var).replace('spec.', '')]
    else if (w && w['==']) {
      const [a, b] = w['==']
      applies = (spec as any)[String(a.var).replace('spec.', '')] === b
    }
    if (applies) out[d.field] = [...(out[d.field] ?? []), ...d.values]
  }
  return out
}

export function Configure() {
  const { id } = useParams()
  const demoSpec = useLocation().state?.demoSpec as QuoteSpec | undefined
  const nav = useNavigate()
  const qc = useQueryClient()
  const { meta, options, user } = useSession()
  const [overrides, setOverrides] = useState<Override[]>([])
  const [ovTarget, setOvTarget] = useState<OverrideTarget | null>(null)
  const [origin,setOrigin]=useState<Origin>()
  const [ai, setAi] = useState<Record<string, IntakeField | undefined>>({})
  const [aiFabrics, setAiFabrics] = useState<{ confidence: string; source: string; missing: string[] }[]>([])
  const [touched, setTouched] = useState(false)
  const [aiPending, setAiPending] = useState(false)
  const [saveErrors, setSaveErrors] = useState<string[]>([])
  const [lostOpen, setLostOpen] = useState(false)
  const [lostReason, setLostReason] = useState('')
  const [repriceOpen, setRepriceOpen] = useState(false)
  const loadedFor = useRef<string | null>(null)

  const form = useForm<SpecForm>({ resolver: zodResolver(specSchema) as any, mode: 'onChange', defaultValues: defaultSpec(meta?.today ?? new Date().toISOString().slice(0, 10)) })
  const { register, control, reset, formState, trigger } = form

  const example = useQuery({ queryKey: ['example-spec'], queryFn: () => get<QuoteSpec>('example-spec'), enabled: !id })
  const quote = useQuery({ queryKey: ['quote', id], queryFn: () => get<QuoteFull>(`quotes/${id}`), enabled: !!id })

  // Load the example (new quote) or the saved quote into the form once.
  useEffect(() => {
    const key = id ?? 'new'
    if (loadedFor.current === key) return
    if (id && quote.data) {
      reset(fromSpec(quote.data.spec))
      setOverrides(quote.data.overrides ?? [])
      setOrigin(undefined)
      setAiPending(false)
      setAi({})
      setAiFabrics([])
      setTouched(false)
      loadedFor.current = key
    } else if (!id && example.data) {
      setOrigin(undefined)
      setAiPending(false)
      reset(fromSpec(demoSpec ?? example.data))
      setOverrides([])
      setTouched(false)
      loadedFor.current = key
    }
  }, [id, quote.data, example.data, demoSpec, reset])

  const values = useWatch({ control }) as SpecForm
  const parsed = useMemo(() => specSchema.safeParse(values), [values])
  const specJson = parsed.success ? JSON.stringify(toSpec(parsed.data as SpecForm)) : null
  const debounced = useDebounced(specJson, 250)
  const ovKey = JSON.stringify(overrides)

  useEffect(() => {
    if (formState.isDirty) setTouched(true)
  }, [formState.isDirty])
  useEffect(() => {
    trigger()
  }, [debounced, trigger])

  const showStored = !!id && !!quote.data && !touched && ovKey === JSON.stringify(quote.data.overrides ?? [])

  const live = useQuery({
    queryKey: ['price', debounced, ovKey, id],
    queryFn: () => post<PriceResponse>('price', { spec: JSON.parse(debounced!), overrides, quote_id: id ? Number(id) : undefined }),
    enabled: !!debounced && !showStored && !aiPending,
    placeholderData: (prev) => prev,
  })

  const data: PriceResponse | undefined = showStored ? quote.data : live.data
  const result = data?.result

  const save = useMutation({
    mutationFn: async (status?: 'draft' | 'issued') => {
      if (!parsed.success) throw new ApiError(422, { errors: ['Fix the highlighted fields first.'] })
      const body = { origin:id?undefined:origin, spec: toSpec(parsed.data as SpecForm), overrides, status }
      return id ? put<QuoteFull>(`quotes/${id}`, body) : post<QuoteFull>('quotes', body)
    },
    onSuccess: (q) => {
      setSaveErrors([])
      qc.setQueryData(['quote', String(q.id)], q)
      qc.invalidateQueries({ queryKey: ['quotes'] }); qc.invalidateQueries({ queryKey: ['requests'] })
      loadedFor.current = null
      if (String(q.id) !== id) nav(`/quotes/${q.id}`)
      else {
        reset(fromSpec(q.spec))
        setOverrides(q.overrides)
        setTouched(false)
        loadedFor.current = String(q.id)
      }
    },
    onError: (e: any) => setSaveErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })

  // A flagged quote is saved as a draft, then sent to a manager. It cannot be issued until approved.
  const sendForApproval = useMutation({
    mutationFn: async () => {
      if (!parsed.success) throw new ApiError(422, { errors: ['Fix the highlighted fields first.'] })
      const body = { origin:id?undefined:origin, spec: toSpec(parsed.data as SpecForm), overrides, status: 'draft' }
      const saved = id ? await put<QuoteFull>(`quotes/${id}`, body) : await post<QuoteFull>('quotes', body)
      return post<QuoteFull>(`quotes/${saved.id}/request-approval`, { note: '' })
    },
    onSuccess: (q) => {
      setSaveErrors([])
      qc.setQueryData(['quote', String(q.id)], q)
      qc.invalidateQueries({ queryKey: ['quotes'] }); qc.invalidateQueries({ queryKey: ['requests'] })
      qc.invalidateQueries({ queryKey: ['approval-quotes'] })
      loadedFor.current = null
      if (String(q.id) !== id) nav(`/quotes/${q.id}`)
      else {
        reset(fromSpec(q.spec))
        setOverrides(q.overrides)
        setTouched(false)
        loadedFor.current = String(q.id)
      }
    },
    onError: (e: any) => setSaveErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })

  const setStatus = useMutation({
    mutationFn: (b: { status: string; lost_reason?: string }) => post(`quotes/${id}/status`, b),
    onSuccess: () => {
      setLostOpen(false)
      qc.invalidateQueries({ queryKey: ['quote', id] })
      qc.invalidateQueries({ queryKey: ['quotes'] }); qc.invalidateQueries({ queryKey: ['requests'] })
    },
    onError: (e: any) => setSaveErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })

  const duplicate = useMutation({
    mutationFn: () => post<QuoteFull>(`quotes/${id}/duplicate`),
    onSuccess: (q) => {
      loadedFor.current = null
      nav(`/quotes/${q.id}`)
    },
  })

  const reproduce = useQuery({
    queryKey: ['reproduce', id, quote.data?.updated_at],
    queryFn: () => get<{ identical: boolean; versions: { rules: number; rates: number }; stored_total: string; recalculated_total: string }>(`quotes/${id}/reproduce`),
    enabled: !!id && !!quote.data,
  })
  const reprice = useQuery({ queryKey: ['reprice', id, quote.data?.updated_at], queryFn: () => get<any>(`quotes/${id}/reprice`), enabled: !!id && repriceOpen })

  const onIntake = (r: IntakeResponse, source:Origin) => {
    setOrigin(source)
    const base = defaultSpec(meta?.today ?? new Date().toISOString().slice(0, 10))
    base.customer_name = ''
    reset(mergeIntake(base, r.spec), { keepDefaultValues: true })
    const f: Record<string, IntakeField | undefined> = {}
    for (const [k, v] of Object.entries(r.fields)) if (k !== 'fabrics' && !Array.isArray(v)) f[k] = v as IntakeField
    setAi(f)
    setAiFabrics((r.fields.fabrics as any) ?? [])
    setOverrides([])
    setTouched(true)
    setAiPending(Object.keys(r.spec).length>0)
    trigger()
  }

  const loadExample = () => {
    if (!example.data) return
    loadedFor.current = 'example'
    setOrigin(undefined)
    nav('/')
    reset(fromSpec(example.data))
    setOverrides([])
    setAi({})
    setAiFabrics([])
    setAiPending(false)
  }

  const newBlank = () => {
    setOrigin(undefined)
    loadedFor.current = 'blank'
    nav('/')
    reset(defaultSpec(meta?.today ?? new Date().toISOString().slice(0, 10)))
    setOverrides([])
    setAi({})
    setAiFabrics([])
    setAiPending(false)
  }

  const applyOverride = (o: Override) => {
    setOverrides((prev) => [...prev.filter((x) => x.target !== o.target), o])
    setOvTarget(null)
  }

  const disallowed = disallowedFor(values ?? {}, options?.disallow)
  const q = quote.data
  const readOnly = q ? q.status !== 'draft' && !touched : false
  const pending = live.isFetching && !showStored
  const check: ApprovalCheck | undefined = data?.approval_check
  const needsApproval = !!check?.required && !!result?.ok

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1">
          <h1 className="font-serif text-2xl font-semibold tracking-tight">
            {q ? (
              <span className="flex items-center gap-2.5">
                {q.number} <StatusBadge status={q.status} /> {q.golden && <Badge tone="clay">golden</Badge>} {q.synthetic && <Badge tone="neutral">synthetic</Badge>}
              </span>
            ) : (
              'New quote'
            )}
          </h1>
          <p className="text-[13px] text-ink-soft">
            {q
              ? `${q.customer} · saved ${dateGB(q.updated_at)} by ${q.created_by} · priced with rules v${q.rules_version}, rates v${q.rates_version}`
              : 'Every change re-prices instantly against the live rules and rates.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!id && (
            <Button variant="ghost" onClick={loadExample}>
              <BookOpen size={15} /> Load example
            </Button>
          )}
          <Button variant="ghost" onClick={newBlank}>
            <FilePlus2 size={15} /> Blank quote
          </Button>
          {q && (
            <Button variant="secondary" onClick={() => duplicate.mutate()} disabled={duplicate.isPending}>
              <Copy size={15} /> Duplicate
            </Button>
          )}
          {q && result?.ok && (
            <>
              <a className="inline-flex h-9 items-center gap-1.5 rounded-md border border-thread bg-white px-3 text-sm font-medium hover:bg-linen" href={`api/quotes/${q.id}/pdf?view=internal`} target="_blank" rel="noreferrer">
                <FileText size={15} /> Internal PDF
              </a>
              {(['issued','accepted','lost'].includes(q.status) || (q.created_by!=='customer.chat' && (!needsApproval || q.approved))) && (
              <a className="inline-flex h-9 items-center gap-1.5 rounded-md border border-thread bg-white px-3 text-sm font-medium hover:bg-linen" href={`api/quotes/${q.id}/pdf?view=customer`} target="_blank" rel="noreferrer">
                <FileText size={15} /> Customer PDF
              </a>
              )}
            </>
          )}
          {(!q || q.status === 'draft' || touched) && (
            <Button variant="secondary" onClick={() => save.mutate('draft')} disabled={save.isPending || !parsed.success || aiPending}>
              <Save size={15} /> Save draft
            </Button>
          )}
          {(!q || q.status === 'draft') &&
            (needsApproval ? (
              <Button variant="clay" onClick={() => sendForApproval.mutate()} disabled={sendForApproval.isPending || pending || !parsed.success || aiPending}>
                <UserCheck size={15} /> Send for approval
              </Button>
            ) : (
              <Button onClick={() => save.mutate('issued')} disabled={save.isPending || pending || !parsed.success || !result?.ok || aiPending}>
                <Send size={15} /> Issue quote
              </Button>
            ))}
          {q?.status === 'approved' && !touched && (
            <Button onClick={() => setStatus.mutate({ status: 'issued' })} disabled={setStatus.isPending}>
              <Send size={15} /> Issue quote
            </Button>
          )}
          {q?.status === 'issued' && !touched && (
            <>
              <Button variant="secondary" onClick={() => setStatus.mutate({ status: 'accepted' })}>
                Mark accepted
              </Button>
              <Button variant="secondary" onClick={() => setLostOpen(true)}>
                Mark lost
              </Button>
            </>
          )}
        </div>
      </div>
      <ErrorList errors={saveErrors} />
      {q?.created_by==='customer.chat' && q.status==='draft' && (
        <div className="rounded-lg bg-warn-soft p-3 text-sm">Chat draft · The fabric weight is estimated from the customer's answer and the roll width is assumed to be 140 cm. Check the fabrics, finishes and delivery, and read the notes for anything the customer left to the team.</div>
      )}
      {q?.status==='accepted' && <JobActuals key={q.id} id={q.id}/>}
      <ApprovalBanner q={q} check={check} needsApproval={needsApproval && (!q || q.status === 'draft')} touched={touched} />

      {q && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-thread bg-white px-4 py-2 text-[13px]">
          <HistoryIcon size={15} className="text-ink-soft" aria-hidden />
          {reproduce.data ? (
            reproduce.data.identical ? (
              <span className="flex items-center gap-1.5 text-moss">
                <ShieldCheck size={15} aria-hidden /> Reproducible: recalculating with rules v{reproduce.data.versions.rules} and rates v{reproduce.data.versions.rates} gives the same{' '}
                {gbp(reproduce.data.recalculated_total)}.
              </span>
            ) : (
              <span className="text-alert">Recalculation differs from the stored result.</span>
            )
          ) : (
            <Spinner label="Checking reproducibility" />
          )}
          {meta && (q.rules_version !== meta.rules_version || q.rates_version !== meta.rates_version) && (
            <Button size="sm" variant="secondary" className="ml-auto" onClick={() => setRepriceOpen(true)}>
              <RotateCcw size={14} /> Compare with current rules (v{meta.rules_version}/v{meta.rates_version})
            </Button>
          )}
          {q.lost_reason && <span className="ml-auto text-alert">Lost: {q.lost_reason}</span>}
        </div>
      )}

      {id && q?.origin?.id && (q.origin.source === 'chat' || q.origin.source === 'form') && <WebRequestBanner origin={q.origin} status={q.status} />}
      {(id?q?.origin:origin) && <details className="rounded border border-thread bg-white p-3 text-sm"><summary>Original enquiry · {(id?q?.origin:origin)?.source}</summary><pre className="whitespace-pre-wrap">{(id?q?.origin:origin)?.text}</pre></details>}
      {!id && <IntakePanel onResult={onIntake} />}
      {aiPending && (
        <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-ai/40 bg-[#fffaf0] px-4 py-3 text-[13px]">
          <span className="flex-1">
            <strong>Check the AI draft before pricing.</strong> Fields marked amber are medium or low confidence; hover a badge to see the words it came from. Nothing is priced until you confirm.
          </span>
          <Button variant="clay" onClick={() => setAiPending(false)} disabled={!parsed.success}>
            <CheckCheck size={15} /> Confirm spec
          </Button>
          {!parsed.success && <span className="w-full text-[12px] text-warn">Fill the highlighted fields first (see “Ask the customer”).</span>}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,560px)]">
        <form onSubmit={(e) => e.preventDefault()} aria-label="Quote specification" noValidate className="min-w-0">
          <fieldset disabled={readOnly} className="contents">
            <SpecFormFields control={control} register={register} errors={formState.errors} options={options} disallowed={disallowed} ai={ai} aiFabrics={aiFabrics} expandAll={readOnly} />
          </fieldset>
          {readOnly && <p className="mt-2 text-[12.5px] text-ink-soft">This quote is {q?.status}. Duplicate it to make changes.</p>}
        </form>

        <div className="flex flex-col gap-4 xl:sticky xl:top-[118px] xl:max-h-[calc(100vh-130px)] xl:self-start xl:overflow-y-auto xl:pb-4">
          <div aria-live="polite" className="sr-only">
            {result?.ok && result.totals ? `Total ${gbp(result.totals.subtotal_ex_vat)} ex VAT` : result ? 'Quote blocked by a rule' : ''}
          </div>
          {aiPending && <p className="rounded-lg border border-dashed border-amber-ai/50 p-6 text-center text-sm text-ink-soft">Confirm the AI-drafted spec to see a price.</p>}
          {!parsed.success && !result && <p className="rounded-lg border border-dashed border-thread p-6 text-center text-sm text-ink-soft">Fill the required fields to see a price.</p>}
          {result && !aiPending && <QuoteSummary result={result} pending={pending} />}
          {data && !aiPending && !pending && <PriceCheck data={data}/>}
          {result && !aiPending && specJson && !pending && specJson===debounced && <Alternatives key={specJson} spec={JSON.parse(specJson)} blocked={!result.ok} apply={readOnly?undefined:next=>{reset(fromSpec(next),{keepDefaultValues:true});setTouched(true);setOverrides([])}}/>}
          {overrides.length > 0 && (
            <div className="rounded-lg border border-clay/30 bg-[#eef6ea] px-3 py-2 text-[12.5px]">
              <strong className="text-clay">{overrides.length} override{overrides.length > 1 ? 's' : ''}</strong>
              <ul className="mt-1 flex flex-col gap-0.5">
                {overrides.map((o) => (
                  <li key={o.target} className="flex items-center gap-2">
                    <span className="font-mono text-[11.5px]">{o.target}</span> → {o.target === 'margin_pct' ? `${o.new_value}%` : gbp(o.new_value)}
                    <span className="text-ink-soft">({o.reason})</span>
                    {!readOnly && (
                      <button type="button" className="ml-auto text-[12px] text-clay underline" onClick={() => setOverrides(overrides.filter((x) => x.target !== o.target))}>
                        remove
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data && result?.ok && !aiPending && (
            <Tabs
              label="Quote details"
              tabs={[
                { key: 'breakdown', label: 'Breakdown', content: <PriceTable result={result} overrides={overrides} onOverride={setOvTarget} readOnly={readOnly} /> },
                {
                  key: 'rules',
                  label: 'Rules applied',
                  count: result.rules_applied.length,
                  tone: result.rules_applied.some((r) => r.severity === 'warning') ? 'warn' : 'neutral',
                  content: result.rules_applied.length ? (
                    <div className="flex flex-col gap-2.5">
                      <p className="text-[12.5px] text-ink-soft">Rules from rule set v{result.rules_version} that changed this price or need your attention.</p>
                      <RulesPanel result={result} />
                    </div>
                  ) : (
                    <p className="text-[13px] text-ink-soft">No rules fired for this spec.</p>
                  ),
                },
                { key: 'checks', label: 'Checks', count: data.flags.length, tone: 'ai', content: <FlagsPanel bare flags={data.flags} quoteId={q?.id} reviews={q?.flag_reviews} /> },
                { key: 'similar', label: 'Similar quotes', count: data.similar.length, content: <SimilarPanel bare similar={data.similar} /> },
              ]}
            />
          )}
        </div>
      </div>

      <OverrideModal
        target={ovTarget}
        existing={overrides.find((o) => o.target === ovTarget?.target)}
        onClose={() => setOvTarget(null)}
        onApply={(o) => applyOverride({ ...o, user: user?.id })}
        onRemove={() => {
          setOverrides(overrides.filter((o) => o.target !== ovTarget?.target))
          setOvTarget(null)
        }}
      />

      <Modal open={lostOpen} onClose={() => setLostOpen(false)} title="Mark quote as lost">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            setStatus.mutate({ status: 'lost', lost_reason: lostReason })
          }}
        >
          <Field label="Why was it lost?" htmlFor="lost-reason" hint="Kept for win/loss analysis.">
            <input id="lost-reason" value={lostReason} onChange={(e) => setLostReason(e.target.value)} className={inputCls()} placeholder="e.g. Competitor cheaper" />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setLostOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={lostReason.trim().length < 3}>
              Mark lost
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={repriceOpen} onClose={() => setRepriceOpen(false)} title="Re-price with the current rules" wide>
        {!reprice.data ? (
          <Spinner />
        ) : (
          <div className="flex flex-col gap-3 text-[13px]">
            <div className="flex flex-wrap gap-6">
              <div>
                <div className="text-[11.5px] text-ink-soft uppercase">Saved (rules v{reprice.data.old_versions.rules}, rates v{reprice.data.old_versions.rates})</div>
                <div className="num font-serif text-xl font-semibold">{gbp(reprice.data.old_total)}</div>
              </div>
              <div>
                <div className="text-[11.5px] text-ink-soft uppercase">Today (rules v{reprice.data.new_versions.rules}, rates v{reprice.data.new_versions.rates})</div>
                <div className="num font-serif text-xl font-semibold">{reprice.data.new_ok ? gbp(reprice.data.new_total) : 'Blocked'}</div>
              </div>
              <div>
                <div className="text-[11.5px] text-ink-soft uppercase">Difference</div>
                <div className="num font-serif text-xl font-semibold">{signedGbp(reprice.data.delta)}</div>
              </div>
            </div>
            <table className="w-full">
              <caption className="sr-only">Lines that changed and why</caption>
              <thead>
                <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                  <th scope="col" className="py-1.5">Line</th>
                  <th scope="col" className="py-1.5 text-right">Saved</th>
                  <th scope="col" className="py-1.5 text-right">Today</th>
                  <th scope="col" className="py-1.5 pl-4">Why</th>
                </tr>
              </thead>
              <tbody>
                {reprice.data.changes.map((c: any) => (
                  <tr key={c.line_id} className="border-b border-linen/60">
                    <td className="py-1.5">{c.description}</td>
                    <td className="num py-1.5 text-right">{gbp(c.old)}</td>
                    <td className="num py-1.5 text-right">{gbp(c.new)}</td>
                    <td className="py-1.5 pl-4 text-[12px] text-ink-soft">{c.why.join('; ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-[12px] text-ink-soft">The saved quote is never changed by this. Duplicate it to issue a new quote at today’s prices.</p>
          </div>
        )}
      </Modal>
    </div>
  )
}

/** Where this quote stands with approval, and why it needs it. */
function ApprovalBanner({ q, check, needsApproval, touched }: { q: QuoteFull | undefined; check: ApprovalCheck | undefined; needsApproval: boolean; touched: boolean }) {
  const a = q?.approval ?? {}
  const reasons = (q?.status === 'awaiting_approval' ? a.reasons : check?.reasons) ?? []
  const list = reasons.length > 0 && (
    <ul className="mt-1.5 flex flex-col gap-1">
      {reasons.map((r) => (
        <li key={r.code} className="text-[12.5px]">
          <strong className="font-semibold">{r.title}.</strong> <span className="text-ink-soft">{r.message}</span>
        </li>
      ))}
    </ul>
  )
  if (q?.status === 'awaiting_approval')
    return (
      <div role="status" className="rounded-xl border border-warn/30 bg-warn-soft px-4 py-3 text-[13px]">
        <div className="flex flex-wrap items-center gap-2">
          <ShieldAlert size={16} className="text-warn" aria-hidden />
          <strong>Waiting for a manager’s approval.</strong>
          <span className="text-ink-soft">
            Sent by {a.requested_by}. It cannot be issued until someone other than its author approves it.
          </span>
          <Link to={`/approvals/quote/${q.id}`} className="ml-auto text-[12.5px] font-medium text-ink underline">
            Open in Approvals
          </Link>
        </div>
        {list}
      </div>
    )
  if (q?.status === 'approved' && !touched)
    return (
      <div role="status" className="flex flex-wrap items-center gap-2 rounded-xl border border-moss/30 bg-moss-soft px-4 py-3 text-[13px]">
        <ShieldCheck size={16} className="text-moss" aria-hidden />
        <strong>Approved by {a.decided_by}.</strong>
        {a.decision_note && <span>“{a.decision_note}”</span>}
        <span className="text-ink-soft">It can be issued now. Editing it will need a new approval.</span>
      </div>
    )
  if (q?.status === 'rejected')
    return (
      <div role="status" className="rounded-xl border border-alert/30 bg-alert-soft px-4 py-3 text-[13px] text-ink">
        <strong className="text-alert">Rejected by {a.decided_by}:</strong> “{a.decision_note}”. Duplicate it to start again.
      </div>
    )
  return (
    <>
      {a.state === 'sent_back' && q?.status === 'draft' && (
        <div role="status" className="rounded-xl border border-info/30 bg-info-soft px-4 py-3 text-[13px]">
          <strong>Sent back by {a.decided_by}:</strong> “{a.decision_note}”
        </div>
      )}
      {needsApproval && (
        <div role="status" className="rounded-xl border border-warn/30 bg-warn-soft px-4 py-3 text-[13px]">
          <div className="flex items-center gap-2">
            <ShieldAlert size={16} className="text-warn" aria-hidden />
            <strong>This quote needs a manager’s approval before it can be issued.</strong>
          </div>
          {list}
        </div>
      )}
    </>
  )
}


/** A request that came in through the website, with who reviewed it. */
function WebRequestBanner({ origin, status }: { origin: Origin; status: string }) {
  const review = useMarkReviewed()
  const channel = origin.source === 'chat' ? 'website chat' : 'contact form'
  const when = (iso?: string | null) => (iso ? new Date(iso + (iso.endsWith('Z') ? '' : 'Z')).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '')
  if (origin.reviewed_at)
    return (
      <p className="rounded-lg border border-thread bg-white px-4 py-2 text-[13px] text-ink-soft">
        Request from the {channel}, received {when(origin.received)}. Reviewed by {origin.reviewed_by} on {when(origin.reviewed_at)}.
      </p>
    )
  return (
    <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-clay/50 bg-[#eef6ea] px-4 py-3 text-[13px]">
      <span className="rounded-full bg-clay px-2 py-0.5 text-[11.5px] font-semibold text-white">New request</span>
      <span>
        From the {channel}, received {when(origin.received)}.{' '}
        {status === 'draft' ? 'Check the customer, fabrics and finishes, then issue it or send it for approval.' : ''}
      </span>
      <Button size="sm" variant="secondary" className="ml-auto" disabled={review.isPending} onClick={() => review.mutate(origin.id!)}>
        <CheckCheck size={14} /> Mark as reviewed
      </Button>
    </div>
  )
}
