import {useMutation} from '@tanstack/react-query'
import {useState} from 'react'
import {post} from '../api/client'
import {describe} from '../components/Alternatives'
import {Button} from '../components/ui'
import {useSession} from '../lib/session'
import {fieldClass} from './Capture'

type Fields=Record<string,unknown>
type Reply={fields?:Fields;reply:string;choices?:{label:string;value:string}[];ready?:boolean;notice?:string;sent?:boolean;fixes?:Fields[]}
type Message={message?:string;change?:Fields;confirm?:boolean}
export function Chat(){
  const {meta}=useSession()
  const [text,setText]=useState('')
  const [history,setHistory]=useState<string[]>([])
  const [result,setResult]=useState<Reply>({reply:'What sample books do you need? Describe the job or start with the book type.'})
  const send=useMutation({
    mutationFn:({message='',change,confirm=false}:Message)=>post<Reply>('chat',{
      fields:{...result.fields,...change},message,confirm,transcript:history.join('\n').slice(-16000)
    }),
    onSuccess:(next,turn)=>{
      setHistory([...history,result.reply,turn.message||describe(turn.change??{})||'Confirm request'])
      setResult(next)
      setText('')
    }
  })
  return <main className="mx-auto grid max-w-2xl gap-4 p-5">
    <h1 className="font-serif text-3xl font-semibold">Pike Textiles · Sample book request</h1>
    <p className="text-sm">Synthetic demo. Use fictional details only. {meta&&!meta.ai_available?'AI unavailable. Guided chat still works.':''}</p>
    {!!history.length && <details><summary>Conversation</summary>
      {history.map((m,i)=><p key={i} className={'my-2 rounded-lg p-3 '+(i%2?'ml-8 bg-ink text-white':'mr-8 bg-white')}>{m}</p>)}
    </details>}
    {result.fields && Object.keys(result.fields).length>0 && <section className="rounded-xl border border-thread bg-white p-4">
      <h2 className="mb-3 font-serif text-lg font-semibold">Your request</h2>
      <dl className="grid grid-cols-2 gap-1 text-sm">{Object.entries(result.fields).map(([k,v])=><div className="contents" key={k}>
        <dt>{k==='colours'?'Colourways per fabric':k.replaceAll('_',' ')}</dt><dd>{String(v).replaceAll('_',' ')}</dd>
      </div>)}</dl>
      {result.ready && <p className="mt-3 text-sm">For the draft we assume customer-supplied fabric, 400 gsm and 140 cm wide. Staff will check these assumptions.</p>}
    </section>}
    <div className="grid gap-3 rounded-xl bg-white p-5" aria-live="polite">
      {result.notice && <p>{result.notice}</p>}
      <p className="font-semibold">{result.reply}</p>
      <div className="flex flex-wrap gap-2">
        {result.choices?.map(c=><Button variant="secondary" key={c.value} disabled={send.isPending} onClick={()=>send.mutate({message:c.value})}>{c.label}</Button>)}
        {result.fixes?.map((change,i)=><button key={i} disabled={send.isPending} className="rounded border border-thread p-2 text-left" onClick={()=>send.mutate({change})}>{describe(change)}</button>)}
      </div>
      {result.ready && <Button disabled={send.isPending} onClick={()=>send.mutate({confirm:true})}>Confirm and send request</Button>}
      {send.error && <p role="alert">{send.error.message}</p>}
    </div>
    {!result.sent && <form className="grid gap-3" onSubmit={e=>{e.preventDefault();if(text.trim())send.mutate({message:text})}}>
      <textarea aria-label="Your message" className={fieldClass} rows={3} maxLength={3000} placeholder="50 A4 swatch books, 100x100, 2 fabrics with 4 colours each, UK courier…" value={text} onChange={e=>setText(e.target.value)}/>
      <div className="flex justify-between"><Button type="button" variant="secondary" disabled={send.isPending} onClick={()=>send.mutate({message:'Talk to a person'})}>Talk to a person</Button>
        <Button type="submit" disabled={!text.trim()||send.isPending}>{send.isPending?'Checking…':'Send'}</Button></div>
    </form>}
    <a className="text-sm underline" href="./contact">Use the enquiry form</a>
  </main>
}
