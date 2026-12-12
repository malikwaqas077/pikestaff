import {useQuery} from '@tanstack/react-query'
import {useState} from 'react'
import {post} from '../api/client'
import type {QuoteSpec} from '../api/types'
import {gbp} from '../lib/format'
import {Button,Card} from './ui'

type Choice={changes:Partial<QuoteSpec>;price:string;volumes:number}
export function describe(changes:Record<string,unknown>){
  return Object.entries(changes).map(([key,v])=>key.replaceAll('_',' ')+' → '+String(v??'automatic').replaceAll('_',' ')).join(' · ')
}

export function Alternatives({spec,blocked,apply}:{spec:QuoteSpec;blocked:boolean;apply?:(spec:QuoteSpec)=>void}){
  const [cheapest,setCheapest]=useState(false)
  const choices=useQuery({queryKey:['alternatives',spec,cheapest],enabled:blocked||cheapest,
    queryFn:()=>post<Choice[]>('alternatives?cheapest='+cheapest,spec)})
  if(!blocked&&!cheapest)return <Button variant="secondary" onClick={()=>setCheapest(true)}>Cheapest valid version of this book</Button>
  return <Card title={cheapest?'Cheapest valid version':'Fix it for me'}>
    <div className="grid gap-3 text-sm">
      <p>Live rates, ex VAT. Applying a change clears manual overrides.</p>
      {choices.isFetching && <p>Checking combinations…</p>}
      {choices.error && <p role="alert">{choices.error.message}</p>}
      {choices.data?.length===0 && <p>No valid combination found. Check the requirements with the customer.</p>}
      {choices.data?.map((c,i)=><div key={i} className="grid gap-2 border-t border-thread pt-2">
        <strong>{gbp(c.price)} · {c.volumes} {c.volumes===1?'volume':'volumes'}</strong>
        <p>{describe(c.changes)||'Already the cheapest configuration'}</p>
        {apply && !!Object.keys(c.changes).length && <Button onClick={()=>apply({...spec,...c.changes})}>Apply changes</Button>}
      </div>)}
      {blocked && <button className="underline" onClick={()=>setCheapest(!cheapest)}>{cheapest?'Show closest alternatives':'Cheapest valid version of this book'}</button>}
    </div>
  </Card>
}
