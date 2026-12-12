import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Star } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { get } from '../api/client'
import { QUOTE_STATUSES, type QuoteSummary } from '../api/types'
import { Badge, Button, Card, Empty, Spinner, StatusBadge } from '../components/ui'
import { dateGB, gbp, humanise } from '../lib/format'

const PAGE = 25

/** HIS-03: every quote, searchable and filterable. */
export function Quotes() {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [minV, setMinV] = useState('')
  const [golden, setGolden] = useState(false)
  const [searchParams] = useSearchParams()
  const [web, setWeb] = useState(searchParams.get('source') === 'web')
  const [page, setPage] = useState(0)
  const params = new URLSearchParams({ limit: String(PAGE), offset: String(page * PAGE) })
  if (search) params.set('search', search)
  if (status) params.set('status', status)
  if (from) params.set('date_from', from)
  if (to) params.set('date_to', to)
  if (minV) params.set('min_value', minV)
  if (golden) params.set('golden', 'true')
  if (web) params.set('source', 'web')
  const q = useQuery({ queryKey: ['quotes', params.toString()], queryFn: () => get<{ total: number; items: QuoteSummary[] }>(`quotes?${params}`), placeholderData: keepPreviousData })
  const reset = (fn: () => void) => {
    fn()
    setPage(0)
  }
  const pages = Math.ceil((q.data?.total ?? 0) / PAGE)

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="font-serif text-2xl font-semibold tracking-tight">Quote history</h1>
        <p className="text-[13px] text-ink-soft">Every saved quote keeps its spec, the rule and rate versions used, and its full result, so it can be reproduced exactly.</p>
      </div>
      <div className="flex flex-wrap items-end gap-3 rounded-xl border border-thread bg-white px-4 py-3" role="search">
        <label className="flex flex-col gap-1 text-[12px] font-medium text-ink-soft">
          Search
          <input value={search} onChange={(e) => reset(() => setSearch(e.target.value))} placeholder="Customer, number, reference" className="h-8 w-60 rounded-md border border-thread px-2 text-[13px] text-ink" />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-ink-soft">
          Status
          <select value={status} onChange={(e) => reset(() => setStatus(e.target.value))} className="h-8 rounded-md border border-thread px-2 text-[13px] text-ink">
            <option value="">Any</option>
            {QUOTE_STATUSES.map((s) => (
              <option key={s} value={s}>
                {humanise(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-ink-soft">
          From
          <input type="date" value={from} onChange={(e) => reset(() => setFrom(e.target.value))} className="h-8 rounded-md border border-thread px-2 text-[13px] text-ink" />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-ink-soft">
          To
          <input type="date" value={to} onChange={(e) => reset(() => setTo(e.target.value))} className="h-8 rounded-md border border-thread px-2 text-[13px] text-ink" />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-ink-soft">
          Min value (£)
          <input inputMode="decimal" value={minV} onChange={(e) => reset(() => setMinV(e.target.value))} className="h-8 w-28 rounded-md border border-thread px-2 text-[13px] text-ink" />
        </label>
        <label className="flex h-8 items-center gap-1.5 text-[13px]">
          <input type="checkbox" checked={golden} onChange={(e) => reset(() => setGolden(e.target.checked))} /> Golden only
        </label>
        <label className="flex h-8 items-center gap-1.5 text-[13px]">
          <input type="checkbox" checked={web} onChange={(e) => reset(() => setWeb(e.target.checked))} /> From the website
        </label>
        <span className="ml-auto text-[12.5px] text-ink-soft">{q.data ? `${q.data.total} quotes` : ''}</span>
      </div>
      <Card>
        {!q.data ? (
          <Spinner />
        ) : q.data.items.length === 0 ? (
          <Empty>No quotes match these filters.</Empty>
        ) : (
          <div className="-mx-4 -my-4 overflow-x-auto">
            <table className="w-full text-[13px]">
              <caption className="sr-only">Saved quotes</caption>
              <thead>
                <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                  <th scope="col" className="py-2 pl-4 font-medium">Quote</th>
                  <th scope="col" className="py-2 font-medium">Customer</th>
                  <th scope="col" className="py-2 font-medium">Date</th>
                  <th scope="col" className="py-2 font-medium">Book</th>
                  <th scope="col" className="py-2 text-right font-medium">Books</th>
                  <th scope="col" className="py-2 text-right font-medium">Swatches</th>
                  <th scope="col" className="py-2 text-right font-medium">Per book</th>
                  <th scope="col" className="py-2 text-right font-medium">Total ex VAT</th>
                  <th scope="col" className="py-2 pl-4 font-medium">Status</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Versions</th>
                </tr>
              </thead>
              <tbody>
                {q.data.items.map((r) => (
                  <tr key={r.id} className="border-b border-linen/60 last:border-0 hover:bg-paper/60">
                    <td className="py-1.5 pl-4">
                      <Link to={`/quotes/${r.id}`} className="font-mono text-[12.5px] font-medium hover:underline">
                        {r.number}
                      </Link>
                      {r.golden && <Star size={12} className="ml-1 inline text-clay" aria-label="golden quote" />}
                    </td>
                    <td className="max-w-[260px] truncate py-1.5">
                      {r.customer}
                      {r.web_source && (
                        <Badge tone="info" className="ml-1.5">
                          {r.web_source === 'chat' ? 'website chat' : 'contact form'}
                        </Badge>
                      )}
                      {r.overridden && (
                        <Badge tone="clay" className="ml-1.5">
                          override
                        </Badge>
                      )}
                    </td>
                    <td className="py-1.5 whitespace-nowrap text-ink-soft">{dateGB(r.as_of)}</td>
                    <td className="py-1.5 text-ink-soft">{humanise(r.book_type)}</td>
                    <td className="num py-1.5 text-right">{r.books}</td>
                    <td className="num py-1.5 text-right">{r.distinct_swatches}</td>
                    <td className="num py-1.5 text-right">{r.ok ? gbp(r.price_per_book) : '–'}</td>
                    <td className="num py-1.5 text-right font-medium">{r.ok ? gbp(r.total_ex_vat) : <Badge tone="alert">blocked</Badge>}</td>
                    <td className="py-1.5 pl-4">
                      <StatusBadge status={r.status} />
                      {r.lost_reason && <span className="ml-1 text-[11px] text-ink-soft">{r.lost_reason}</span>}
                    </td>
                    <td className="py-1.5 pr-4 font-mono text-[11.5px] text-ink-soft">
                      r{r.rules_version}/p{r.rates_version}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {pages > 1 && (
        <nav aria-label="Pages" className="flex items-center justify-center gap-2 text-[13px]">
          <Button size="sm" variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <span>
            Page {page + 1} of {pages}
          </span>
          <Button size="sm" variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </nav>
      )}
    </div>
  )
}
