import clsx from 'clsx'
import { Briefcase, FileText, LayoutDashboard, ListChecks, LogOut, Menu, MessageSquareText, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../../lib/auth'
import { Logo } from './Logo'

const links = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/resumes', label: 'Resumes', icon: FileText },
  { to: '/jobs', label: 'Find jobs', icon: Briefcase },
  { to: '/tracker', label: 'Tracker', icon: ListChecks },
  { to: '/interview', label: 'Mock interview', icon: MessageSquareText },
]

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <>
      {links.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          onClick={onNavigate}
          className={({ isActive }) =>
            clsx(
              'flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-ring',
              isActive ? 'bg-accent-50 text-accent-800' : 'text-ink-700 hover:bg-ink-100 hover:text-ink-900',
            )
          }
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
          {label}
        </NavLink>
      ))}
    </>
  )
}

export function AppLayout() {
  const { user, signOut } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-ink-200 bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/80">
        <div className="mx-auto flex h-16 max-w-content items-center justify-between gap-4 px-4 sm:px-6">
          <Logo to="/dashboard" />
          <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
            <NavItems />
          </nav>
          <div className="hidden items-center gap-3 lg:flex">
            <span className="max-w-40 truncate text-sm text-ink-600" title={user?.email}>{user?.name}</span>
            <button type="button" onClick={signOut} className="flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm text-ink-700 hover:bg-ink-100 focus-ring">
              <LogOut className="h-4 w-4" aria-hidden="true" /> Sign out
            </button>
          </div>
          <button
            type="button"
            className="rounded-lg p-2 text-ink-700 hover:bg-ink-100 focus-ring lg:hidden"
            aria-expanded={menuOpen}
            aria-controls="mobile-nav"
            onClick={() => setMenuOpen((v) => !v)}
          >
            {menuOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
            <span className="sr-only">{menuOpen ? 'Close menu' : 'Open menu'}</span>
          </button>
        </div>
        {menuOpen && (
          <nav id="mobile-nav" aria-label="Main" className="border-t border-ink-200 bg-white px-4 py-3 lg:hidden">
            <div className="flex flex-col gap-1">
              <NavItems onNavigate={() => setMenuOpen(false)} />
              <button type="button" onClick={signOut} className="flex items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium text-ink-700 hover:bg-ink-100 focus-ring">
                <LogOut className="h-4 w-4" aria-hidden="true" /> Sign out ({user?.name})
              </button>
            </div>
          </nav>
        )}
      </header>
      <main id="main" key={location.pathname} className="mx-auto w-full max-w-content flex-1 px-4 py-8 sm:px-6 sm:py-10">
        <Outlet />
      </main>
    </div>
  )
}
