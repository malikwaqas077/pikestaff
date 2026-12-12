import clsx from 'clsx'
import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { Option, Rule, RulesPayload } from '../api/types'
import { DescribeRule } from '../components/DescribeRule'
import { DraftBar, useEditable } from '../components/DraftBar'
import { Badge, Button, Card, ErrorList, Field, inputCls, Modal, Spinner } from '../components/ui'
import { humanise } from '../lib/format'
import { type Built, buildLogic, type Clause, OP_LABEL, type Op, OPTION_FIELDS, parseLogic, toText, valueLabel, VARIABLES } from '../lib/logic'
import { useSession } from '../lib/session'

const TYPE_TONE: Record<string, 'alert' | 'warn' | 'info' | 'clay'> = { constraint: 'alert', warning: 'warn', derivation: 'info', pricing_modifier: 'clay' }

const ACTIONS: { key: string; label: string; type: Rule['type'] }[] = [
  { key: 'block', label: 'Block the quote', type: 'constraint' },
  { key: 'warn', label: 'Show a warning', type: 'warning' },
  { key: 'info', label: 'Show a note', type: 'warning' },
  { key: 'set_limit', label: 'Set a limit', type: 'constraint' },
  { key: 'disallow', label: 'Disallow options', type: 'constraint' },
  { key: 'add_complexity', label: 'Add to complexity factor', type: 'pricing_modifier' },
  { key: 'labour_multiplier', label: 'Multiply labour (volume break)', type: 'pricing_modifier' },
  { key: 'rush_surcharge', label: 'Rush surcharge (% of labour)', type: 'pricing_modifier' },
  { key: 'add_line', label: 'Add a charge line', type: 'pricing_modifier' },
]

function strip(p: RulesPayload): RulesPayload {
  return { options: p.options, rules: p.rules.map(({ version: _v, ...r }) => r) }
}

export function effectText(r: Rule, options: Record<string, Option[]>): string {
  const e = r.effect
  const val = (v: any) => valueLabel('', v, options)
  switch (e.action) {
    case 'block':
      return 'block the quote'
    case 'warn':
      return 'warn the designer'
    case 'info':
      return 'add a note'
    case 'set_limit':
      return `${humanise(e.limit ?? '').toLowerCase()} = ${val(e.value)}`
    case 'disallow':
      return `disallow ${humanise(e.field ?? '').toLowerCase()}: ${(e.values ?? []).map((v) => options[e.field ?? '']?.find((o) => o.key === v)?.label ?? v).join(', ')}`
    case 'add_complexity':
      return `complexity +${val(e.amount)}`
    case 'labour_multiplier':
      return `labour ×${val(e.amount)}`
    case 'rush_surcharge':
      return `rush surcharge of ${val(e.amount)}% of labour`
    case 'add_line':
      return `add “${e.description}” (${e.rate})`
    case 'set_flags':
      return `set ${Object.entries(e.flags ?? {}).map(([k, v]) => `${k} ${v ? 'on' : 'off'}`).join(', ')}`
    default:
      return e.action
  }
}

/** One row of the condition builder. */
function ClauseRow({ c, onChange, onRemove, options, idx }: { c: Clause; onChange: (c: Clause) => void; onRemove: () => void; options: Record<string, Option[]>; idx: number }) {
  const meta = VARIABLES.find((v) => v.key === c.variable)
  const field = c.variable.startsWith('spec.') ? c.variable.slice(5) : ''
  const isOption = OPTION_FIELDS.includes(field)
  const ops: Op[] = meta?.kind === 'bool' ? ['true', 'false'] : meta?.kind === 'number' ? ['>', '>=', '<', '<=', '==', '!='] : ['==', '!=', 'in']
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="sr-only" htmlFor={`cv-${idx}`}>
        Variable {idx + 1}
      </label>
      <select id={`cv-${idx}`} value={c.variable} onChange={(e) => onChange({ variable: e.target.value, op: VARIABLES.find((v) => v.key === e.target.value)?.kind === 'bool' ? 'true' : '==', value: '' })} className={clsx(inputCls(), 'w-56')}>
        {VARIABLES.map((v) => (
          <option key={v.key} value={v.key}>
            {v.label}
          </option>
        ))}
      </select>
      <label className="sr-only" htmlFor={`co-${idx}`}>
        Comparison {idx + 1}
      </label>
      <select id={`co-${idx}`} value={c.op} onChange={(e) => onChange({ ...c, op: e.target.value as Op })} className={clsx(inputCls(), 'w-32')}>
        {ops.map((o) => (
          <option key={o} value={o}>
            {OP_LABEL[o]}
          </option>
        ))}
      </select>
      {c.op !== 'true' && c.op !== 'false' && (
        <>
          <label className="sr-only" htmlFor={`cval-${idx}`}>
            Value {idx + 1}
          </label>
          {isOption && c.op !== 'in' ? (
            <select id={`cval-${idx}`} value={c.value} onChange={(e) => onChange({ ...c, value: e.target.value })} className={clsx(inputCls(), 'w-48')}>
              <option value="">Choose…</option>
              {options[field]?.map((o) => (
                <option key={o.key} value={o.key}>
                  {o.label}
                </option>
              ))}
            </select>
          ) : (
            <input id={`cval-${idx}`} value={c.value} onChange={(e) => onChange({ ...c, value: e.target.value })} placeholder={c.op === 'in' ? 'key1, key2' : ''} className={clsx(inputCls(), 'w-40')} />
          )}
        </>
      )}
      <button type="button" onClick={onRemove} aria-label={`Remove condition ${idx + 1}`} className="rounded p-1.5 text-ink-soft hover:bg-linen">
        <Trash2 size={14} />
      </button>
    </div>
  )
}

/** ADM-04: edit a rule in plain terms. Simple conditions use the builder; complex ones show their JSON Logic. */
function RuleEditor({ rule, rules, options, onSave, onClose }: { rule: Rule | null; rules: Rule[]; options: Record<string, Option[]>; onSave: (r: Rule) => void; onClose: () => void }) {
  const [r, setR] = useState<Rule | null>(rule)
  const [built, setBuilt] = useState<Built | null>(null)
  const [json, setJson] = useState('')
  const [mode, setMode] = useState<'builder' | 'json'>('builder')
  const [errors, setErrors] = useState<string[]>([])

  useEffect(() => {
    setR(rule)
    setErrors([])
    if (rule) {
      const b = parseLogic(rule.condition)
      setBuilt(b)
      setMode(b ? 'builder' : 'json')
      setJson(JSON.stringify(rule.condition, null, 2))
    }
  }, [rule])

  if (!r) return null
  const isNew = !rules.some((x) => x.id === rule?.id)
  const eff = r.effect
  const setEff = (patch: Partial<Rule['effect']>) => setR({ ...r, effect: { ...eff, ...patch } })

  const condition = () => {
    if (mode === 'builder' && built) return buildLogic(built)
    return JSON.parse(json)
  }

  const save = () => {
    const errs: string[] = []
    if (!/^R-\d{3}[a-z]?$/.test(r.id)) errs.push('Rule id must look like R-012 or R-012a.')
    if (isNew && rules.some((x) => x.id === r.id)) errs.push('That rule id is already used.')
    if (!r.name.trim()) errs.push('Give the rule a name.')
    if (!r.message.trim()) errs.push('Write the message the designer will see.')
    let cond: any
    try {
      cond = condition()
    } catch {
      errs.push('The condition is not valid JSON.')
    }
    setErrors(errs)
    if (errs.length) return
    const clean: any = { action: eff.action }
    for (const [k, v] of Object.entries(eff)) if (v !== undefined && v !== null && v !== '') clean[k] = v
    onSave({ ...r, condition: cond, effect: clean })
  }

  const preview = (() => {
    try {
      return toText(condition(), options)
    } catch {
      return '…'
    }
  })()

  const numOrText = (s: string) => (s.trim() !== '' && !Number.isNaN(Number(s)) ? Number(s) : s)

  return (
    <Modal open onClose={onClose} title={isNew ? 'New rule' : `Edit ${r.id}`} wide>
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-[120px_1fr_200px]">
          <Field label="Rule id" htmlFor="r-id">
            <input id="r-id" value={r.id} disabled={!isNew} onChange={(e) => setR({ ...r, id: e.target.value })} className={inputCls()} />
          </Field>
          <Field label="Name" htmlFor="r-name">
            <input id="r-name" value={r.name} onChange={(e) => setR({ ...r, name: e.target.value })} className={inputCls()} />
          </Field>
          <Field label="Enabled" htmlFor="r-en">
            <select id="r-en" value={r.enabled === false ? 'no' : 'yes'} onChange={(e) => setR({ ...r, enabled: e.target.value === 'yes' })} className={inputCls()}>
              <option value="yes">Yes</option>
              <option value="no">No (kept but ignored)</option>
            </select>
          </Field>
        </div>

        <fieldset className="rounded-lg border border-thread p-3">
          <legend className="px-1 text-[13px] font-semibold">If…</legend>
          <div className="mb-2 flex items-center gap-2 text-[12px]">
            <button type="button" onClick={() => built && setMode('builder')} disabled={!built} className={clsx('rounded px-2 py-0.5', mode === 'builder' ? 'bg-ink text-white' : 'ring-1 ring-thread disabled:opacity-40')}>
              Builder
            </button>
            <button
              type="button"
              onClick={() => {
                if (mode === 'builder' && built) setJson(JSON.stringify(buildLogic(built), null, 2))
                setMode('json')
              }}
              className={clsx('rounded px-2 py-0.5', mode === 'json' ? 'bg-ink text-white' : 'ring-1 ring-thread')}
            >
              JSON Logic
            </button>
            {!built && <span className="text-ink-soft">This condition uses arithmetic, so it is edited as JSON Logic.</span>}
          </div>
          {mode === 'builder' && built ? (
            <div className="flex flex-col gap-2">
              {built.clauses.length > 1 && (
                <div className="flex items-center gap-2 text-[12.5px]">
                  Match
                  <select aria-label="Match all or any" value={built.join} onChange={(e) => setBuilt({ ...built, join: e.target.value as 'and' | 'or' })} className="h-7 rounded border border-thread px-1">
                    <option value="and">all of these</option>
                    <option value="or">any of these</option>
                  </select>
                </div>
              )}
              {built.clauses.map((c, i) => (
                <ClauseRow
                  key={i}
                  idx={i}
                  c={c}
                  options={options}
                  onChange={(nc) => setBuilt({ ...built, clauses: built.clauses.map((x, j) => (j === i ? nc : x)) })}
                  onRemove={() => setBuilt({ ...built, clauses: built.clauses.filter((_, j) => j !== i) })}
                />
              ))}
              <div>
                <Button type="button" size="sm" variant="secondary" onClick={() => setBuilt({ ...built, clauses: [...built.clauses, { variable: 'spec.binding', op: '==', value: '' }] })}>
                  <Plus size={14} /> Add condition
                </Button>
              </div>
            </div>
          ) : (
            <textarea aria-label="Condition as JSON Logic" rows={6} value={json} onChange={(e) => setJson(e.target.value)} className="w-full rounded-md border border-thread px-2.5 py-2 font-mono text-[12px]" />
          )}
          <p className="mt-2 text-[12.5px] text-ink-soft">
            Reads as: <span className="font-medium text-ink">{preview}</span>
          </p>
        </fieldset>

        <fieldset className="rounded-lg border border-thread p-3">
          <legend className="px-1 text-[13px] font-semibold">…then</legend>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Field label="Action" htmlFor="r-action">
              <select
                id="r-action"
                value={eff.action}
                onChange={(e) => {
                  const a = ACTIONS.find((x) => x.key === e.target.value)!
                  setR({ ...r, type: a.type, effect: { action: a.key } })
                }}
                className={inputCls()}
              >
                {ACTIONS.map((a) => (
                  <option key={a.key} value={a.key}>
                    {a.label}
                  </option>
                ))}
                {eff.action === 'set_flags' && <option value="set_flags">Set flags</option>}
              </select>
            </Field>
            {eff.action === 'set_limit' && (
              <>
                <Field label="Limit" htmlFor="r-limit">
                  <select id="r-limit" value={eff.limit ?? ''} onChange={(e) => setEff({ limit: e.target.value })} className={inputCls()}>
                    <option value="">Choose…</option>
                    <option value="max_pages_per_volume">Max pages per volume</option>
                    <option value="max_swatches_per_volume">Max swatches per volume</option>
                  </select>
                </Field>
                <Field label="Value" htmlFor="r-value" hint="A number, or a rate such as rates.max_swatches_per_book">
                  <input
                    id="r-value"
                    value={typeof eff.value === 'object' && eff.value ? `rates.${String(eff.value.var).replace('rates.', '')}` : (eff.value ?? '')}
                    onChange={(e) => setEff({ value: e.target.value.startsWith('rates.') ? { var: e.target.value } : numOrText(e.target.value) })}
                    className={inputCls()}
                  />
                </Field>
              </>
            )}
            {['add_complexity', 'labour_multiplier', 'rush_surcharge'].includes(eff.action) && (
              <Field label={eff.action === 'rush_surcharge' ? 'Surcharge %' : eff.action === 'labour_multiplier' ? 'Multiplier' : 'Amount'} htmlFor="r-amount" hint={typeof eff.amount === 'object' ? 'Uses a rate' : undefined}>
                <input
                  id="r-amount"
                  value={typeof eff.amount === 'object' && eff.amount ? String(eff.amount.var) : (eff.amount ?? '')}
                  onChange={(e) => setEff({ amount: e.target.value.startsWith('rates.') ? { var: e.target.value } : numOrText(e.target.value) })}
                  className={inputCls()}
                />
              </Field>
            )}
            {eff.action === 'disallow' && (
              <>
                <Field label="Field" htmlFor="r-field">
                  <select id="r-field" value={eff.field ?? ''} onChange={(e) => setEff({ field: e.target.value, values: [] })} className={inputCls()}>
                    <option value="">Choose…</option>
                    {OPTION_FIELDS.map((f) => (
                      <option key={f} value={f}>
                        {humanise(f)}
                      </option>
                    ))}
                  </select>
                </Field>
                <fieldset className="flex flex-wrap gap-x-3 gap-y-1 text-[12.5px]">
                  <legend className="mb-1 text-[12.5px] font-medium text-ink-soft">Options not allowed</legend>
                  {(options[eff.field ?? ''] ?? []).map((o) => (
                    <label key={o.key} className="flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={(eff.values ?? []).includes(o.key)}
                        onChange={(e) => setEff({ values: e.target.checked ? [...(eff.values ?? []), o.key] : (eff.values ?? []).filter((v) => v !== o.key) })}
                      />
                      {o.label}
                    </label>
                  ))}
                </fieldset>
              </>
            )}
            {eff.action === 'add_line' && (
              <>
                <Field label="Line description" htmlFor="r-desc">
                  <input id="r-desc" value={eff.description ?? ''} onChange={(e) => setEff({ description: e.target.value })} className={inputCls()} />
                </Field>
                <Field label="Category" htmlFor="r-cat">
                  <select id="r-cat" value={eff.category ?? ''} onChange={(e) => setEff({ category: e.target.value })} className={inputCls()}>
                    <option value="">Choose…</option>
                    {['materials', 'labour', 'machine', 'setup', 'adjustments'].map((c) => (
                      <option key={c} value={c}>
                        {humanise(c)}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Rate key" htmlFor="r-rate" hint="Price per unit comes from this rate">
                  <input id="r-rate" value={eff.rate ?? ''} onChange={(e) => setEff({ rate: e.target.value })} className={inputCls()} />
                </Field>
              </>
            )}
          </div>
          <Field label="Message the designer sees" htmlFor="r-msg" className="mt-3" hint="You can use {placeholders} such as {books} or {volumes}.">
            <input id="r-msg" value={r.message} onChange={(e) => setR({ ...r, message: e.target.value })} className={inputCls()} />
          </Field>
        </fieldset>
        <ErrorList errors={errors} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="clay" onClick={save}>
            Keep change in draft
          </Button>
        </div>
      </div>
    </Modal>
  )
}

function OptionsEditor({ options, onChange, canEdit }: { options: Record<string, Option[]>; onChange: (o: Record<string, Option[]>) => void; canEdit: boolean }) {
  const [field, setField] = useState('book_type')
  const [key, setKey] = useState('')
  const [label, setLabel] = useState('')
  const [attrs, setAttrs] = useState('{}')
  const [err, setErr] = useState('')
  const add = () => {
    let a: Record<string, any>
    try {
      a = JSON.parse(attrs || '{}')
    } catch {
      setErr('Attributes must be JSON, e.g. {"rate": "cover_bookcloth"}')
      return
    }
    if (!/^[a-z0-9_x]+$/.test(key)) return setErr('Key: lower case letters, numbers and underscores.')
    if (options[field].some((o) => o.key === key)) return setErr('That key already exists.')
    if (!label.trim()) return setErr('Add a label.')
    onChange({ ...options, [field]: [...options[field], { key, label, attrs: a }] })
    setKey('')
    setLabel('')
    setAttrs('{}')
    setErr('')
  }
  return (
    <Card title="Form options (CFG-03: a new option appears on the quote form once approved)">
      <div className="grid gap-4 md:grid-cols-[220px_1fr]">
        <ul className="flex flex-col gap-0.5" aria-label="Option fields">
          {Object.keys(options).map((f) => (
            <li key={f}>
              <button type="button" onClick={() => setField(f)} className={clsx('w-full rounded-md px-2 py-1 text-left text-[13px]', f === field ? 'bg-ink text-white' : 'hover:bg-linen')}>
                {humanise(f)} <span className="opacity-80">({options[f].length})</span>
              </button>
            </li>
          ))}
        </ul>
        <div>
          <table className="w-full text-[13px]">
            <caption className="sr-only">{humanise(field)} options</caption>
            <thead>
              <tr className="border-b border-linen text-left text-[11.5px] text-ink-soft">
                <th scope="col" className="py-1.5 font-medium">Key</th>
                <th scope="col" className="py-1.5 font-medium">Label</th>
                <th scope="col" className="py-1.5 font-medium">Attributes</th>
              </tr>
            </thead>
            <tbody>
              {options[field].map((o) => (
                <tr key={o.key} className="border-b border-linen/60">
                  <td className="py-1.5 font-mono text-[12px]">{o.key}</td>
                  <td className="py-1.5">{o.label}</td>
                  <td className="py-1.5 font-mono text-[11.5px] text-ink-soft">{Object.entries(o.attrs ?? {}).map(([k, v]) => `${k}: ${v}`).join(' · ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {canEdit && (
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <Field label="New key" htmlFor="o-key">
                <input id="o-key" value={key} onChange={(e) => setKey(e.target.value)} className={clsx(inputCls(), 'w-36')} />
              </Field>
              <Field label="Label" htmlFor="o-label">
                <input id="o-label" value={label} onChange={(e) => setLabel(e.target.value)} className={clsx(inputCls(), 'w-48')} />
              </Field>
              <Field label="Attributes (JSON)" htmlFor="o-attrs">
                <input id="o-attrs" value={attrs} onChange={(e) => setAttrs(e.target.value)} className={clsx(inputCls(), 'w-64 font-mono text-[12px]')} />
              </Field>
              <Button size="sm" variant="secondary" onClick={add}>
                <Plus size={14} /> Add option
              </Button>
              {err && <p className="w-full text-[12px] text-alert">{err}</p>}
            </div>
          )}
        </div>
      </div>
    </Card>
  )
}

export function AdminRules() {
  const { user } = useSession()
  const { editing, setEditing, doc, drafts } = useEditable<RulesPayload>('rules')
  const [work, setWork] = useState<RulesPayload | null>(null)
  const [edit, setEdit] = useState<Rule | null>(null)
  const [filter, setFilter] = useState('')
  const canEdit = user?.role === 'admin'

  useEffect(() => {
    if (doc.data) setWork(structuredClone(doc.data.payload))
  }, [doc.data])
  const dirty = useMemo(() => !!work && !!doc.data && JSON.stringify(strip(work)) !== JSON.stringify(strip(doc.data.payload)), [work, doc.data])

  if (!work || !doc.data) return <Spinner />
  const orig = new Map(doc.data.payload.rules.map((r) => [r.id, JSON.stringify({ ...r, version: undefined })]))
  const f = filter.toLowerCase()
  const shown = work.rules.filter((r) => !f || r.id.toLowerCase().includes(f) || r.name.toLowerCase().includes(f) || r.message.toLowerCase().includes(f))

  const nextId = () => {
    const nums = work.rules.map((r) => Number(r.id.slice(2, 5)))
    return `R-${String(Math.max(...nums) + 1).padStart(3, '0')}`
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <h1 className="font-serif text-2xl font-semibold tracking-tight">Rules</h1>
          <p className="text-[13px] text-ink-soft">What is allowed, what needs a warning and what changes the price. Stored as data, edited here, never in code.</p>
        </div>
        <label className="flex items-center gap-2 text-[13px]">
          <span className="text-ink-soft">Filter</span>
          <input value={filter} onChange={(e) => setFilter(e.target.value)} className="h-8 w-48 rounded-md border border-thread px-2" placeholder="e.g. ring" />
        </label>
        {canEdit && (
          <Button onClick={() => setEdit({ id: nextId(), name: '', type: 'warning', condition: { '==': [{ var: 'spec.binding' }, 'ring'] }, effect: { action: 'warn' }, message: '', enabled: true })}>
            <Plus size={15} /> New rule
          </Button>
        )}
      </div>
      <DraftBar kind="rules" editing={editing} setEditing={setEditing} drafts={drafts} live={doc.data} payload={strip(work)} dirty={dirty} onSaved={() => {}} />

      {canEdit && (
        <DescribeRule options={work.options} taken={work.rules.map((r) => r.id)} effectText={(r) => effectText(r, work.options)} onAccept={(r) => setEdit(r)} />
      )}

      <Card title={`${work.rules.length} rules`}>
        <ul className="-mx-4 -my-4 divide-y divide-linen">
          {shown.map((r) => {
            const changed = orig.get(r.id) !== JSON.stringify({ ...r, version: undefined })
            const isNew = !orig.has(r.id)
            return (
              <li key={r.id} className={clsx('flex items-start gap-3 px-4 py-2.5', changed && 'bg-[#eef6ea]', r.enabled === false && 'opacity-55')}>
                <span className="mt-0.5 w-16 shrink-0 font-mono text-[12px] font-semibold">{r.id}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13.5px] font-medium">{r.name}</span>
                    <Badge tone={TYPE_TONE[r.type]}>{r.type.replace('_', ' ')}</Badge>
                    {r.version && <span className="text-[11px] text-ink-soft">v{r.version}</span>}
                    {isNew ? <Badge tone="clay">new</Badge> : changed && <Badge tone="clay">changed</Badge>}
                    {r.enabled === false && <Badge tone="neutral">disabled</Badge>}
                  </div>
                  <p className="mt-0.5 text-[13px]">
                    <span className="text-ink-soft">If</span> {toText(r.condition, work.options)} <span className="text-ink-soft">then</span> {effectText(r, work.options)}
                  </p>
                  <p className="text-[12px] text-ink-soft italic">“{r.message}”</p>
                </div>
                {canEdit && (
                  <div className="flex shrink-0 gap-1">
                    <Button size="sm" variant="secondary" onClick={() => setEdit(r)}>
                      Edit
                    </Button>
                    <Button size="sm" variant="ghost" aria-label={`Delete ${r.id}`} onClick={() => setWork({ ...work, rules: work.rules.filter((x) => x.id !== r.id) })}>
                      <Trash2 size={14} />
                    </Button>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </Card>

      <OptionsEditor options={work.options} onChange={(o) => setWork({ ...work, options: o })} canEdit={canEdit} />

      {edit && (
        <RuleEditor
          rule={edit}
          rules={work.rules}
          options={work.options}
          onClose={() => setEdit(null)}
          onSave={(nr) => {
            const exists = work.rules.some((x) => x.id === nr.id)
            setWork({ ...work, rules: exists ? work.rules.map((x) => (x.id === nr.id ? nr : x)) : [...work.rules, nr] })
            setEdit(null)
          }}
        />
      )}
    </div>
  )
}
