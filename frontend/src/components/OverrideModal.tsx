import { useEffect, useState } from 'react'
import type { Override, OverrideReason } from '../api/types'
import { gbp, REASONS } from '../lib/format'
import { Button, ErrorList, Field, inputCls, Modal } from './ui'

export interface OverrideTarget {
  target: string
  label: string
  current: string
  unit: 'gbp' | 'pct'
}

/** OVR-01/02: override a line, the margin % or the total. A reason category and a written reason are compulsory. */
export function OverrideModal({
  target,
  existing,
  onClose,
  onApply,
  onRemove,
}: {
  target: OverrideTarget | null
  existing: Override | undefined
  onClose: () => void
  onApply: (o: Override) => void
  onRemove: () => void
}) {
  const [value, setValue] = useState('')
  const [cat, setCat] = useState<OverrideReason | ''>('')
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<string[]>([])

  useEffect(() => {
    if (!target) return
    setValue(existing?.new_value ?? target.current)
    setCat(existing?.reason_category ?? '')
    setReason(existing?.reason ?? '')
    setErrors([])
  }, [target, existing])

  if (!target) return <Modal open={false} onClose={onClose} title="">{null}</Modal>

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const errs: string[] = []
    const n = Number(value)
    if (value.trim() === '' || Number.isNaN(n) || n < 0) errs.push('Enter a new value of 0 or more.')
    if (target.unit === 'pct' && n >= 95) errs.push('Margin must be below 95%.')
    if (!cat) errs.push('Choose a reason category.')
    if (reason.trim().length < 3) errs.push('Write a short reason: it is kept with the quote and used to improve the rules.')
    setErrors(errs)
    if (errs.length) return
    onApply({ target: target.target, new_value: n.toFixed(2), reason_category: cat as OverrideReason, reason: reason.trim() })
  }

  const pct = target.unit === 'gbp' && Number(target.current) > 0 && value ? ((Number(value) - Number(target.current)) / Number(target.current)) * 100 : null

  return (
    <Modal open onClose={onClose} title={`Override: ${target.label}`}>
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <p className="text-[13px] text-ink-soft">
          Calculated value: <strong className="num text-ink">{target.unit === 'gbp' ? gbp(target.current) : `${target.current}%`}</strong>. The original stays visible on the quote, and the
          override is logged.
        </p>
        <Field label={target.unit === 'gbp' ? 'New value (£, ex VAT)' : 'New margin (%)'} htmlFor="ov-value" hint={pct !== null ? `${pct >= 0 ? '+' : ''}${pct.toFixed(1)}% against the calculated value` : undefined}>
          <input id="ov-value" inputMode="decimal" autoFocus value={value} onChange={(e) => setValue(e.target.value)} className={inputCls()} />
        </Field>
        <Field label="Reason category" htmlFor="ov-cat">
          <select id="ov-cat" value={cat} onChange={(e) => setCat(e.target.value as OverrideReason)} className={inputCls()}>
            <option value="">Choose…</option>
            {REASONS.map((r) => (
              <option key={r.key} value={r.key}>
                {r.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Reason" htmlFor="ov-reason">
          <textarea id="ov-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded-md border border-thread px-2.5 py-2 text-sm" />
        </Field>
        <ErrorList errors={errors} />
        <div className="flex justify-between gap-2">
          {existing ? (
            <Button type="button" variant="ghost" onClick={onRemove}>
              Remove override
            </Button>
          ) : (
            <span />
          )}
          <div className="flex gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" variant="clay">
              Apply override
            </Button>
          </div>
        </div>
      </form>
    </Modal>
  )
}
