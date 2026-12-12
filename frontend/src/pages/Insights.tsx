import { Comparison } from '../components/Actuals'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Lightbulb, RefreshCw, Sparkles, Table2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError, get, post } from '../api/client'
import type { OverrideRow, QuoteSummary, Suggestion, VersionSummary } from '../api/types'
import { Badge, Button, Card, Empty, ErrorList, Spinner, Stat } from '../components/ui'
import { gbp, REASONS } from '../lib/format'
import { toText } from '../lib/logic'
import { useSession } from '../lib/session'
import { effectText } from './AdminRules'

// Categorical slots validated with the dataviz checker (adjacent CVD and normal-vision pass).
// Amber is below 3:1 contrast on white, so the chart has a legend and a table view.
const OUTCOME = [
  { key: 'accepted', label: 'Accepted', colour: '#2f6fb5' },
  { key: 'lost', label: 'Lost', colour: '#c0652a' },
  { key: 'issued', label: 'Issued, open', colour: '#1aa39a' },
  { key: 'draft', label: 'Draft', colour: '#d9a21b' },
]
const SINGLE = '#2f6fb5'
const AXIS = { fontSize: 11.5, fill: '#3c5f6b' }

function median(xs: number[]) {
  const s = [...xs].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : 0
}

function TipBox({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border border-thread bg-white px-2.5 py-1.5 text-[12px] shadow-md">
      <div className="mb-0.5 font-semibold">{label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color ?? p.payload.fill }} aria-hidden />
          <span className="text-ink-soft">{p.name}</span>
          <span className="num ml-auto pl-3 font-medium">{p.unit === '%' ? `${Number(p.value).toFixed(1)}%` : p.value}</span>
        </div>
      ))}
    </div>
  )
}

export function Insights() {
  const { user, options } = useSession()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [table, setTable] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const sugg = useQuery({ queryKey: ['suggestions'], queryFn: () => get<Suggestion[]>('insights/suggestions') })
  const quotes = useQuery({ queryKey: ['quotes', 'all'], queryFn: () => get<{ items: QuoteSummary[] }>('quotes?limit=500') })
  const ovs = useQuery({ queryKey: ['overrides'], queryFn: () => get<{ items: OverrideRow[] }>('overrides?limit=1000') })

  const refresh = useMutation({
    mutationFn: (reword: boolean) => get<Suggestion[]>(`insights/suggestions?refresh=true${reword ? '&reword=true' : ''}`),
    onSuccess: (d) => qc.setQueryData(['suggestions'], d),
  })
  const toDraft = useMutation({
    mutationFn: (id: number) => post<VersionSummary>(`insights/suggestions/${id}/draft`),
    onSuccess: (v) => {
      qc.invalidateQueries({ queryKey: ['suggestions'] })
      qc.invalidateQueries({ queryKey: ['versions'] })
      nav(`/approvals/rules/${v.version}`)
    },
    onError: (e) => setErrors(e instanceof ApiError ? e.errors : [String(e)]),
  })
  const dismiss = useMutation({ mutationFn: (id: number) => post(`insights/suggestions/${id}/dismiss`, { note: 'Not a pattern we want in the rules' }), onSuccess: () => qc.invalidateQueries({ queryKey: ['suggestions'] }) })

  const monthly = useMemo(() => {
    const m = new Map<string, Record<string, any>>()
    for (const q of quotes.data?.items ?? []) {
      const k = q.as_of.slice(0, 7)
      const row = m.get(k) ?? { month: k, accepted: 0, lost: 0, issued: 0, draft: 0 }
      row[q.status] += 1
      m.set(k, row)
    }
    return [...m.values()].sort((a, b) => a.month.localeCompare(b.month)).map((r): Record<string, any> => ({ ...r, label: new Date(`${r.month}-01`).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' }) }))
  }, [quotes.data])

  const byReason = useMemo(() => {
    const items = ovs.data?.items ?? []
    return REASONS.map((r) => {
      const xs = items.filter((o) => o.reason_category === r.key).map((o) => o.pct_change)
      return { reason: r.label, median: Number(median(xs).toFixed(1)), n: xs.length }
    }).filter((r) => r.n > 0)
  }, [ovs.data])

  const stats = useMemo(() => {
    const items = quotes.data?.items ?? []
    const decided = items.filter((q) => q.status === 'accepted' || q.status === 'lost')
    const won = decided.filter((q) => q.status === 'accepted')
    const ov = items.filter((q) => q.overridden).length
    return {
      winRate: decided.length ? Math.round((won.length / decided.length) * 100) : 0,
      avgWon: won.length ? won.reduce((n, q) => n + Number(q.total_ex_vat), 0) / won.length : 0,
      overrideRate: items.length ? Math.round((ov / items.length) * 100) : 0,
      n: items.length,
    }
  }, [quotes.data])

  const isAdmin = user?.role === 'admin'

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="font-serif text-2xl font-semibold tracking-tight">Insights</h1>
        <p className="text-[13px] text-ink-soft">What the quote history says, and rules the overrides suggest. All of it from synthetic demo data.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 rounded-xl border border-thread bg-white px-5 py-4 md:grid-cols-4">
        <Stat label="Quotes" value={stats.n} sub="synthetic history" />
        <Stat label="Win rate" value={`${stats.winRate}%`} sub="of decided quotes" />
        <Stat label="Average won quote" value={gbp(stats.avgWon, true)} sub="ex VAT" />
        <Stat label="Overridden" value={`${stats.overrideRate}%`} sub="of quotes" />
      </div>

      <Comparison />
      <Card
        title={
          <span className="flex items-center gap-2">
            <Lightbulb size={16} className="text-amber-ai" aria-hidden /> Rule suggestions from overrides <Badge tone="ai">AI-03</Badge>
          </span>
        }
        actions={
          <>
            <Button size="sm" variant="ghost" onClick={() => refresh.mutate(false)} disabled={refresh.isPending}>
              <RefreshCw size={14} /> Re-mine
            </Button>
            <Button size="sm" variant="secondary" onClick={() => refresh.mutate(true)} disabled={refresh.isPending}>
              <Sparkles size={14} /> Reword with AI
            </Button>
          </>
        }
      >
        <p className="mb-3 text-[12.5px] text-ink-soft">
          A pattern is suggested only when designers overrode at least 5 quotes with the same attribute, moved the price the same way at least 70% of the time, and did so at least twice as often as
          for other quotes. The numbers come from the data; an LLM may only reword the explanation, and its wording is dropped if any number changes.
        </p>
        <ErrorList errors={errors} />
        {!sugg.data ? (
          <Spinner />
        ) : !sugg.data.length ? (
          <Empty>No patterns strong enough to suggest yet.</Empty>
        ) : (
          <ul className="grid gap-3 md:grid-cols-2">
            {sugg.data.map((s) => (
              <li key={s.id} className={`flex flex-col gap-2 rounded-lg border p-3 ${s.status === 'open' ? 'border-[#f1d9a6] bg-[#fffaf0]' : 'border-thread bg-paper opacity-75'}`}>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[12px] font-semibold">{s.key}</span>
                  <Badge tone={s.median_pct > 0 ? 'alert' : 'ok'}>
                    median {s.median_pct > 0 ? '+' : ''}
                    {s.median_pct.toFixed(1)}%
                  </Badge>
                  <Badge tone="neutral">
                    {s.matching} of {s.total} overrides
                  </Badge>
                  <Badge tone={s.status === 'open' ? 'ai' : 'neutral'} className="ml-auto">
                    {s.status}
                  </Badge>
                </div>
                <p className="text-[13px]">{s.explanation}</p>
                <div className="rounded-md bg-white px-2.5 py-1.5 text-[12.5px] ring-1 ring-thread">
                  <span className="text-ink-soft">Proposed rule:</span> if {toText(s.proposed_rule.condition, options?.options)} then {effectText(s.proposed_rule, options?.options ?? {})}
                </div>
                <div className="flex items-center gap-2 text-[11.5px] text-ink-soft">
                  Explanation by {s.explanation_by}
                  {s.status === 'open' && (
                    <span className="ml-auto flex gap-1.5">
                      <Button size="sm" variant="ghost" onClick={() => dismiss.mutate(s.id)} disabled={!isAdmin}>
                        Dismiss
                      </Button>
                      <Button size="sm" variant="clay" onClick={() => toDraft.mutate(s.id)} disabled={!isAdmin || toDraft.isPending} title={isAdmin ? '' : 'Switch to Alex (admin)'}>
                        Turn into draft rule
                      </Button>
                    </span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
        {!isAdmin && <p className="mt-2 text-[12px] text-ink-soft">Switch to Alex (admin) to turn a suggestion into a draft rule. It then goes through the normal impact check and approval.</p>}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card
          title="Quotes per month by outcome"
          actions={
            <Button size="sm" variant="ghost" onClick={() => setTable(!table)} aria-pressed={table}>
              <Table2 size={14} /> {table ? 'Chart' : 'Table'}
            </Button>
          }
        >
          {!quotes.data ? (
            <Spinner />
          ) : table ? (
            <table className="w-full text-[12.5px]">
              <caption className="sr-only">Quotes per month by outcome</caption>
              <thead>
                <tr className="border-b border-linen text-left text-ink-soft">
                  <th scope="col" className="py-1 font-medium">Month</th>
                  {OUTCOME.map((o) => (
                    <th key={o.key} scope="col" className="py-1 text-right font-medium">
                      {o.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {monthly.map((r) => (
                  <tr key={r.month} className="border-b border-linen/60">
                    <td className="py-1">{r.label}</td>
                    {OUTCOME.map((o) => (
                      <td key={o.key} className="num py-1 text-right">
                        {r[o.key]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="h-64" role="img" aria-label="Stacked bar chart of quotes per month by outcome. Use the Table button for the numbers.">
              <ResponsiveContainer>
                <BarChart data={monthly} margin={{ top: 4, right: 4, bottom: 0, left: -18 }} barCategoryGap="22%">
                  <CartesianGrid vertical={false} stroke="#e6f0f1" />
                  <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: '#c9dde0' }} />
                  <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip content={<TipBox />} cursor={{ fill: 'rgba(31,42,68,0.05)' }} />
                                    {OUTCOME.map((o, i) => (
                    <Bar key={o.key} dataKey={o.key} name={o.label} stackId="s" isAnimationActive={false} fill={o.colour} stroke="#fff" strokeWidth={1} radius={i === OUTCOME.length - 1 ? [4, 4, 0, 0] : 0} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          {quotes.data && !table && (
            <ul className="mt-2 flex flex-wrap justify-center gap-x-4 gap-y-1 text-[12px] text-ink-soft" aria-label="Legend">
              {[...OUTCOME].reverse().map((o) => (
                <li key={o.key} className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm" style={{ background: o.colour }} aria-hidden />
                  {o.label}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="How much designers move the price, by reason">
          {!ovs.data ? (
            <Spinner />
          ) : (
            <>
              <div className="h-64" role="img" aria-label={byReason.map((r) => `${r.reason}: median ${r.median}% over ${r.n} overrides`).join('; ')}>
                <ResponsiveContainer>
                  <BarChart data={byReason} layout="vertical" margin={{ top: 4, right: 40, bottom: 0, left: 8 }}>
                    <CartesianGrid horizontal={false} stroke="#e6f0f1" />
                    <XAxis type="number" tick={AXIS} tickLine={false} axisLine={{ stroke: '#c9dde0' }} unit="%" />
                    <YAxis type="category" dataKey="reason" tick={AXIS} tickLine={false} axisLine={false} width={160} />
                    <Tooltip content={<TipBox />} cursor={{ fill: 'rgba(31,42,68,0.05)' }} />
                    <Bar dataKey="median" isAnimationActive={false} name="Median change" unit="%" barSize={14} radius={[0, 4, 4, 0]} label={{ position: 'right', fontSize: 11.5, fill: '#0e4a5c', formatter: (v: any) => `${v}%` }}>
                      {byReason.map((r) => (
                        <Cell key={r.reason} fill={SINGLE} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-1 text-[11.5px] text-ink-soft">Median change against the calculated price. {ovs.data.items.length} overrides in total.</p>
            </>
          )}
        </Card>
      </div>
    </div>
  )
}
