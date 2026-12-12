import { useMutation, useQuery } from '@tanstack/react-query'
import { ChevronDown, Mail, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { get, post } from '../api/client'
import { Recording } from "../pages/Capture"
import type { IntakeResponse, Origin } from '../api/types'
import { useSession } from '../lib/session'
import { Badge, Button, Spinner } from './ui'

/** AI-01: paste a customer email, get a draft spec. The designer checks every field before pricing. */
export function IntakePanel({ onResult }: { onResult: (r: IntakeResponse, origin:Origin) => void }) {
  const { meta } = useSession()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const samples = useQuery({ queryKey: ['intake-samples'], queryFn: () => get<{ key: string; title: string; text: string }[]>('intake/samples'), enabled: open })
  const [source,setSource]=useState('email')
  const [id,setId]=useState<number>()
  const inbox=useQuery({queryKey:['enquiries'],queryFn:()=>get<Origin[]>('enquiries'),enabled:open&&source==='form',staleTime:0})
  const run=useMutation({mutationFn:(origin:Origin)=>post<IntakeResponse>('intake',origin),onSuccess:(r,origin)=>{if(r.available)onResult(r,origin)}})
  const origin={source:inbox.data?.find(x=>x.id===id)?.source??source,text,id}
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
          <span className="font-serif text-[15px] font-semibold">Start from an enquiry</span>
          <Badge tone="ai">AI draft</Badge>
          <span className="hidden text-[12.5px] text-ink-soft md:inline">Paste an enquiry, check the fields it fills, then price.</span>
          <ChevronDown size={16} className={`ml-auto text-ink-soft transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </h2>
      {open && (
        <div className="border-t border-[#f1d9a6] px-4 pt-3 pb-4">
          {meta && !meta.ai_available && (
            <p className="mb-2 rounded-md bg-warn-soft px-3 py-2 text-[12.5px] text-warn">AI unavailable. Synthetic samples support offline replay. You can also attach the enquiry and fill the form manually.</p>
          )}
          <div className="my-3 flex flex-wrap items-center gap-3 text-sm">
            {['email','phone','form'].map((v,i)=><Button key={v} disabled={run.isPending} variant={v===source?'clay':'secondary'} onClick={()=>{setSource(v);setText('');setId(undefined);run.reset()}}>{['Email','Phone call','Contact form'][i]}</Button>)}
            <a className="underline" href="./contact" target="_blank" rel="noreferrer">Open customer form</a>
            <a className="underline" href="./chat" target="_blank" rel="noreferrer">Customer chat</a>
          </div>
          {source==='phone' && <><a href="api/sample-call" className="text-sm underline">Download synthetic phone recording</a><Recording onText={setText}/></>}
          {source==='form' && <div className="my-3 grid gap-2 text-sm"><h3>Enquiries</h3>
            <button onClick={()=>inbox.refetch()} className="text-left underline">Refresh inbox</button>
            {inbox.data?.length===0 && <p>No unassigned enquiries.</p>}
            {inbox.data?.map(x=><button key={x.id} className="rounded border border-thread p-2 text-left" onClick={()=>{setSource('form');setId(x.id);setText(x.text);run.reset()}}>#{x.id} · {x.source} · {x.text.slice(0,120)}</button>)}
          </div>}
          {source==='email' && <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[12px] text-ink-soft">
            <Mail size={13} aria-hidden /> Try a synthetic enquiry:
            {samples.data?.map((s) => (
              <button key={s.key} type="button" onClick={() => setText(s.text)} className="rounded-full bg-white px-2 py-0.5 text-[12px] font-medium text-ink ring-1 ring-thread hover:bg-linen">
                {s.title}
              </button>
            ))}
          </div>}
          <label htmlFor="intake-text" className="sr-only">
            Original enquiry
          </label>
          <textarea
            id="intake-text"
            rows={7}
            value={text}
            onChange={(e) => setText(e.target.value)}
            readOnly={source==="form"} placeholder="Paste an enquiry. The original will be attached when you save the quote."
            className="w-full rounded-md border border-thread bg-white px-3 py-2 font-mono text-[12.5px] leading-relaxed"
          />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Button type="button" variant="clay" disabled={text.trim().length < 10 || run.isPending} onClick={() => run.mutate(origin)}>
              <Sparkles size={15} /> Draft the spec
            </Button>
            <Button variant="secondary" disabled={!text.trim()||run.isPending} onClick={()=>onResult({available:true,spec:{},fields:{},ask_customer:[],dropped:[]},origin)}>Attach and enter manually</Button>
            {run.error && <p role="alert">{run.error.message}</p>}
            {run.isPending && <Spinner label="Reading the enquiry…" />}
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
