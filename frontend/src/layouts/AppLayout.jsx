import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  ChevronDown, Database, Gauge, LayoutDashboard, LogOut, Menu, Radar,
  Settings as SettingsIcon, ShieldCheck, Sparkles, Target, Upload, Users, X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

/** Nav definition. The BACKEND decides which keys a role may see. */
const NAV = {
  dashboard: { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  prediction: { to: '/prediction', label: 'Customer Prediction', icon: Sparkles },
  outreach: { to: '/outreach', label: 'Team Analysis', icon: Target },
  explorer: { to: '/explorer', label: 'Customer Explorer', icon: Users },
  'bulk-upload': { to: '/bulk-upload', label: 'Bulk Upload', icon: Upload },
  'data-quality': { to: '/data-quality', label: 'Data Quality', icon: Database },
  'model-performance': { to: '/model-performance', label: 'Model Performance', icon: Gauge },
  reports: { to: '/reports', label: 'Reports', icon: Radar },
  settings: { to: '/settings', label: 'Settings', icon: SettingsIcon },
}

const ROLE_LABEL = {
  admin: 'Administrator',
  analyst: 'Data Analyst',
  employee: 'Outreach Employee',
  manager: 'Manager',
}

export default function AppLayout() {
  const { user, navigation, logout } = useAuth()
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => { setMobileOpen(false); setMenuOpen(false) }, [location.pathname])

  const items = (navigation || []).map((key) => NAV[key]).filter(Boolean)

  const sidebar = (
    <div className="flex h-full flex-col bg-navy-900 text-slate-300">
      <div className="flex items-center gap-2.5 px-5 h-16 border-b border-white/10 shrink-0">
        <div className="grid h-8 w-8 place-items-center rounded-md bg-brand-500 text-white shrink-0">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-white leading-tight truncate">Upsell Intelligence</p>
          <p className="text-[11px] text-slate-400 leading-tight">Telecom Platform</p>
        </div>
        <button type="button" className="ml-auto lg:hidden text-slate-400 hover:text-white"
                onClick={() => setMobileOpen(false)} aria-label="Close navigation">
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="Main navigation">
        <ul className="space-y-0.5">
          {items.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors ${
                    isActive ? 'bg-brand-500 text-white font-medium' : 'text-slate-300 hover:bg-white/5 hover:text-white'
                  }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <div className="border-t border-white/10 px-4 py-3 shrink-0">
        <p className="text-[11px] text-slate-400">Signed in as</p>
        <p className="text-sm font-medium text-white truncate">{user?.full_name || user?.username}</p>
        <p className="text-[11px] text-brand-300">{ROLE_LABEL[user?.role] || user?.role}</p>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="hidden lg:block fixed inset-y-0 left-0 w-64 z-30">{sidebar}</aside>

      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} aria-hidden="true" />
          <div className="relative h-full w-64">{sidebar}</div>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 sm:px-6">
          <button type="button" className="lg:hidden btn-ghost btn-sm p-1.5"
                  onClick={() => setMobileOpen(true)} aria-label="Open navigation">
            <Menu className="h-5 w-5" />
          </button>

          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-slate-900 truncate">
              {items.find((i) => i.to === location.pathname)?.label || 'Customer Detail'}
            </p>
          </div>

          <div className="relative">
            <button type="button" onClick={() => setMenuOpen((v) => !v)}
                    className="flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-slate-100"
                    aria-haspopup="menu" aria-expanded={menuOpen}>
              <span className="grid h-7 w-7 place-items-center rounded-full bg-brand-100 text-xs font-semibold text-brand-800">
                {(user?.full_name || user?.username || '?').slice(0, 2).toUpperCase()}
              </span>
              <span className="hidden sm:block text-sm text-slate-700 max-w-[10rem] truncate">
                {user?.full_name || user?.username}
              </span>
              <ChevronDown className="hidden sm:block h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            </button>
            {menuOpen && (
              <div role="menu" className="absolute right-0 mt-1 w-56 rounded-md border border-slate-200 bg-white py-1 shadow-lg">
                <div className="px-3 py-2 border-b border-slate-100">
                  <p className="text-sm font-medium text-slate-900 truncate">{user?.full_name}</p>
                  <p className="text-xs text-slate-500 truncate">{user?.email}</p>
                  <p className="mt-1 text-xs text-brand-700">{ROLE_LABEL[user?.role] || user?.role}</p>
                </div>
                <button type="button" onClick={logout} role="menuitem"
                        className="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
                  <LogOut className="h-4 w-4" aria-hidden="true" /> Sign out
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="p-4 sm:p-6 max-w-[1600px]">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
