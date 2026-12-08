import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { onServiceState } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Banner, Button } from './ui'

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1.5 text-sm font-medium ${isActive ? 'bg-slate-800 text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}`

export default function Layout() {
  const { user, logout } = useAuth()
  const [serviceDown, setServiceDown] = useState(false)
  useEffect(() => onServiceState(setServiceDown), [])

  return (
    <div className="flex min-h-full flex-col">
      <header className="bg-slate-900">
        <div className="mx-auto flex h-12 max-w-[1600px] items-center gap-6 px-4">
          <span className="flex items-center gap-2 font-semibold tracking-tight text-white">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-accent-600 ring-2 ring-accent-100/30" />
            FraudTrace
          </span>
          <nav className="flex gap-1">
            <NavLink to="/cases" end className={link}>Case queue</NavLink>
            <NavLink to="/cases/new" className={link}>New case</NavLink>
            <NavLink to="/reports" className={link}>Reports</NavLink>
            {user?.role === 'ADMIN' && <NavLink to="/admin/users" className={link}>Users</NavLink>}
            {user?.role === 'ADMIN' && <NavLink to="/admin/audit" className={link}>Audit log</NavLink>}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm text-slate-300">
            <span>{user?.fullName} <span className="text-slate-500">· {user?.role.toLowerCase()}</span></span>
            <Button variant="ghost" className="!text-slate-300 hover:!bg-slate-800" onClick={logout}>Log out</Button>
          </div>
        </div>
      </header>
      {serviceDown && (
        <div className="mx-auto w-full max-w-[1600px] px-4 pt-3">
          <Banner tone="error">
            <strong>Analysis service unavailable.</strong> Tracing, transaction search and risk scores need the analytics
            service. Stored cases, notes and decisions are still available.
          </Banner>
        </div>
      )}
      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-4">
        <Outlet />
      </main>
      <footer className="border-t border-slate-200 py-2 text-center text-[11px] text-slate-400">
        Synthetic data (IBM AMLworld). Results are leads for an investigator; a person makes every decision.
      </footer>
    </div>
  )
}
