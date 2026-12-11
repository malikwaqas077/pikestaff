import clsx from 'clsx'
import { X } from 'lucide-react'
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from 'react'

export function Button({
  variant = 'primary',
  size = 'md',
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'clay'; size?: 'sm' | 'md' }) {
  return (
    <button
      {...props}
      className={clsx(
        'inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        size === 'sm' ? 'h-8 px-2.5 text-[13px]' : 'h-9 px-3.5 text-sm',
        variant === 'primary' && 'bg-ink text-white hover:bg-ink-soft',
        variant === 'clay' && 'bg-clay text-white hover:bg-[#744a22]',
        variant === 'secondary' && 'border border-thread bg-white text-ink hover:bg-linen',
        variant === 'ghost' && 'text-ink-soft hover:bg-linen',
        variant === 'danger' && 'bg-alert text-white hover:bg-[#8f1e17]',
        className,
      )}
    />
  )
}

export function Card({ title, actions, children, className, id }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section id={id} className={clsx('rounded-xl border border-thread bg-white shadow-[0_1px_0_rgba(31,42,68,0.04)]', className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-linen px-4 py-2.5">
          {title && <h2 className="font-serif text-[15px] font-semibold text-ink">{title}</h2>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function Badge({ tone = 'neutral', children, className, title }: { tone?: 'neutral' | 'ok' | 'warn' | 'alert' | 'info' | 'clay' | 'ai' | 'ink'; children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={clsx(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap',
        tone === 'neutral' && 'bg-linen text-ink-soft',
        tone === 'ok' && 'bg-moss-soft text-moss',
        tone === 'warn' && 'bg-warn-soft text-warn',
        tone === 'alert' && 'bg-alert-soft text-alert',
        tone === 'info' && 'bg-info-soft text-info',
        tone === 'clay' && 'bg-[#f4e7d8] text-clay',
        tone === 'ai' && 'bg-[#fdf0d5] text-amber-ai ring-1 ring-[#f1d9a6]',
        tone === 'ink' && 'bg-ink text-white',
        className,
      )}
    >
      {children}
    </span>
  )
}

export function Field({
  label,
  hint,
  error,
  children,
  htmlFor,
  className,
  ai,
}: {
  label: ReactNode
  hint?: ReactNode
  error?: string
  children: ReactNode
  htmlFor?: string
  className?: string
  ai?: { confidence: string; source: string } | null
}) {
  return (
    <div className={clsx('flex flex-col gap-1', className)}>
      <label htmlFor={htmlFor} className="flex items-center gap-1.5 text-[12.5px] font-medium text-ink-soft">
        {label}
        {ai && (
          <span
            className={clsx('rounded px-1 text-[10.5px] font-semibold', ai.confidence === 'high' ? 'bg-moss-soft text-moss' : 'bg-[#fdf0d5] text-amber-ai')}
            title={ai.source ? `From the email: “${ai.source}”` : 'Filled by AI'}
          >
            AI · {ai.confidence}
          </span>
        )}
      </label>
      {children}
      {hint && !error && <p className="text-[11.5px] text-ink-soft/80">{hint}</p>}
      {error && (
        <p role="alert" className="text-[11.5px] text-alert">
          {error}
        </p>
      )}
    </div>
  )
}

export const inputCls = (ai?: { confidence: string } | null, invalid?: boolean) =>
  clsx(
    'h-9 w-full rounded-md border bg-white px-2.5 text-sm text-ink placeholder:text-ink-soft/50',
    invalid ? 'border-alert' : ai && ai.confidence !== 'high' ? 'border-amber-ai bg-[#fffaf0] ring-1 ring-[#f1d9a6]' : 'border-thread',
  )

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onClose={onClose}
      onCancel={onClose}
      className={clsx('m-auto max-h-[90vh] rounded-xl border border-thread bg-white p-0 shadow-2xl backdrop:bg-ink/30', wide ? 'w-[min(960px,95vw)]' : 'w-[min(520px,95vw)]')}
    >
      {open && (
        <div className="flex max-h-[90vh] flex-col">
          <header className="flex items-center justify-between border-b border-linen px-5 py-3">
            <h2 id={id} className="font-serif text-lg font-semibold">
              {title}
            </h2>
            <button aria-label="Close" onClick={onClose} className="rounded p-1 text-ink-soft hover:bg-linen">
              <X size={18} />
            </button>
          </header>
          <div className="overflow-auto p-5">{children}</div>
        </div>
      )}
    </dialog>
  )
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: 'alert' | 'ok' }) {
  return (
    <div className="flex flex-col">
      <span className="text-[11.5px] font-medium tracking-wide text-ink-soft uppercase">{label}</span>
      <span className={clsx('num font-serif text-xl font-semibold', tone === 'alert' && 'text-alert', tone === 'ok' && 'text-moss')}>{value}</span>
      {sub && <span className="text-[11.5px] text-ink-soft">{sub}</span>}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-ink-soft">{children}</p>
}

export function ErrorList({ errors }: { errors: string[] }) {
  if (!errors.length) return null
  return (
    <div role="alert" className="rounded-md border border-alert/30 bg-alert-soft px-3 py-2 text-[13px] text-alert">
      <ul className="list-disc pl-4">
        {errors.map((e, i) => (
          <li key={i}>{e}</li>
        ))}
      </ul>
    </div>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-ink-soft">
      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-thread border-t-clay" />
      {label}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const tone = { draft: 'neutral', issued: 'info', accepted: 'ok', lost: 'alert', live: 'ok', pending: 'warn', retired: 'neutral', rejected: 'alert' }[status] as any
  return <Badge tone={tone ?? 'neutral'}>{status}</Badge>
}
