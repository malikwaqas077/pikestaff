import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { AlertOctagon, ArrowDownRight, ArrowUpRight, CheckCircle2, Star, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, del, get, post } from '../api/client'
import type { Change, ImpactItem, ImpactReport, VersionFull, VersionSummary } from '../api/types'
import { Badge, Button, Card, Empty, ErrorList, Spinner, Stat, StatusBadge } from '../components/ui'
import { dateTimeGB, gbp, signedGbp } from '../lib/format'
import { useSession } from '../lib/session'

function fmt(v: any): string {
  if (v === undefined) return '–'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function DiffTable({ changes }: { changes: Change[] }) {
  if (!changes.length) return <Empty>No differences from the live version.</Empty>
  return (
    <table className="w-full text-[13px]">
      <caption className="sr-only">Differences from the version it is based on</caption>
      <thead>
        <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
          <th scope="col" className="py-1.5 font-medium">Item</th>
          <th scope="col" className="py-1.5 font-medium">Change</th>
          <th scope="col" className="py-1.5 font-medium">Before</th>
          <th scope="col" className="py-1.5 font-medium">After</th>
        </tr>
      </thead>
      <tbody>
        {changes.map((c, i) => {
          const fields = c.fields ?? []
          return (
            <tr key={i} className="border-b border-linen/60 align-top">
              <td className="py-1.5 pr-2">
                <div className="font-mono text-[12px] font-semibold">{c.id}</div>
                <div className="text-[11px] text-ink-soft">{c.section}</div>
              </td>
              <td className="py-1.5 pr-2">
                <Badge tone={c.change === 'added' ? 'ok' : c.change === 'removed' ? 'alert' : 'warn'}>{c.change}</Badge>
                {fields.length > 0 && <div className="mt-0.5 text-[11px] text-ink-soft">{fields.join(', ')}</div>}
              </td>
              <td className="py-1.5 pr-2 font-mono text-[11.5px] break-all text-alert/90">
                {c.change === 'added' ? '–' : fields.length ? fields.map((f) => `${f}: ${fmt(c.before?.[f])}`).join('\n') : fmt(c.before)}
              </td>
              <td className="py-1.5 font-mono text-[11.5px] break-all text-moss">
                {c.change === 'removed' ? '–' : fields.length ? fields.map((f) => `${f}: ${fmt(c.after?.[f])}`).join('\n') : fmt(c.after)}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function MoverRow({ m }: { m: ImpactItem }) {
  const up = Number(m.delta ?? 0) > 0
  return (
    <tr className="border-b border-linen/60 align-top">
      <td className="py-1.5 pr-2">
        <Link to={`/quotes/${m.id}`} className="font-mono text-[12px] hover:underline">
          {m.number}
        </Link>
        {m.golden && <Star size={12} className="ml-1 inline text-clay" aria-label="golden quote" />}
        <div className="max-w-[220px] truncate text-[12px] text-ink-soft">{m.customer}</div>
      </td>
      <td className="num py-1.5 text-right">{m.old ? gbp(m.old) : 'blocked'}</td>
      <td className="num py-1.5 text-right">{m.new ? gbp(m.new) : 'blocked'}</td>
      <td className={clsx('num py-1.5 text-right font-medium', up ? 'text-alert' : 'text-moss')}>
        {m.delta ? (
          <span className="inline-flex items-center gap-0.5">
            {up ? <ArrowUpRight size={13} aria-hidden /> : <ArrowDownRight size={13} aria-hidden />}
            {signedGbp(m.delta)} <span className="text-[11px] font-normal">({m.pct}%)</span>
          </span>
        ) : (
          '–'
        )}
      </td>
      <td className="py-1.5 pl-3 text-[11.5px] text-ink-soft">{(m.why ?? m.reasons ?? []).slice(0, 3).join('; ')}</td>
    </tr>
  )
}

function ImpactView({ rep }: { rep: ImpactReport }) {
  const shift = Number(rep.total_value_shift)
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <Stat label="Quotes checked" value={rep.quotes_checked} sub={`in ${rep.duration_s.toFixed(2)} s`} />
        <Stat label="Would change" value={rep.quotes_changed} sub={`${rep.increases} up · ${rep.decreases} down`} />
        <Stat label="Value shift" value={signedGbp(rep.total_value_shift)} sub={`${rep.total_value_shift_pct}% of quoted value`} tone={shift > 0 ? 'alert' : shift < 0 ? 'ok' : undefined} />
        <Stat label="Newly blocked" value={rep.quotes_newly_blocked} tone={rep.quotes_newly_blocked ? 'alert' : undefined} sub={rep.quotes_unblocked ? `${rep.quotes_unblocked} unblocked` : undefined} />
        <Stat label="Golden quotes hit" value={rep.golden_changed.length} tone={rep.golden_changed.length ? 'alert' : 'ok'} sub="reference quotes" />
      </div>
      {rep.golden_changed.length > 0 && (
        <div role="alert" className="rounded-md border border-clay/30 bg-[#fbf5ee] px-3 py-2 text-[13px]">
          <strong className="text-clay">Golden quotes would change.</strong> These are reference quotes Pike has confirmed by hand. Check that the new figures are what you intend before approving.
        </div>
      )}
      {[
        ['Biggest movers', rep.biggest_movers],
        ['Golden quotes affected', rep.golden_changed],
        ['Quotes this change would block', rep.newly_blocked],
      ].map(([title, rows]) =>
        (rows as ImpactItem[]).length ? (
          <div key={title as string}>
            <h3 className="mb-1 text-[13px] font-semibold">{title as string}</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <caption className="sr-only">{title as string}</caption>
                <thead>
                  <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                    <th scope="col" className="py-1.5 font-medium">Quote</th>
                    <th scope="col" className="py-1.5 text-right font-medium">Now</th>
                    <th scope="col" className="py-1.5 text-right font-medium">With change</th>
                    <th scope="col" className="py-1.5 text-right font-medium">Difference</th>
                    <th scope="col" className="py-1.5 pl-3 font-medium">Why</th>
                  </tr>
                </thead>
                <tbody>
                  {(rows as ImpactItem[]).map((m) => (
                    <MoverRow key={m.id} m={m} />
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null,
      )}
    </div>
  )
}

function Review({ kind, version }: { kind: 'rules' | 'rates'; version: number }) {
  const { user } = useSession()
  const qc = useQueryClient()
  const nav = useNavigate()
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<string[]>([])
  const v = useQuery({ queryKey: ['knowledge', kind, version], queryFn: () => get<VersionFull>(`knowledge/${kind}/${version}`) })
  const base = v.data?.based_on ?? 1
  const diff = useQuery({ queryKey: ['diff', kind, base, version], queryFn: () => get<{ changes: Change[] }>(`knowledge/${kind}/diff?a=${base}&b=${version}`), enabled: !!v.data })
  const impact = useQuery({
    queryKey: ['impact', kind, version, v.data?.created_at],
    queryFn: () => get<ImpactReport>(`knowledge/${kind}/${version}/impact`),
    enabled: !!v.data && ['draft', 'pending'].includes(v.data.status),
  })
  const done = () => {
    setErrors([])
    setNote('')
    ;['versions', 'knowledge', 'meta', 'options', 'price', 'all-versions'].forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
  }
  const onErr = (e: unknown) => setErrors(e instanceof ApiError ? e.errors : [String(e)])
  const act = useMutation({ mutationFn: (a: 'submit' | 'approve' | 'reject') => post(`knowledge/${kind}/${version}/${a}`, { note }), onSuccess: done, onError: onErr })
  const discard = useMutation({
    mutationFn: () => del(`knowledge/${kind}/${version}`),
    onSuccess: () => {
      done()
      nav('/approvals')
    },
    onError: onErr,
  })

  if (!v.data) return <Spinner />
  const d = v.data
  const isAuthor = user?.id === d.author
  const canApprove = (user?.role === 'approver' || user?.role === 'admin') && !isAuthor

  return (
    <div className="flex flex-col gap-4">
      <Card
        title={
          <span className="flex items-center gap-2">
            {kind === 'rules' ? 'Rule set' : 'Rate set'} v{d.version} <StatusBadge status={d.status} />
          </span>
        }
      >
        <div className="flex flex-wrap gap-x-8 gap-y-1 text-[13px]">
          <span>
            <span className="text-ink-soft">Author</span> {d.author}
          </span>
          <span>
            <span className="text-ink-soft">Based on</span> v{d.based_on ?? '–'}
          </span>
          <span>
            <span className="text-ink-soft">Created</span> {dateTimeGB(d.created_at)}
          </span>
          {d.approver && (
            <span>
              <span className="text-ink-soft">Decided by</span> {d.approver}
            </span>
          )}
          {d.effective_from && (
            <span>
              <span className="text-ink-soft">Live from</span> {dateTimeGB(d.effective_from)}
            </span>
          )}
        </div>
        {d.note && <p className="mt-2 rounded-md bg-paper px-3 py-2 text-[13px]">“{d.note}”</p>}
        {d.review_note && <p className="mt-2 text-[13px] text-ink-soft">Reviewer: “{d.review_note}”</p>}

        {['draft', 'pending'].includes(d.status) && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-linen pt-3">
            <label htmlFor="review-note" className="sr-only">
              Note
            </label>
            <input id="review-note" value={note} onChange={(e) => setNote(e.target.value)} placeholder={d.status === 'pending' ? 'Approval or rejection note (needed to reject)' : 'Note for the approver'} className="h-9 min-w-[260px] flex-1 rounded-md border border-thread px-2.5 text-[13px]" />
            {d.status === 'draft' && user?.role === 'admin' && (
              <>
                <Button onClick={() => act.mutate('submit')} disabled={act.isPending}>Submit for approval</Button>
                <Button variant="ghost" onClick={() => discard.mutate()}>
                  Discard draft
                </Button>
              </>
            )}
            {d.status === 'pending' && (
              <>
                <Button variant="clay" onClick={() => act.mutate('approve')} disabled={!canApprove || act.isPending}>
                  <CheckCircle2 size={15} /> Approve and make live
                </Button>
                <Button variant="secondary" onClick={() => act.mutate('reject')} disabled={!canApprove || act.isPending}>
                  <XCircle size={15} /> Reject
                </Button>
              </>
            )}
            {d.status === 'pending' && isAuthor && <span className="text-[12.5px] text-ink-soft">You wrote this change, so someone else must approve it. Switch to Jo (approver).</span>}
            {d.status === 'pending' && !isAuthor && !canApprove && <span className="text-[12.5px] text-ink-soft">Only an approver or admin can approve.</span>}
          </div>
        )}
        <div className="mt-2">
          <ErrorList errors={errors} />
        </div>
      </Card>

      <Card title="What changes">{diff.data ? <DiffTable changes={diff.data.changes} /> : <Spinner />}</Card>

      {['draft', 'pending'].includes(d.status) && (
        <Card title="Impact on saved quotes (IMP-01)">{impact.data ? <ImpactView rep={impact.data} /> : impact.error ? <ErrorList errors={[String((impact.error as Error).message)]} /> : <Spinner label="Re-pricing every saved quote…" />}</Card>
      )}
    </div>
  )
}

export function Approvals() {
  const { kind, version } = useParams()
  const lists = useQueries({
    queries: (['rules', 'rates'] as const).map((k) => ({ queryKey: ['versions', k], queryFn: () => get<VersionSummary[]>(`knowledge/${k}/versions`) })),
  })
  const all = lists.flatMap((l) => l.data ?? []).sort((a, b) => b.created_at.localeCompare(a.created_at))
  const open = all.filter((v) => v.status === 'pending' || v.status === 'draft')
  const closed = all.filter((v) => !['pending', 'draft'].includes(v.status))
  const sel = kind && version ? { kind: kind as 'rules' | 'rates', version: Number(version) } : null

  const row = (v: VersionSummary) => (
    <li key={`${v.kind}-${v.version}`}>
      <Link
        to={`/approvals/${v.kind}/${v.version}`}
        className={clsx('flex items-center gap-2 rounded-md px-2.5 py-2 text-[13px]', sel?.kind === v.kind && sel.version === v.version ? 'bg-ink text-white' : 'hover:bg-linen')}
      >
        <span className="w-12 font-medium capitalize">{v.kind}</span>
        <span className="font-mono">v{v.version}</span>
        <span className="min-w-0 flex-1 truncate text-[12px] opacity-80">{v.note || v.author}</span>
        <StatusBadge status={v.status} />
      </Link>
    </li>
  )

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="font-serif text-2xl font-semibold tracking-tight">Approvals</h1>
        <p className="text-[13px] text-ink-soft">Every rule or rate change is checked against all saved quotes before it goes live. The person who wrote a change cannot approve it.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="flex flex-col gap-4">
          <Card title={`Open (${open.length})`}>
            {open.length ? <ul className="-mx-2 -my-2 flex flex-col gap-0.5">{open.map(row)}</ul> : <Empty>Nothing waiting.</Empty>}
          </Card>
          <Card title="History">
            <ul className="-mx-2 -my-2 flex max-h-[420px] flex-col gap-0.5 overflow-y-auto">{closed.map(row)}</ul>
          </Card>
        </div>
        <div>
          {sel ? (
            <Review key={`${sel.kind}-${sel.version}`} kind={sel.kind} version={sel.version} />
          ) : (
            <div className="flex h-60 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-thread text-[13px] text-ink-soft">
              <AlertOctagon size={20} aria-hidden />
              Choose a change to see its diff and impact.
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
