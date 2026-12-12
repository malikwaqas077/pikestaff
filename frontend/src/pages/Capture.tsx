import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, get, post } from '../api/client'
import { Button, Card } from '../components/ui'
import { useSession } from '../lib/session'

type Segment = { start: number; text: string }
type Proposal = { source: string; rule: object; error?: string; at?: number | null }
type Demo = { key: string; title: string; speaker: string; text: string; segments: Segment[] }
const clock = (t: number) => Math.floor(t / 60) + ':' + String(Math.floor(t % 60)).padStart(2, '0')
type Edit = Proposal & { json: string; decision: string }

export function Recording({onText, seek}: {onText: (text:string, segments:Segment[])=>void; seek?:number}) {
  const [url,setUrl] = useState('')
  const audio = useRef<HTMLAudioElement>(null)
  useEffect(()=>()=>{if(url) URL.revokeObjectURL(url)},[url])
  useEffect(()=>{if(audio.current && seek!=null) audio.current.currentTime=seek},[seek])
  const upload=useMutation({
    mutationFn:(file:File)=>api<Segment[]>('transcribe/'+file.name.split('.').pop()?.toLowerCase(),{
      method:'POST',body:file,headers:{'Content-Type':'application/octet-stream'}
    }),
    onSuccess:segments=>onText(segments.map(x=>x.text.trim()).join(' '),segments)
  })
  return <div className="grid gap-2 text-sm">
    <label>Transcribe audio · MP3, M4A or WAV, up to 24 MB
      <input type="file" accept=".mp3,.m4a,.wav" disabled={upload.isPending}
        className="block my-2 file:rounded file:bg-linen file:p-2" onChange={e=>{
          const f=e.target.files?.[0]
          if(f){setUrl(URL.createObjectURL(f));onText('',[]);upload.mutate(f)}
        }}/>
    </label>
    {url && <audio ref={audio} controls src={url}/>}
    {upload.isPending && <p>Transcribing…</p>}
    {upload.error && <p role="alert">{upload.error.message}</p>}
  </div>
}

export const fieldClass='w-full rounded-md border border-thread bg-white px-3 py-2 text-sm'
export function Capture(){
  const {user,meta}=useSession()
  const navigate=useNavigate()
  const qc=useQueryClient()
  const [text,setText]=useState('')
  const [segments,setSegments]=useState<Segment[]>([])
  const [seek,setSeek]=useState<number>()
  const [audio,setAudio]=useState(false)
  const [speaker,setSpeaker]=useState('')
  const [rows,setRows]=useState<Edit[]>([])
  const admin=user?.role==='admin'
  const demos=useQuery({queryKey:['capture'],queryFn:()=>get<Demo[]>('capture'),enabled:admin})
  const run=useMutation({mutationFn:()=>post<{items?:Proposal[];error?:string;model:string}>('capture',{text,segments:segments.length?segments:undefined}),
    onSuccess:data=>setRows((data.items??[]).map(x=>({...x,json:JSON.stringify(x.rule,null,2),decision:''})))})
  const save=useMutation({mutationFn:async()=>post('capture/review',rows.map(r=>({
    source:r.source,decision:r.decision,rule:r.decision==='accept'?JSON.parse(r.json):r.rule
  }))),onSuccess:d=>{setRows([]);qc.invalidateQueries({queryKey:["versions"]});if(d.version)navigate('/approvals/rules/'+d.version)}})
  function load(value:string,parts:Segment[]=[],who=''){setRows([]);setText(value);setSegments(parts);setSpeaker(who);run.reset();save.reset()}
  if(!admin)return <p>Switch to Alex, the rules admin, to capture knowledge.</p>
  return <div className="mx-auto grid max-w-4xl gap-4">
    <h1 className="font-serif text-2xl font-semibold">Capture knowledge</h1>
    <Card title="Specialist notes or recording">
      <div className="grid gap-3">
        <Recording onText={(t,p)=>{setAudio(true);load(t,p)}} seek={seek}/>
        <label className="text-sm">Upload notes <input type="file" accept=".txt,.md" onChange={async e=>{const f=e.target.files?.[0];if(f)load(await f.text())}}/></label>
        <div className="flex flex-wrap items-center gap-2 text-sm">Synthetic transcripts
          {(demos.data??[]).map(d=><Button key={d.key} variant="secondary" onClick={()=>{setAudio(false);load(d.text,d.segments,d.speaker)}}>{d.title}</Button>)}
        </div>
        {!meta?.ai_available && <p className="text-sm">AI unavailable. The synthetic transcripts replay stored proposals, which go through the same checks.</p>}
        {!!segments.length && <ol aria-label="Timestamped transcript" className="grid gap-1 rounded-md bg-paper p-3 text-sm">{speaker && <li className="text-xs text-ink-soft">{speaker}</li>}{segments.map((x,i)=><li key={i}><span className="mr-2 font-mono text-xs text-ink-soft">{clock(x.start)}</span>{x.text}</li>)}</ol>}
        <textarea className={fieldClass} aria-label="Transcript or notes" rows={6} value={text} onChange={e=>{setAudio(false);load(e.target.value)}}/>
        <Button disabled={!text.trim()||run.isPending} onClick={()=>run.mutate()}>{run.isPending?'Reading…':'Propose rules'}</Button>
        <p role="status">{run.error?.message||run.data?.error||(run.data?.items?.length===0?'No supported rules found in these notes.':run.data?.model)}</p>
      </div>
    </Card>
    {rows.map((r,i)=>{
      const edit=(patch:Partial<Edit>)=>setRows(rows.map((v,j)=>i===j?{...v,...patch}:v))
      return <Card key={i} title={'Proposal '+(i+1)}>
        <blockquote className="mb-3 border-l-2 border-clay pl-3">“{r.source}”{r.at!=null && <> <span className="font-mono text-xs text-ink-soft">at {clock(r.at)}</span>{audio && <button className="ml-2 underline" onClick={()=>{setSeek(undefined);requestAnimationFrame(()=>setSeek(r.at!))}}>Play from here</button>}</>}</blockquote>
        {r.error && <p role="alert">{r.error}</p>}
        <textarea aria-label={'Edit rule '+(i+1)} className={fieldClass+' font-mono'} rows={12} value={r.json} onChange={e=>edit({json:e.target.value,decision:''})}/>
        <div className="flex items-center gap-3"><Button onClick={()=>edit({decision:'accept'})}>Accept</Button>
          <Button variant="secondary" onClick={()=>edit({decision:'reject'})}>Reject</Button>{r.decision}</div>
      </Card>
    })}
    {!!rows.length && <Button disabled={save.isPending||rows.some(r=>!r.decision)} onClick={()=>save.mutate()}>Save decisions and draft accepted rules</Button>}
    {save.error && <p role="alert">{save.error.message}</p>}
    {save.isSuccess && !rows.length && <p>Review saved.</p>}
  </div>
}
