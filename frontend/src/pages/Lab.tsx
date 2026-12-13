import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useState} from 'react'
import {Link,NavLink,useNavigate,useParams} from 'react-router-dom'
import {get,post} from '../api/client'
import {Button,Card} from '../components/ui'
import {useSession} from '../lib/session'
import {gbp} from '../lib/format'

export function useLab(path:string){
  const {user,meta}=useSession()
  return useQuery({queryKey:['lab',path,user?.id,meta?.rules_version,meta?.rates_version],queryFn:()=>get('lab/'+path),staleTime:0})
}
export function useAction(){
  const qc=useQueryClient()
  const nav=useNavigate()
  return useMutation({mutationFn:({path,data}:{path:string;data?:unknown})=>post('lab/'+path,data),
    onSuccess:d=>{
      for(const key of ['lab','versions','meta','knowledge','impact','diff'])qc.invalidateQueries({queryKey:[key]})
      if(d.version)nav('/approvals/rules/'+d.version)
    }})
}
export function Worked({example}:{example:{before:string|null;after:string|null}}){
  return <p className="rounded-lg bg-linen p-3">50-book job, ex VAT · {example.before?gbp(example.before):'Blocked'} → <strong>{example.after?gbp(example.after):'Blocked'}</strong></p>
}
export function StaffReview(){
  const [amount,setAmount]=useState(15)
  const [editing,setEditing]=useState(false)
  const [note,setNote]=useState('')
  const path='review?amount='+amount
  const q=useLab(path)
  const action=useAction()
  function answer(answer:string){
    action.mutate({path,data:{answer,note}},{onSuccess:d=>{if(d.amount)setAmount(d.amount);setEditing(false)}})
  }
  return <Card title="Does this match the sampling room?">
    {q.data&&<div className="grid gap-4">
      <blockquote className="border-l-4 border-clay-soft pl-4 text-ink-soft">“Allow extra pinking time on these books.” · Synthetic specialist note</blockquote>
      <p className="text-xl font-medium">{q.data.sentence}</p>
      <Worked example={q.data.example}/>
      <div className="flex flex-wrap gap-2">
        <Button disabled={action.isPending} onClick={()=>answer('yes')}>Yes, that’s right</Button>
        <Button variant="secondary" onClick={()=>setEditing(true)}>Not quite</Button>
        <Button variant="secondary" onClick={()=>answer('no')}>No</Button>
      </div>
      {editing&&<div className="grid gap-2"><label>Correction (try “Use 12% instead”)<textarea className="block w-full rounded border p-2" value={note} onChange={e=>setNote(e.target.value)}/></label>
        <Button disabled={!note.trim()||action.isPending} onClick={()=>answer('correct')}>Review correction</Button></div>}
      <p className="text-sm">Alex can create a draft with Yes. Other staff decisions go to Audit. A second person approves changes.</p>
      {q.data.technical&&<details><summary>Show technical detail</summary><pre className="overflow-auto text-xs">{q.data.technical}</pre></details>}
    </div>}
    <p role="status">{q.error?.message||action.error?.message||action.data?.message}</p>
  </Card>
}

type Leaf={key:string;sentence:string;value:number;count:number;eligible:boolean;condition:any}
function Branch({rows,depth=0}:{rows:Leaf[];depth?:number}){
  const first=rows[0]
  if(rows.length===1)return <li className="rounded border border-thread bg-white p-2">Group {first.key} · {first.count} jobs</li>
  const c=(first.condition.and??[first.condition])[depth]
  const [field,value]=Object.values(c)[0] as [{var:string},string|number]
  return <li><span className="font-medium">{field.var.split('.')[1].replaceAll('_',' ')} {typeof value==='number'?'≤':'is not'} {String(value).replaceAll('_',' ')}?</span>
    <ul className="ml-2 border-l border-teal-light pl-3">{['0','1'].map(bit=><li key={bit} className="py-1"><span className="text-clay">{bit==='0'?'Yes':'No'} → </span><ul><Branch depth={depth+1} rows={rows.filter(r=>r.key[depth]===bit)}/></ul></li>)}</ul>
  </li>
}
export function Tree(){
  const [target,set]=useState('labour')
  const q=useLab('tree/'+target)
  const a=useAction()
  return <Card title="Learn from past jobs">
    <label>Target <select className="rounded border p-2" value={target} onChange={e=>set(e.target.value)}><option value="labour">Labour overrun %</option><option value="cost">Cost per book</option></select></label>
    <p className="my-3 text-sm">Depth 3 · {q.data?.model} · At least 10 jobs per proposal. Proposals are reminders for staff, never automatic price changes.</p>
    {q.data&&<div className="grid gap-4 md:grid-cols-2"><ul className="rounded-xl bg-linen p-4 text-sm"><Branch rows={q.data.leaves}/></ul>
      <div className="grid gap-3">{q.data.leaves.map((r:Leaf)=><div key={r.key} className={'rounded border border-thread p-3 '+(!r.eligible?'bg-gray-100 text-gray-600':'')}>
        <strong>Group {r.key}</strong><p className="my-2">{r.sentence}</p>
        <Button disabled={!r.eligible||a.isPending} onClick={()=>a.mutate({path:'tree/'+target+'/'+r.key})}>Propose as rule</Button>
      </div>)}</div></div>}
    <p role="alert">{q.error?.message||a.error?.message}</p>
  </Card>
}
export function Patterns(){
  const q=useLab('patterns'), a=useAction()
  const [notes,set]=useState<Record<string,string>>({})
  return <Card title="Suggested rules">
    <p className="mb-4">These adjustments were made to the total. Check the impact of a labour allowance before adopting it. <Link className="underline" to="/admin/rates">Review thresholds</Link></p>
    {q.data?.length===0&&<p>No outstanding suggestions at this threshold.</p>}
    {q.data?.map((p:any)=><article key={p.key} className="grid gap-3 border-t border-thread py-4">
      <h3 className="font-medium">{p.sentence}</h3><details><summary>{p.evidence}</summary>
        {p.quotes.map((r:any)=><p key={r.id}><Link className="underline" to={'/quotes/'+r.id}>{r.number}</Link> · {r.user} · {r.reason} ({r.source}, {r.pct}%)</p>)}</details>
      <div className="flex flex-wrap gap-2"><Button disabled={a.isPending} onClick={()=>a.mutate({path:'patterns/'+p.key+'/draft'})}>Draft this rule</Button>
        <input aria-label={'Dismissal reason for '+p.key} placeholder="Reason to dismiss" className="rounded border p-2" value={notes[p.key]??''} onChange={e=>set({...notes,[p.key]:e.target.value})}/>
        <Button variant="secondary" disabled={a.isPending||!notes[p.key]?.trim()} onClick={()=>a.mutate({path:'patterns/'+p.key+'/dismiss',data:{note:notes[p.key]}})}>Dismiss</Button></div>
    </article>)}
    <p role="alert">{a.error?.message||q.error?.message}</p>
  </Card>
}
function Verdicts({item}:{item:any}){
  const r=item.retrieval
  return <article className="grid gap-3 border-t border-thread py-3">
    <strong>{item.id} {item.candidate||item.sentence}</strong>
    <div className="grid gap-3 md:grid-cols-2">{[item.deterministic,r.verdict].map((v,i)=>
      <div className="rounded-lg bg-linen p-3" key={i}><p className="text-sm">{i?'TF-IDF · '+r.model:'Condition and effect'}</p>
        <strong>{v.label.replaceAll('_',' ')} {v.match}</strong><p>{i?r.neighbours[v.match]:item.matched||r.neighbours[v.match]}</p><p className="mt-2 text-sm">{v.reason}</p></div>)}</div>
    {item.technical&&<details><summary>Show technical detail</summary><pre className="overflow-auto text-xs">{item.technical}</pre></details>}
    <details><summary>Three closest rules</summary>{Object.keys(r.neighbours).map(k=><p key={k}>{k} · {r.neighbours[k]}</p>)}</details>
  </article>
}
export function DraftCheck({version,draft}:{version:number;draft:boolean}){
  const q=useLab('sentences/'+version),a=useAction()
  const {user}=useSession()
  return <Card title="Rule review">
    {q.data?.items.map((item:any,i:number)=><Verdicts key={i} item={item}/>)}
    {q.data?.example&&<Worked example={q.data.example}/>}
    {q.data?.items.some((i:any)=>i.deterministic.label==='conflicts_with')&&<div className="grid gap-2 py-3">
      <strong>Approval blocked. Resolve conflicts in draft before approval.</strong>
      {draft&&user?.role==='admin'&&['existing','draft'].map(w=><Button key={w} disabled={a.isPending} onClick={()=>a.mutate({path:'resolve/'+version+'/'+w})}>Keep {w} rules for all conflicts</Button>)}
    </div>}
    <p role="status">{q.error?.message||a.error?.message||a.data?.message}</p>
  </Card>
}
export function Compare(){
  const [mode,set]=useState('conflict')
  const q=useLab('compare/'+mode),a=useAction()
  return <Card title="Check a proposed rule">
    <label>Candidate <select className="mb-4 rounded border p-2" value={mode} onChange={e=>set(e.target.value)}>
      <option value="conflict">Bound edges +20%</option><option value="duplicate">Bound edges +10%</option><option value="new">Pinked edges +15%</option>
    </select></label>
    {q.data&&<Verdicts item={q.data}/>}{q.error?.message||a.error?.message}
    {mode!=='duplicate'&&<Button disabled={!q.data||a.isPending} onClick={()=>a.mutate({path:'compare/'+mode})}>Open as draft</Button>}
  </Card>
}
export function Benchmark(){
  const q=useLab('eval'),a=useAction()
  return <Card title="Extraction benchmark">
    <p>Eight synthetic emails and calls. Precision measures how many proposed rules were correct. Recall measures how many expected rules were found.</p>
    <div className="my-4 flex flex-wrap gap-2">{['standard','weak'].map(m=><Button key={m} disabled={a.isPending} onClick={()=>a.mutate({path:'eval/'+m})}>Run {m} prompt</Button>)}</div>
    <p role="status">{a.isPending?'Testing eight cases…':a.error?.message||q.error?.message}</p>
    {q.data?.map((r:any)=><article className="border-t border-thread py-3" key={r.provider+r.model+r.prompt}>
      <p>{r.provider} · {r.model} · {r.prompt}</p>
      <strong>Precision {+(100*r.precision).toFixed(1)}% · Recall {+(100*r.recall).toFixed(1)}%</strong>
      <p>{r.correct} correct of {r.proposed} proposed, {r.expected} expected. Failed cases · {r.failures.join(', ')||'none'}</p>
    </article>)}
  </Card>
}
export function Provider(){
  const q=useLab('provider'),a=useAction()
  const [choice,set]=useState('')
  const selected=choice||q.data?.selected||'replay'
  return <Card title="Text model settings">
    <div className="grid gap-4">
      <p>Active model · {q.data?.model} · {q.data?.notice}</p>
      <label>Provider <select className="rounded border p-2" value={selected} onChange={e=>{set(e.target.value);a.reset()}}>
        <option value="replay">Replay (offline)</option><option value="local">Local · Ollama</option><option value="cloud">Cloud · Anthropic</option></select></label>
      <p>Saving applies to all demo users. Cloud sends text to Anthropic. Local uses the configured Ollama server. Use synthetic data only.</p>
      <div className="flex flex-wrap gap-2">{['test','save'].map(op=><Button key={op} disabled={a.isPending} onClick={()=>a.mutate({path:'provider/'+selected+'/'+op})}>{op==='test'?'Test connection':'Save provider'}</Button>)}</div>
      <p role="status">{q.error?.message||a.error?.message||(a.data&&a.data.model+' · '+a.data.elapsed_ms+' ms · '+a.data.notice)}</p>
    </div>
  </Card>
}
type Step={number:string;machine:string;start:number;end:number;due:number}
export function Schedule(){
  const [rush,set]=useState(false)
  const base=useLab('schedule?rush=false')
  const q=useLab('schedule?rush='+rush)
  const rows:Step[]=q.data?.plan??[]
  const finishes=rows.filter(r=>r.machine==='Binding')
  const order=new Map(finishes.map((r,i)=>[r.number,i+1]))
  const late=finishes.filter(r=>r.end>r.due).map(r=>r.number)
  return <Card title="Production scheduling · Prototype">
    <p>Roadmap study · Synthetic queue from saved quotes. One operator per station. Two 8-hour shifts. Minimise late jobs, then total finish time.</p>
    <div className="my-4 flex flex-wrap items-center gap-3"><Button onClick={()=>set(!rush)}>{rush?'Restore original queue':'What if we add a rush order?'}</Button>
      <p role="status">{q.error?.message||q.data?.engine||'Scheduling…'} · {late.length} late</p></div>
    <div className="grid grid-cols-2 text-center text-sm"><span>Shift 1 · 0–480 min</span><span>Shift 2 · 480–960 min</span></div>
    {['Cutting','Edge finishing','Binding'].map(m=><div key={m} className="my-2">{m}
      <div className="relative h-9 rounded bg-linen"><div className="absolute left-1/2 h-full border-l border-ink"/>
        {rows.filter(r=>r.machine===m).map(r=><div key={r.number} title={r.number+' · '+r.start+'–'+r.end} className={'absolute h-full overflow-hidden border-r border-white text-center text-sm leading-9 text-white '+(late.includes(r.number)?'bg-red-800':'bg-teal-800')} style={{left:r.start/9.6+'%',width:(r.end-r.start)/9.6+'%'}}>{order.get(r.number)}</div>)}</div></div>)}
    <ol className="mt-4 list-inside list-decimal text-sm">{finishes.map(r=>{
      const old=base.data?.plan.find((x:Step)=>x.machine==='Binding'&&x.number===r.number)
      return <li key={r.number} className={late.includes(r.number)?'text-red-800':''}>{r.number} {r.number===q.data.rush?'· Rush':''} · due {r.due} · finish {old&&old.end!==r.end?old.end+' → ':''}{r.end} min {late.includes(r.number)?'· Late':''}</li>
    })}</ol>
  </Card>
}
const panels:Record<string,[string,()=>React.ReactElement,boolean]>={
  review:['Staff review',StaffReview,false],
  tree:['Learn from jobs',Tree,true],
  patterns:["Suggested rules",Patterns,true],compare:["Rule checks",Compare,true],eval:["Benchmark",Benchmark,true],provider:["Provider",Provider,true],schedule:["Scheduling",Schedule,false],
}
export function Lab(){
  const {panel='review'}=useParams()
  const {user}=useSession()
  const [,Panel,admin]=panels[panel]??panels.review
  return <div className="mx-auto grid max-w-5xl gap-4">
    <header><h1 className="text-2xl font-semibold">KTP demonstrations</h1>
      <p className="text-sm text-ink-soft">Synthetic data · Switch to Alex for administration. <Link className="underline" to="/">Test the price check in Quote</Link></p></header>
    <nav aria-label="KTP demonstrations" className="flex flex-wrap gap-2">{Object.entries(panels).map(([key,[name]])=>
      <NavLink key={key} to={'/lab/'+key} className={'rounded-lg border border-thread px-3 py-2 text-sm '+(panel===key?'bg-ink text-white':'bg-white')}>{name}</NavLink>)}</nav>
    {admin&&user?.role!=='admin'?<p>Switch to Alex, the rules admin, to open this demo.</p>:<Panel/>}
  </div>
}
