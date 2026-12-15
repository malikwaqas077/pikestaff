import clsx from 'clsx'
import { BookOpen, ClipboardCheck, FileClock, History, Lightbulb, ListChecks, Scale, SlidersHorizontal } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { useSession } from '../lib/session'
import { NewRequests } from './NewRequests'
import { Badge } from './ui'

const NAV = [
  { to: '/', label: 'Quote', icon: BookOpen, end: true },
  { to: '/quotes', label: 'History', icon: History },
  { to: '/admin/rates', label: 'Rates', icon: SlidersHorizontal },
  { to: '/admin/rules', label: 'Rules', icon: ListChecks },
  { to: '/capture', label: 'Capture', icon: BookOpen },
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
        <div className="mx-auto flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 min-[1340px]:flex-nowrap">
          <div className="flex items-center gap-2.5">
            <img src="./brand/pike-logo.png" alt="Pike Textiles" className="h-10 w-auto" />
            <div className="border-l border-thread pl-2.5 leading-tight">
              <div className="whitespace-nowrap text-[19px] font-bold tracking-tight text-ink">Pike<span className="text-teal">staff</span></div>
              <div className="whitespace-nowrap text-[11px] text-ink-soft">Quote builder</div>
            </div>
          </div>
          <nav aria-label="Main" className="order-last -mx-1 flex w-full items-center gap-0.5 overflow-x-auto min-[1340px]:order-none min-[1340px]:mx-0 min-[1340px]:ml-4 min-[1340px]:w-auto min-[1340px]:flex-1">
            {NAV.filter(item => item.to !== '/capture' || user?.role === 'admin').map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  clsx('flex items-center gap-1.5 rounded-md px-2 py-1.5 text-[13.5px] font-medium whitespace-nowrap', isActive ? 'bg-ink text-white' : 'text-ink-soft hover:bg-linen')
                }
              >
                <Icon size={15} aria-hidden />
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <NewRequests />
            {meta && (
              <Badge tone="neutral" title="Live versions of the rule set and rate set" className="hidden min-[1800px]:inline-flex">
                <Scale size={12} aria-hidden /> rules v{meta.rules_version} · rates v{meta.rates_version}
              </Badge>
            )}
            <label className="flex items-center gap-1.5 text-[12px] text-ink-soft">
              <span className="hidden min-[1800px]:inline">Demo user</span>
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
        <div className="border-t border-linen bg-[#e6f0f1] px-4 py-1 text-center text-[11.5px] text-ink-soft">
          <NavLink to="/lab" className="mr-3 font-semibold underline">KTP demos</NavLink><a href="./demo" className="mr-3 font-semibold underline">Guided demo</a> Prototype for the University of Suffolk × Pike Textiles KTP. All costs are estimates, all history is <strong>synthetic demo data</strong>, and demo users are not real logins. The Pike Textiles name and logo belong to Pike Textiles and are used here only for this interview prototype.
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1500px] px-4 py-5">
        <Outlet />
      </main>
    </div>
  )
}
