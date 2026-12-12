import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useNavigate} from 'react-router-dom'
import {get,post,put} from '../api/client'
import {useSession} from '../lib/session'
import {fieldClass} from '../pages/Capture'
import {Button,Card} from './ui'

const labels={labour_min:'Labour (min)',machine_min:'Machine (min)',fabric_m:'Fabric (m)',waste_pct:'Waste (%)',finish_date:'Finish date'}
type Trend={attribute:string;value:string;metric:keyof typeof labels;n:number;pct:number;stage?:string;current?:string;proposed?:string}

export function JobActuals({id}:{id:number}){
  const qc=useQueryClient()
  const url='quotes/'+id+'/actuals'
  const data=useQuery({queryKey:[url],queryFn:()=>get(url)})
  const save=useMutation({mutationFn:(form:FormData)=>put(url,Object.fromEntries(Object.keys(labels).map(k=>[k,form.get(k)]))),onSuccess:()=>{
    qc.invalidateQueries({queryKey:[url]})
    qc.invalidateQueries({queryKey:['actuals']})
  }})
  return <Card title="Actual job costs">
    {data.data && <form className="flex flex-wrap items-end gap-3" onChange={()=>save.reset()} onSubmit={e=>{e.preventDefault();save.mutate(new FormData(e.currentTarget))}}>
      {Object.entries(labels).map(([key,label])=><label key={key} className="grid gap-1 text-sm">{label}
        <input className={fieldClass} type={key==='finish_date'?'date':'number'} name={key} required min={key==='finish_date'?undefined:0} max={key==='waste_pct'?100:undefined} step="any" defaultValue={data.data.values?.[key]}/>
        <span className="text-xs text-ink-soft">{key==='finish_date'?'Actual completion':'Estimated '+data.data.estimate[key]}</span>
      </label>)}
      <Button type="submit" disabled={save.isPending}>Save actuals</Button>
    </form>}
    <p role="status">{data.error?.message||save.error?.message||(save.isSuccess?'Actuals saved':'')}</p>
  </Card>
}

export function Comparison(){
  const {user}=useSession()
  const nav=useNavigate()
  const qc=useQueryClient()
  const report=useQuery({queryKey:['actuals'],queryFn:()=>get<Trend[]>('actuals')})
  const draft=useMutation({mutationFn:(r:Trend)=>post('actuals/draft',r),onSuccess:d=>{qc.invalidateQueries({queryKey:['versions']});nav('/approvals/rates/'+d.version)}})
  return <Card title="Quote vs actual">
    <p className="mb-3 text-sm text-ink-soft">At least five jobs, 70% moving in one direction and a median difference of at least 3%. Edging proposals attribute the time difference to that stage. Check the impact before approval.</p>
    {report.data?.map(r=><div key={r.attribute+r.value+r.metric} className="flex flex-wrap items-center justify-between gap-2 border-t border-thread py-3 text-sm">
      <p><strong>{r.value.replaceAll('_',' ')}</strong> · {labels[r.metric]} {Math.abs(r.pct)}% {r.pct>0?'over':'under'} estimate · {r.n} jobs</p>
      {r.stage && <div className="flex items-center gap-3">{r.current} → {r.proposed} min per swatch
        {user?.role==='admin'?<Button disabled={draft.isPending} onClick={()=>draft.mutate(r)}>Draft rate change</Button>:<span>Admin review required</span>}</div>}
    </div>)}
    {report.data?.length===0 && <p>No consistent differences yet.</p>}
    <p role="status">{draft.error?.message||report.error?.message}</p>
  </Card>
}
