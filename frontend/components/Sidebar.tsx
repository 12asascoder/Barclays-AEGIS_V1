'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useAuth } from '@/lib/AuthContext'

const menuItems: { name: string; icon: string; path: string; roles?: string[] }[] = [
  { name: 'Dashboard', icon: '📊', path: '/dashboard' },
  { name: 'Approvals', icon: '✅', path: '/approvals', roles: ['admin'] },
  { name: 'Cases', icon: '💼', path: '/cases' },
  { name: 'Reports', icon: '📄', path: '/sar' },
  { name: 'Linked cases', icon: '🧠', path: '/intelligence', roles: ['auditor', 'admin'] },
  { name: 'Audit trail', icon: '🛡️', path: '/audit', roles: ['auditor', 'admin'] },
  { name: 'Users', icon: '👥', path: '/admin', roles: ['admin'] },
]

/** Whether a role may open a page. The API enforces the same rules on the data. */
export const canOpen = (pathname: string, role = '') =>
  menuItems.every((i) => !pathname.startsWith(i.path) || !i.roles || i.roles.includes(role))

export default function Sidebar() {
  const pathname = usePathname()
  const { user } = useAuth()

  return (
    <aside className="fixed left-0 top-0 h-full w-72 bg-dark-900 border-r border-white/5 z-40 px-6 py-8 flex flex-col print:hidden">
      <div className="mb-12">
        <h1 className="text-3xl font-bold font-outfit tracking-tighter flex items-center gap-2">
          <span className="bg-blue-600 w-10 h-10 rounded-lg flex items-center justify-center text-xl">A</span>
          <span className="premium-gradient-text">AEGIS</span>
        </h1>
        <p className="text-[10px] uppercase tracking-[0.3em] font-bold text-slate-500 mt-2 ml-12">Compliance</p>
      </div>

      <nav className="flex-1 space-y-2">
        {menuItems.filter((i) => canOpen(i.path, user?.role)).map((item) => {
          const isActive = pathname.startsWith(item.path)
          return (
            <Link 
              key={item.name} 
              href={item.path}
              className={isActive ? 'nav-link-active' : 'nav-link'}
            >
              <span className="text-xl">{item.icon}</span>
              <span className="font-medium">{item.name}</span>
              {isActive && (
                <div className="ml-auto w-1.5 h-1.5 rounded-full bg-blue-400 shadow-[0_0_8px_#3b82f6]" />
              )}
            </Link>
          )
        })}
      </nav>

      <div className="mt-auto">
        <Link href="/account" title="Change your password" className="glass-card p-4 flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-gradient-to-tr from-blue-500 to-indigo-600 flex items-center justify-center text-lg font-bold uppercase shadow-lg">{user?.username?.[0]}</div>
          <div>
            <p className="text-sm font-semibold">{user?.username}</p>
            <p className="text-[10px] text-slate-400 capitalize">{user?.role}</p>
          </div>
        </Link>
      </div>
    </aside>
  )
}
