import {useMutation} from '@tanstack/react-query'
import {useEffect, useRef, useState} from 'react'
import {post} from '../api/client'
import {Button} from '../components/ui'
import {useSession} from '../lib/session'
import {BrandCredit, CustomerBrand} from '../components/CustomerBrand'

type Fields=Record<string,unknown>
type Choice={label:string;value:string}
type Reply={
  fields?:Fields;reply:string;choices?:Choice[];ready?:boolean;notice?:string;sent?:boolean;fixes?:Fields[];ai?:boolean
  asking?:string;input?:'choice'|'number'|'date'|'text'|'email';placeholder?:string;hint?:string;progress?:{done:number;total:number}
}
type Turn={message?:string;shown?:string;change?:Fields;confirm?:boolean}
type Line={who:'assistant'|'customer';text:string;notice?:string}

const GREETING='Hello, I can help you request a quote for fabric sample books. Pick an option below, or tell me about the job in your own words, for example the range it is for, how many books you need and when.'
const START:Reply={reply:GREETING,asking:'book_type',input:'choice',choices:[
  {label:'Swatch book (bound)',value:'swatch_book'},{label:'Ring binder',value:'ring_binder'},{label:'Hanger card',value:'hanger_card'},{label:'Waterfall',value:'waterfall'}]}

// Summary rows, in the order a customer thinks about the job.
const ROWS:[string,string][]=[['book_type','Book type'],['books','Number of books'],['book_size','Page size'],['swatch_size','Swatch size'],
  ['fabrics','Fabrics'],['fabric_weight','Fabric weight'],['supply','Fabric supply'],['edge_finish','Edge finish'],['eco_build','Eco build'],
  ['cover','Cover'],['cover_graphics','Cover branding'],['binding','Binding'],['date_required','Needed by'],['shipping','Delivery'],
  ['delivery_postcode','Postcode'],['contact_name','Name'],['company','Company'],['email','Email'],['notes','Notes']]
const LABEL=Object.fromEntries(ROWS)

function niceDate(v:string){return new Date(v+'T12:00').toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'long',year:'numeric'})}

export function Chat(){
  const {meta}=useSession()
  const [text,setText]=useState('')
  const [date,setDate]=useState('')
  const [lines,setLines]=useState<Line[]>([{who:'assistant',text:GREETING}])
  const [result,setResult]=useState<Reply>(START)
  // Remember the label of every option offered, so the summary reads "Bookcloth wrapped", not "bookcloth_wrapped".
  const [labels,setLabels]=useState<Record<string,Record<string,string>>>({book_type:Object.fromEntries(START.choices!.map(c=>[c.value,c.label]))})
  const end=useRef<HTMLDivElement>(null)
  const input=useRef<HTMLTextAreaElement>(null)

  const pretty=(key:string,v:unknown):string=>{
    if(['email','contact_name','company','delivery_postcode','notes'].includes(key))return String(v)
    if(v==='advise')return 'Team to advise'
    if(typeof v==='boolean')return v?'Yes':'No'
    if(key==='date_required'&&typeof v==='string')return niceDate(v)
    if(key==='swatches_per_page')return v==null?'automatic':`${v} per page`
    const known=labels[key]?.[String(v)]
    if(known)return known.replace(/ \(.*\)$/,'')
    if(key==='swatch_size'&&typeof v==='string')return v.replace('x',' × ')+' mm'
    if(key==='book_size'&&typeof v==='string')return v.toUpperCase()
    const s=String(v).replaceAll('_',' ').replace(/\buk\b/i,'UK')
    return s.charAt(0).toUpperCase()+s.slice(1)
  }
  const changeText=(change:Fields)=>Object.entries(change).map(([k,v])=>`${LABEL[k]??k.replaceAll('_',' ')}: ${pretty(k,v)}`).join(' · ')

  const send=useMutation({
    mutationFn:({message='',change,confirm=false}:Turn)=>post<Reply>('chat',{
      fields:{...result.fields,...change},message,confirm,
      transcript:lines.map(l=>(l.who==='assistant'?'Assistant: ':'Customer: ')+l.text).join('\n').slice(-16000),
    }),
    onMutate:turn=>{
      const said=turn.shown??turn.message??(turn.change?changeText(turn.change):'Confirm and send request')
      setLines(l=>[...l,{who:'customer',text:said}])
      setText('');setDate('')
    },
    onSuccess:next=>{
      setLines(l=>[...l,{who:'assistant',text:next.reply,notice:next.notice}])
      setResult(r=>({...next,fields:next.fields??r.fields}))
      if(next.asking&&next.choices?.length)setLabels(m=>({...m,[next.asking!]:{...m[next.asking!],...Object.fromEntries(next.choices!.map(c=>[c.value,c.label]))}}))
    },
    onError:()=>setLines(l=>l.slice(0,-1)),
  })

  useEffect(()=>{end.current?.scrollIntoView?.({behavior:'smooth',block:'end'})},[lines,send.isPending])
  useEffect(()=>{if(!send.isPending&&!result.sent)input.current?.focus()},[send.isPending,result.sent])

  const submit=()=>{if(text.trim()&&!send.isPending)send.mutate({message:text.trim()})}
  const busy=send.isPending
  const f=result.fields??{}
  const kinds=(f.fabric_kinds as string[]|undefined)??[]
  const colours=(f.colours as number[]|undefined)??[]
  const count=(f.fabric_count as number|undefined)??colours.length
  const summary=ROWS.flatMap(([k,label])=>{
    if(k==='fabrics'){
      if(!count)return []
      const parts=Array.from({length:count},(_,i)=>`${kinds[i]??`Fabric ${i+1}`}${colours[i]?`, ${colours[i]} colourways`:''}`)
      return [[label,parts.join('; ')]]
    }
    if(!(k in f)||f[k]===''||(k==='notes'&&!f[k]))return []
    return [[label,pretty(k,f[k])]]
  })
  const progress=result.progress
  const pct=progress?Math.round(100*progress.done/Math.max(progress.total,1)):0
  const today=new Date().toISOString().slice(0,10)
  const showOptions=!busy&&!result.sent

  return <main className="mx-auto grid max-w-5xl gap-5 p-4 sm:p-6 lg:grid-cols-[1fr_300px]">
    <header className="grid gap-3 lg:col-span-2">
      <CustomerBrand/>
      <h1 className="font-serif text-2xl font-medium text-teal">Sample book request</h1>
      <p className="mt-1 text-sm text-ink-soft">
        Synthetic demo: please use fictional details. {meta?.ai_available?'Replies are written by an AI assistant. Prices are only ever set by our team.':'AI is unavailable, so this is a guided chat.'}
      </p>
    </header>

    <section className="flex h-[calc(100dvh-8.5rem)] min-h-[480px] min-w-0 flex-col overflow-hidden rounded-2xl border border-thread bg-white shadow-sm" aria-label="Chat">
      <div className="border-b border-thread bg-linen/60 px-4 py-3">
        <div className="flex items-center gap-3">
          <span aria-hidden className="grid h-9 w-9 place-items-center rounded-full bg-white ring-1 ring-thread"><img src="./brand/pike-mark.png" alt="" className="h-6 w-6"/></span>
          <div className="flex-1 leading-tight"><p className="font-semibold">Pike sampling assistant</p>
            <p className="text-xs text-ink-soft">{busy?'typing…':result.sent?'Request sent':'Usually replies in a few seconds'}</p></div>
          {progress&&!result.sent&&<span className="text-xs text-ink-soft">{result.ready?'All done':`${progress.done} of ${progress.total}`}</span>}
        </div>
        {progress&&<div className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-white" role="progressbar" aria-label="Request progress" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full rounded-full bg-moss transition-all duration-500" style={{width:`${result.sent?100:pct}%`}}/>
        </div>}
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

        {showOptions&&<div className="grid gap-2 pl-1">
          {!!result.choices?.length&&<div className="flex flex-wrap gap-2" role="group" aria-label="Answer options">
            {result.choices.map(c=><button key={c.value} onClick={()=>send.mutate({message:c.value,shown:c.label})}
              className={'rounded-full border px-3.5 py-1.5 text-sm transition-colors '+(c.value==='advise'
                ?'border-dashed border-ink/30 bg-white text-ink-soft hover:border-ink hover:text-ink'
                :'border-ink/25 bg-white hover:border-ink hover:bg-linen')}>{c.label}</button>)}
          </div>}
          {result.input==='date'&&<div className="flex flex-wrap items-center gap-2">
            <label className="text-sm text-ink-soft" htmlFor="chat-date">Or pick a date</label>
            <input id="chat-date" type="date" min={today} value={date} onChange={e=>setDate(e.target.value)}
              className="h-9 rounded-lg border border-thread bg-paper px-2.5 text-sm"/>
            <Button size="sm" disabled={!date} onClick={()=>send.mutate({message:date,shown:niceDate(date)})}>Use this date</Button>
          </div>}
          {result.hint&&<p className="text-xs text-ink-soft">{result.hint}</p>}
          {!!result.fixes?.length&&<div className="grid gap-2 sm:grid-cols-2">
            {result.fixes.map((change,i)=><button key={i} onClick={()=>send.mutate({change})}
              className="rounded-xl border border-moss/40 bg-moss-soft px-3.5 py-2.5 text-left text-sm hover:border-moss">
              <span className="block text-xs font-semibold text-moss">Option {i+1}</span>{changeText(change)}</button>)}
          </div>}
          {result.ready&&<div><Button onClick={()=>send.mutate({confirm:true})}>Confirm and send request</Button></div>}
        </div>}
        {send.error&&<p role="alert" className="rounded-lg bg-alert-soft p-3 text-sm text-alert">{send.error.message}</p>}
        <div ref={end}/>
      </div>

      {result.sent
        ?<div className="border-t border-thread bg-moss-soft px-4 py-4 text-sm">Thank you. Our team will be in touch. <button className="underline" onClick={()=>location.reload()}>Start a new request</button></div>
        :<form className="flex items-end gap-2 border-t border-thread p-3" onSubmit={e=>{e.preventDefault();submit()}}>
          <textarea ref={input} aria-label="Your message" rows={1} maxLength={3000} value={text} disabled={busy}
            inputMode={result.input==='email'?'email':result.input==='number'?'numeric':'text'}
            placeholder={result.placeholder??(result.choices?.length?'Or type your own answer…':'Type your message…')}
            onChange={e=>setText(e.target.value)}
            onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit()}}}
            className="max-h-40 min-h-[44px] flex-1 resize-none rounded-xl border border-thread bg-paper px-3.5 py-2.5 text-[15px] focus:border-ink focus:outline-none"/>
          <Button type="submit" disabled={!text.trim()||busy} className="h-11 px-5">Send</Button>
        </form>}
    </section>

    <aside className="grid content-start gap-4 lg:sticky lg:top-4 lg:self-start">
      <section className="rounded-2xl border border-thread bg-white p-4">
        <h2 className="font-serif text-lg font-semibold">Your request</h2>
        {summary.length===0
          ?<p className="mt-2 text-sm text-ink-soft">Details appear here as we chat.</p>
          :<dl className="mt-3 grid gap-2 text-sm">{summary.map(([k,v])=><div key={k} className="flex justify-between gap-3 border-b border-linen pb-1.5">
            <dt className="shrink-0 text-ink-soft">{k}</dt><dd className="text-right font-medium break-words">{v}</dd></div>)}</dl>}
        {result.ready&&<p className="mt-3 rounded-lg bg-info-soft p-2.5 text-xs text-info">Our team checks the fabric details, finishes and delivery before sending you a quote.</p>}
      </section>
      <section className="rounded-2xl border border-thread bg-white p-4 text-sm">
        <p className="text-ink-soft">Prefer a person or a form?</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" disabled={busy||result.sent} onClick={()=>send.mutate({message:'Talk to a person'})}>Talk to a person</Button>
          <a className="inline-flex h-8 items-center rounded-md px-2.5 text-[13px] underline" href="./contact">Use the enquiry form</a>
        </div>
      </section>
      <BrandCredit/>
    </aside>
  </main>
}
