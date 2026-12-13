import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { post } from '../api/client'
import type { PriceResponse } from '../api/types'
import { gbp } from '../lib/format'
import { Button, Card } from './ui'

export function PriceCheck({data}:{data:PriceResponse}){
  const broken=useMutation({mutationFn:()=>post('lab/broken')})
  const m=data.ml_check
  if(!m)return null
  return <Card title="Historical price check">
    <div className="grid gap-2 text-sm">
      <p>Typical for similar jobs <strong>{gbp(m.typical)}</strong> · tree range {gbp(m.low)}–{gbp(m.high)}</p>
      <p className={m.novel||m.unusual?'font-medium text-alert':'text-moss'}>This quote {gbp(data.result.totals?.subtotal_ex_vat)} ({m.pct>0?'+':''}{m.pct}%). {m.novel?'Unfamiliar specification. ':''}{m.novel||m.unusual?'Send for review.':'Within tolerance.'}</p>
      <p className="text-xs text-ink-soft">Synthetic history · {m.version} · {m.threshold}% threshold. This check never changes the price.</p>
      <details><summary className="cursor-pointer underline">Five closest jobs</summary>
        {data.ml_similar?.map(q=><Link key={q.id} className="block py-1 underline" to={'/quotes/'+q.id}>{q.number} · {q.books} books · {gbp(q.total)}</Link>)}
      </details>
      <Button variant="secondary" disabled={broken.isPending} onClick={()=>broken.mutate()}>Test a broken rate</Button>
      {broken.data && <p role="status" className="rounded bg-warn-soft p-3">50-book example · temporary £100/hour labour rate. Engine {gbp(broken.data.price)} ({broken.data.check.pct}%). {broken.data.check.unusual?'Flagged for review.':'Within tolerance.'} No live change.</p>}
      {broken.error && <p role="alert">{broken.error.message}</p>}
    </div>
  </Card>
}
