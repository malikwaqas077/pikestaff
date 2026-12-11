import clsx from 'clsx'
import { BookOpen, ClipboardCheck, FileClock, History, Lightbulb, ListChecks, Scale, SlidersHorizontal } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { useSession } from '../lib/session'
import { Badge } from './ui'

const NAV = [
  { to: '/', label: 'Quote', icon: BookOpen, end: true },
  { to: '/quotes', label: 'History', icon: History },
  { to: '/admin/rates', label: 'Rates', icon: SlidersHorizontal },
  { to: '/admin/rules', label: 'Rules', icon: ListChecks },
  { to: '/approvals', label: 'Approvals', icon: ClipboardCheck },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/audit', label: 'Audit', icon: FileClock },
]

export function Layout() {
  const { user, meta, switchUser } = useSession()
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-white focus:p-2">
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-thread bg-paper/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1500px] items-center gap-4 px-4 py-2">
          <div className="flex items-center gap-2.5">
            <img src="./favicon.svg" alt="" className="h-8 w-8" />
            <div className="leading-tight">
              <div className="font-serif text-[17px] font-semibold tracking-tight">Pike Quote Builder</div>
              <div className="text-[11px] text-ink-soft">Configure · price · quote sample books</div>
            </div>
          </div>
          <nav aria-label="Main" className="ml-4 flex flex-1 items-center gap-0.5 overflow-x-auto">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  clsx('flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[13.5px] font-medium whitespace-nowrap', isActive ? 'bg-ink text-white' : 'text-ink-soft hover:bg-linen')
                }
              >
                <Icon size={15} aria-hidden />
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            {meta && (
              <Badge tone="neutral" title="Live versions of the rule set and rate set">
                <Scale size={12} aria-hidden /> rules v{meta.rules_version} · rates v{meta.rates_version}
              </Badge>
            )}
            <label className="flex items-center gap-1.5 text-[12px] text-ink-soft">
              <span className="hidden md:inline">Demo user</span>
              <select
                aria-label="Switch demo user"
                value={user?.id ?? ''}
                onChange={(e) => switchUser(e.target.value)}
                className="h-8 rounded-md border border-thread bg-white px-2 text-[13px] text-ink"
              >
                {meta?.users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <div className="border-t border-linen bg-[#f5efe5] px-4 py-1 text-center text-[11.5px] text-ink-soft">
          Prototype for the University of Suffolk × Pike Textiles KTP. All costs are estimates, all history is <strong>synthetic demo data</strong>, and demo users are not real logins.
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1500px] px-4 py-5">
        <Outlet />
      </main>
    </div>
  )
}
