import { useQuery } from '@tanstack/react-query'
import { Fragment, useState } from 'react'
import { get } from '../api/client'
import type { AuditEvent } from '../api/types'
import { Badge, Card, Empty, Spinner } from '../components/ui'
import { dateTimeGB, humanise } from '../lib/format'

const ENTITIES = ['', 'quote', 'rules', 'rates', 'suggestion', 'intake']

/** WF-04: append-only log of who changed what, when and why. */
export function Audit() {
  const [entity, setEntity] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const q = useQuery({ queryKey: ['audit', entity], queryFn: () => get<AuditEvent[]>(`audit?limit=300${entity ? `&entity=${entity}` : ''}`) })
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="font-serif text-2xl font-semibold tracking-tight">Audit log</h1>
          <p className="text-[13px] text-ink-soft">Append-only: the database refuses edits and deletes to these rows. The seeded history is synthetic.</p>
        </div>
        <label className="flex items-center gap-2 text-[13px]">
          <span className="text-ink-soft">Show</span>
          <select value={entity} onChange={(e) => setEntity(e.target.value)} className="h-8 rounded-md border border-thread px-2">
            {ENTITIES.map((e) => (
              <option key={e} value={e}>
                {e ? humanise(e) : 'Everything'}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Card>
        {!q.data ? (
          <Spinner />
        ) : !q.data.length ? (
          <Empty>No events.</Empty>
        ) : (
          <div className="-mx-4 -my-4 overflow-x-auto">
            <table className="w-full text-[13px]">
              <caption className="sr-only">Audit events, newest first</caption>
              <thead>
                <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                  <th scope="col" className="py-2 pl-4 font-medium">When</th>
                  <th scope="col" className="py-2 font-medium">Who</th>
                  <th scope="col" className="py-2 font-medium">Action</th>
                  <th scope="col" className="py-2 font-medium">What</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Note</th>
                </tr>
              </thead>
              <tbody>
                {q.data.map((e) => (
                  <Fragment key={e.id}>
                    <tr className="border-b border-linen/60 align-top">
                      <td className="py-1.5 pl-4 whitespace-nowrap text-ink-soft">{dateTimeGB(e.at)}</td>
                      <td className="py-1.5">
                        {e.user} <span className="text-[11px] text-ink-soft">({e.role})</span>
                      </td>
                      <td className="py-1.5">
                        <Badge tone={e.action.includes('approved') ? 'ok' : e.action.includes('reject') ? 'alert' : e.action === 'override' ? 'clay' : e.action.startsWith('ai') ? 'ai' : 'neutral'}>{e.action.replace(/_/g, ' ')}</Badge>
                      </td>
                      <td className="py-1.5">
                        <span className="text-ink-soft">{e.entity}</span> <span className="font-mono text-[12px]">{e.entity_id}</span>
                        {(e.before || e.after) && (
                          <button type="button" className="ml-2 text-[11.5px] text-info underline" aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>
                            {open === e.id ? 'hide' : 'details'}
                          </button>
                        )}
                      </td>
                      <td className="max-w-[360px] py-1.5 pr-4 text-ink-soft">{e.note}</td>
                    </tr>
                    {open === e.id && (
                      <tr className="border-b border-linen/60 bg-paper/60">
                        <td colSpan={5} className="px-4 py-2">
                          <div className="grid gap-3 md:grid-cols-2">
                            <pre className="overflow-x-auto rounded bg-white p-2 text-[11.5px] ring-1 ring-thread">
                              <span className="text-ink-soft">before </span>
                              {JSON.stringify(e.before, null, 2)}
                            </pre>
                            <pre className="overflow-x-auto rounded bg-white p-2 text-[11.5px] ring-1 ring-thread">
                              <span className="text-ink-soft">after </span>
                              {JSON.stringify(e.after, null, 2)}
                            </pre>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
