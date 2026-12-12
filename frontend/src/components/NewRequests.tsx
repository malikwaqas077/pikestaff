import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Inbox, MessageSquare, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { get, post } from '../api/client'

export type NewRequest = {
  id: number
  source: 'chat' | 'form'
  kind: 'quote' | 'message'
  title: string
  customer: string
  quote_id: number | null
  quote_number: string | null
  received: string
  preview: string
}

function ago(iso: string) {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso + (iso.endsWith('Z') ? '' : 'Z')).getTime()) / 60000))
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const h = Math.round(mins / 60)
  return h < 24 ? `${h} h ago` : `${Math.round(h / 24)} d ago`
}

export function useNewRequests() {
  return useQuery({
    queryKey: ['requests', 'new'],
    queryFn: () => get<{ count: number; items: NewRequest[] }>('requests/new'),
    refetchInterval: 15000,
    refetchIntervalInBackground: true,
  })
}

export function useMarkReviewed() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => post<{ remaining: number }>(`requests/${id}/reviewed`, {}),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['requests'] })
      qc.invalidateQueries({ queryKey: ['quote'] })
    },
  })
}

/** Header button: how many website requests are waiting, with a list to open or mark reviewed. */
export function NewRequests() {
  const { data } = useNewRequests()
  const review = useMarkReviewed()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const count = data?.count ?? 0

  // Show the count in the browser tab too, so it is seen from another tab.
  useEffect(() => {
    const base = document.title.replace(/^\(\d+\) /, '')
    document.title = count ? `(${count}) ${base}` : base
  }, [count])

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !box.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={clsx(
          'flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-[13px] font-medium',
          count ? 'border-clay bg-clay text-white hover:bg-[#2f5a18]' : 'border-thread bg-white text-ink-soft hover:bg-linen',
        )}
      >
        <Inbox size={15} aria-hidden />
        <span className="sr-only min-[1800px]:not-sr-only">New requests</span>
        <span className={clsx('relative grid min-w-5 place-items-center rounded-full px-1.5 text-[12px] leading-5', count ? 'bg-white text-clay' : 'bg-linen')}>
          {count}
          {count > 0 && <span aria-hidden className="absolute -top-0.5 -right-0.5 h-2 w-2 animate-ping rounded-full bg-white" />}
        </span>
      </button>

      {open && (
        <div role="dialog" aria-label="New requests" className="absolute right-0 z-40 mt-2 w-[min(92vw,400px)] overflow-hidden rounded-xl border border-thread bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-linen px-4 py-2.5">
            <p className="font-semibold">New requests from the website</p>
            <button type="button" aria-label="Close" onClick={() => setOpen(false)} className="rounded p-1 text-ink-soft hover:bg-linen">
              <X size={16} />
            </button>
          </div>
          {count === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-ink-soft">Nothing waiting. New chat and contact-form requests appear here.</p>
          ) : (
            <ul className="max-h-[60vh] divide-y divide-linen overflow-y-auto">
              {data!.items.map((r) => (
                <li key={r.id} className="grid gap-1.5 px-4 py-3">
                  <div className="flex items-start gap-2">
                    <MessageSquare size={15} className="mt-0.5 shrink-0 text-clay" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{r.customer ? r.customer.replace(' (chat enquiry)', '') : r.title}</p>
                      <p className="text-xs text-ink-soft">
                        {r.source === 'chat' ? 'Website chat' : 'Contact form'} · {r.kind === 'quote' ? `${r.title} · ${r.quote_number}` : r.title} · {ago(r.received)}
                      </p>
                      {r.kind === 'message' && r.preview && <p className="mt-1 line-clamp-2 text-xs text-ink">“{r.preview.replace(/^Customer: /, '')}”</p>}
                    </div>
                  </div>
                  <div className="flex gap-2 pl-6">
                    {r.quote_id ? (
                      <Link to={`/quotes/${r.quote_id}`} onClick={() => setOpen(false)} className="rounded-md bg-ink px-2.5 py-1 text-[12.5px] font-medium text-white hover:bg-ink-soft">
                        Open draft quote
                      </Link>
                    ) : (
                      <Link to="/" onClick={() => setOpen(false)} className="rounded-md bg-ink px-2.5 py-1 text-[12.5px] font-medium text-white hover:bg-ink-soft" title="Start from an enquiry, then choose Contact form">
                        Start a quote
                      </Link>
                    )}
                    <button type="button" disabled={review.isPending} onClick={() => review.mutate(r.id)} className="rounded-md border border-thread px-2.5 py-1 text-[12.5px] hover:bg-linen">
                      Mark reviewed
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <Link to="/quotes?source=web" onClick={() => setOpen(false)} className="block border-t border-linen px-4 py-2.5 text-center text-[12.5px] underline">
            All quotes from the website
          </Link>
        </div>
      )}
    </div>
  )
}
