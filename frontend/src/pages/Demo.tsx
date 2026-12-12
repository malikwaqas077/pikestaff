import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Check, Layers, Scissors, ChartNoAxesCombined } from 'lucide-react'
import { get, post } from '../api/client'
import type { PriceResponse, QuoteSpec, VersionFull } from '../api/types'
import { Button, Card } from '../components/ui'
import { gbp } from '../lib/format'
import { useSession } from '../lib/session'

const stages = [
  { label: 'Capture expertise', icon: Scissors },
  { label: 'Price the order', icon: Layers },
  { label: 'Learn from jobs', icon: ChartNoAxesCombined },
]
type Trend = { attribute: string; value: string; metric: string; n: number; pct: number; current?: string; proposed?: string }
type Rates = { rates: { key: string; value: string }[] }

async function loadCase() {
  const original = await get<QuoteSpec>('example-spec')
  const rates = await get<VersionFull<Rates>>('knowledge/rates/live')
  const threshold = rates.payload.rates.find(r => r.key === 'heavy_fabric_gsm')?.value
  const specs = [original, { ...original, fabrics: original.fabrics.map((f, i) => i === 0 ? { ...f, weight_gsm: 650 } : f) }]
  const prices = await Promise.all(specs.map(spec => post<PriceResponse>('price', { spec })))
  const trends = await get<Trend[]>('actuals')
  const trend = trends.find(t => t.attribute === 'edge_finish' && t.value === original.edge_finish && t.metric === 'labour_min')
  return { specs, prices, threshold, trend }
}

export function Demo() {
  const [step, setStep] = useState(0)
  const [variant, setVariant] = useState(0)
  const { user, meta } = useSession()
  const nav = useNavigate()
  const demo = useQuery({ queryKey: ['demo', meta?.rules_version, meta?.rates_version], queryFn: loadCase, enabled: !!meta })
  if (demo.error) return <p role="alert">Could not load the example. <button className="underline" onClick={() => demo.refetch()}>Retry</button></p>
  if (!demo.data) return <p role="status">Loading the upholstery order…</p>
  const { specs, prices, threshold, trend } = demo.data
  const spec = specs[variant]
  const { result, approval_check } = prices[variant]
  const totals = result.totals
  const board = result.lines.find(l => l.id === 'rule_R-007')
  const rule = result.rules_applied.find(r => r.rule_id === 'R-007')
  const admin = user?.role === 'admin'
  const go = (index: number) => { setStep(index); if (index === 1 && step === 0) setVariant(1) }
  return <div className="mx-auto grid max-w-5xl gap-5">
    <header className="weave rounded-2xl border border-thread bg-white p-5 md:p-7">
      <p className="text-xs font-semibold uppercase tracking-widest text-clay">Pike Textiles · Synthetic case study</p>
      <h1 className="mt-2 font-serif text-3xl font-semibold md:text-4xl">From sample room to signed quote</h1>
      <p className="mt-3 max-w-3xl text-ink-soft">A furniture maker needs {spec.books} A4 sample books for a sofa and two armchairs. The designer has picked {spec.fabrics.length} fabrics in {spec.fabrics.reduce((n,f) => n + f.colourways.length,0)} colourways. What changes if the main velvet gets heavier?</p>
    </header>
    <nav aria-label="Demo steps" className="grid grid-cols-1 gap-2 sm:grid-cols-3">
      {stages.map(({label,icon:Icon}, i) => <button key={label} aria-current={step===i?'step':undefined} onClick={()=>go(i)}
        className={'flex items-center gap-3 rounded-xl border p-3 text-left text-sm font-semibold '+(step===i?'border-ink bg-ink text-white':'border-thread bg-white hover:bg-linen')}>
        <Icon size={19} aria-hidden/> {i+1}. {label}
      </button>)}
    </nav>
    {step===0 && <div className="grid gap-4 md:grid-cols-2">
      <Card title="What the specialist knows">
        <div className="mb-5 flex gap-3" aria-hidden>
          {['#365463','#98654b','#9a9a7a'].map((color,i)=><div key={color} className="h-20 flex-1 rounded-md shadow-sm" style={{backgroundColor:color, backgroundImage:'repeating-linear-gradient('+ (i*45)+'deg, transparent 0 2px, #ffffff18 2px 3px), repeating-linear-gradient(90deg,#0001 0 1px,transparent 1px 4px)'}}/>)}
        </div>
        <blockquote className="font-serif text-xl leading-relaxed">“When the swatches are heavy, we need a stronger board. Check the heaviest fabric before you cost the pages.”</blockquote>
        <p className="mt-3 text-xs text-ink-soft">Illustrative sampling note. The figures in this demo are estimates.</p>
      </Card>
      <Card title="How the designer can reuse it">
        <div className="grid gap-4 text-sm">
          <p>In the example rule set, R-007 checks the heaviest fabric against a threshold{threshold ? ' of '+threshold+' gsm' : ''}. When it is exceeded, the engine adds a board upgrade for each page.</p>
          <p>Alex can turn a specialist’s note into a draft. A second person checks the impact on saved quotes before a change goes live.</p>
          {admin ? <Link className="underline" to="/capture">Capture a new specialist note</Link> : <p className="text-ink-soft">Switch to Alex in the header to try Capture knowledge.</p>}
          <Link className="underline" to="/admin/rules">Inspect the rule library</Link>
        </div>
      </Card>
    </div>}
    {step===1 && <div className="grid gap-4 md:grid-cols-2">
      <Card title="Change just the velvet weight">
        <div className="grid gap-3">
          {specs.map((s,i)=><button key={i} aria-pressed={i===variant} onClick={()=>setVariant(i)}
            className={'flex flex-wrap items-center justify-between gap-2 rounded-lg border p-4 text-left '+(i===variant?'border-moss bg-moss-soft':'border-thread')}>
            <span>{s.fabrics[0].name} · {s.fabrics[0].weight_gsm} gsm</span>
            <strong>{prices[i].result.totals ? gbp(prices[i].result.totals?.subtotal_ex_vat) : 'Blocked'}</strong>
          </button>)}
          <div aria-live="polite" className="rounded-lg bg-paper p-4 text-sm">
            <p className="font-semibold">{rule?.message ?? 'R-007 did not trigger.'}</p>
            {board && <p className="mt-2">{board.quantity} pages × {gbp(board.unit_cost)} = {gbp(board.total)} in extra materials.</p>}
            <p className="mt-2">Rules v{result.rules_version} · Rates v{result.rates_version}</p>
          </div>
          <p className="text-sm">{approval_check.required?'A manager must review this quote before issue.':'No manager review flagged for this configuration.'}</p>
          <Button variant="secondary" onClick={()=>nav('/',{state:{demoSpec:spec}})}>Open this configuration in Quote</Button>
        </div>
      </Card>
      <Card title="What the customer would pay">
        {totals ? <dl className="grid gap-2 text-sm">
          {([['Materials',totals.materials],['Labour',totals.labour],['Machine time',totals.machine],['Setup',totals.setup],['Adjustments',totals.adjustments],['Base cost',totals.base_cost],['Markup ('+totals.margin_pct+'%)',totals.margin],['Delivery',totals.shipping]]).map(([label,value])=>
            <div key={label} className="flex justify-between"><dt>{label}</dt><dd>{gbp(value)}</dd></div>)}
          <div className="mt-2 flex items-center justify-between border-t border-thread pt-3"><dt>Total ex VAT</dt><dd className="font-serif text-2xl font-semibold">{gbp(totals.subtotal_ex_vat)}</dd></div>
        </dl> : <p>{result.rules_applied.filter(r=>r.severity==='block').map(r=>r.message).join(' ')}</p>}
      </Card>
    </div>}
    {step===2 && <div className="grid gap-4 md:grid-cols-2">
      <Card title="Did we allow enough labour?">
        <p className="text-sm">The sample book uses pinked edges. Compare the original labour estimates with recorded minutes on accepted jobs using the same finish.</p>
        {trend ? <div className="mt-4 rounded-xl bg-moss-soft p-4">
          <p className="font-serif text-3xl font-semibold">{Math.abs(trend.pct)}% {trend.pct>0?'over':'under'} estimate</p>
          <p className="mt-1 text-sm">Median difference in the prevailing direction across a group of {trend.n} synthetic jobs.</p>
        </div> : <p className="mt-3">There is no consistent labour difference for this finish yet.</p>}
      </Card>
      <Card title="What should change next?">
        <div className="grid gap-3 text-sm">
          <p>Ask the sampling team whether edging explains the difference. Setup or another operation could also be responsible.</p>
          {trend?.proposed && <p>One option for review is to change pinking time from <strong>{trend.current}</strong> to <strong>{trend.proposed}</strong> worker minutes per swatch.</p>}
          <p>Alex can draft a change in Insights. Jo reviews its impact before approval. Existing quotes retain their original rates.</p>
          <Link className="underline" to="/insights">Review quote vs actual</Link>
          <Link className="underline" to="/approvals">See changes awaiting review</Link>
        </div>
      </Card>
    </div>}
    <footer className="flex flex-wrap items-center justify-between gap-3">
      <span className="text-sm text-ink-soft">Exploring this example saves no quotes or rate changes.</span>
      {step<2 ? <Button onClick={()=>go(step+1)}>{step===0?'Test the heavier velvet':'Compare completed jobs'} <ArrowRight size={16}/></Button>
        : <Button onClick={()=>{setStep(0);setVariant(0)}}><Check size={16}/>Start again</Button>}
    </footer>
  </div>
}
