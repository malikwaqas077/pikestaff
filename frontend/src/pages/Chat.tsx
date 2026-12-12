import {useMutation} from '@tanstack/react-query'
import {useEffect, useRef, useState} from 'react'
import {post} from '../api/client'
import {Button} from '../components/ui'
import {useSession} from '../lib/session'

type Fields=Record<string,unknown>
type Choice={label:string;value:string}
type Reply={fields?:Fields;reply:string;choices?:Choice[];ready?:boolean;notice?:string;sent?:boolean;fixes?:Fields[];ai?:boolean}
type Turn={message?:string;shown?:string;change?:Fields;confirm?:boolean}
type Line={who:'assistant'|'customer';text:string;notice?:string}

const GREETING='Hello, I can help you request a quote for fabric sample books. Tell me about the job in your own words, for example the range it is for, how many books you need and when.'

const LABELS:Record<string,string>={book_type:'Book type',book_size:'Book size',swatch_size:'Swatch size',colours:'Fabrics and colourways',books:'Number of books',date_required:'Needed by',shipping:'Delivery',edge_finish:'Edge finish',cover:'Cover',binding:'Binding',eco_build:'Eco build'}

function pretty(key:string,v:unknown):string{
  if(key==='colours'&&Array.isArray(v))return `${v.length} fabric${v.length>1?'s':''}: ${v.join(', ')} colourways`
  if(key==='swatch_size'&&typeof v==='string')return v.replace('x',' × ')+' mm'
  if(key==='book_size'&&typeof v==='string')return v.toUpperCase()
  if(key==='date_required'&&typeof v==='string')return new Date(v+'T12:00').toLocaleDateString('en-GB',{day:'numeric',month:'long',year:'numeric'})
  if(typeof v==='boolean')return v?'Yes':'No'
  const s=String(v).replaceAll('_',' ').replace(/\buk\b/i,'UK')
  return s.charAt(0).toUpperCase()+s.slice(1)
}

function changeText(change:Fields){
  return Object.entries(change).map(([k,v])=>`${(LABELS[k]??k.replaceAll('_',' '))}: ${v==null?'automatic':pretty(k,v)}`).join(' · ')
}

export function Chat(){
  const {meta}=useSession()
  const [text,setText]=useState('')
  const [lines,setLines]=useState<Line[]>([{who:'assistant',text:GREETING}])
  const [result,setResult]=useState<Reply>({reply:GREETING})
  const end=useRef<HTMLDivElement>(null)
  const input=useRef<HTMLTextAreaElement>(null)

  const send=useMutation({
    mutationFn:({message='',change,confirm=false}:Turn)=>post<Reply>('chat',{
      fields:{...result.fields,...change},message,confirm,
      transcript:lines.map(l=>(l.who==='assistant'?'Assistant: ':'Customer: ')+l.text).join('\n').slice(-16000),
    }),
    onMutate:turn=>{
      const said=turn.shown??turn.message??(turn.change?changeText(turn.change):'Confirm and send request')
      setLines(l=>[...l,{who:'customer',text:said}])
      setText('')
    },
    onSuccess:next=>{
      setLines(l=>[...l,{who:'assistant',text:next.reply,notice:next.notice}])
      setResult(r=>({...next,fields:next.fields??r.fields}))
    },
    onError:()=>setLines(l=>l.slice(0,-1)),
  })

  useEffect(()=>{end.current?.scrollIntoView?.({behavior:'smooth',block:'end'})},[lines,send.isPending])
  useEffect(()=>{if(!send.isPending&&!result.sent)input.current?.focus()},[send.isPending,result.sent])

  const submit=()=>{if(text.trim()&&!send.isPending)send.mutate({message:text.trim()})}
  const fields=Object.entries(result.fields??{})
  const busy=send.isPending

  return <main className="mx-auto grid max-w-5xl gap-5 p-4 sm:p-6 lg:grid-cols-[1fr_300px]">
    <header className="lg:col-span-2">
      <h1 className="font-serif text-3xl font-semibold">Pike Textiles · Sample book request</h1>
      <p className="mt-1 text-sm text-ink-soft">
        Synthetic demo: please use fictional details. {meta?.ai_available?'Replies are written by an AI assistant. Prices are only ever set by our team.':'AI is unavailable, so this is a guided chat.'}
      </p>
    </header>

    <section className="flex h-[calc(100dvh-8.5rem)] min-h-[480px] min-w-0 flex-col overflow-hidden rounded-2xl border border-thread bg-white shadow-sm" aria-label="Chat">
      <div className="flex items-center gap-3 border-b border-thread bg-linen/60 px-4 py-3">
        <span aria-hidden className="grid h-9 w-9 place-items-center rounded-full bg-ink font-serif text-white">P</span>
        <div className="leading-tight"><p className="font-semibold">Pike sampling assistant</p>
          <p className="text-xs text-ink-soft">{busy?'typing…':'Usually replies in a few seconds'}</p></div>
      </div>

      <div role="log" aria-live="polite" aria-label="Conversation" className="flex flex-1 flex-col gap-3 overflow-y-auto px-4 py-5">
        {lines.map((l,i)=><div key={i} className={'flex '+(l.who==='customer'?'justify-end':'justify-start')}>
          <div className={'max-w-[85%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap '+
            (l.who==='customer'?'rounded-br-sm bg-ink text-white':'rounded-bl-sm bg-paper text-ink')}>
            {l.notice&&<p className="mb-1 text-xs text-warn">{l.notice}</p>}
            <span className="sr-only">{l.who==='customer'?'You: ':'Assistant: '}</span>{l.text}
          </div>
        </div>)}
        {busy&&<div className="flex justify-start" aria-label="Assistant is typing">
          <div className="flex gap-1 rounded-2xl rounded-bl-sm bg-paper px-4 py-3.5">
            {[0,150,300].map(d=><span key={d} className="h-2 w-2 animate-bounce rounded-full bg-ink-soft/60" style={{animationDelay:d+'ms'}}/>)}
          </div>
        </div>}

        {!busy&&!result.sent&&(result.choices?.length||result.fixes?.length||result.ready)?<div className="flex flex-wrap gap-2 pl-1">
          {result.choices?.map(c=><button key={c.value} onClick={()=>send.mutate({message:c.value,shown:c.label})}
            className="rounded-full border border-ink/25 bg-white px-3.5 py-1.5 text-sm hover:border-ink hover:bg-linen">{c.label}</button>)}
          {result.fixes?.map((change,i)=><button key={i} onClick={()=>send.mutate({change})}
            className="rounded-xl border border-moss/40 bg-moss-soft px-3.5 py-2 text-left text-sm hover:border-moss">
            <span className="block text-xs font-semibold text-moss">Option {i+1}</span>{changeText(change)}</button>)}
          {result.ready&&<Button onClick={()=>send.mutate({confirm:true})}>Confirm and send request</Button>}
        </div>:null}
        {send.error&&<p role="alert" className="rounded-lg bg-alert-soft p-3 text-sm text-alert">{send.error.message}</p>}
        <div ref={end}/>
      </div>

      {result.sent
        ?<div className="border-t border-thread bg-moss-soft px-4 py-4 text-sm">Thank you. Our team will be in touch. <button className="underline" onClick={()=>location.reload()}>Start a new request</button></div>
        :<form className="flex items-end gap-2 border-t border-thread p-3" onSubmit={e=>{e.preventDefault();submit()}}>
          <textarea ref={input} aria-label="Your message" rows={1} maxLength={3000} value={text} disabled={busy}
            placeholder="Type your message…"
            onChange={e=>setText(e.target.value)}
            onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit()}}}
            className="max-h-40 min-h-[44px] flex-1 resize-none rounded-xl border border-thread bg-paper px-3.5 py-2.5 text-[15px] focus:border-ink focus:outline-none"/>
          <Button type="submit" disabled={!text.trim()||busy} className="h-11 px-5">Send</Button>
        </form>}
    </section>

    <aside className="grid content-start gap-4 lg:sticky lg:top-4 lg:self-start">
      <section className="rounded-2xl border border-thread bg-white p-4">
        <h2 className="font-serif text-lg font-semibold">Your request</h2>
        {fields.length===0
          ?<p className="mt-2 text-sm text-ink-soft">Details appear here as we chat.</p>
          :<dl className="mt-3 grid gap-2 text-sm">{fields.map(([k,v])=><div key={k} className="flex justify-between gap-3 border-b border-linen pb-1.5">
            <dt className="text-ink-soft">{LABELS[k]??k.replaceAll('_',' ')}</dt><dd className="text-right font-medium">{pretty(k,v)}</dd></div>)}</dl>}
        {result.ready&&<p className="mt-3 rounded-lg bg-info-soft p-2.5 text-xs text-info">For the draft we assume customer-supplied fabric, 400 gsm and 140 cm wide. Our team checks these before quoting.</p>}
      </section>
      <section className="rounded-2xl border border-thread bg-white p-4 text-sm">
        <p className="text-ink-soft">Prefer a person or a form?</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" disabled={busy||result.sent} onClick={()=>send.mutate({message:'Talk to a person'})}>Talk to a person</Button>
          <a className="inline-flex h-8 items-center rounded-md px-2.5 text-[13px] underline" href="./contact">Use the enquiry form</a>
        </div>
      </section>
    </aside>
  </main>
}
