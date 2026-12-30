'use client'

import { useRouter } from 'next/navigation'
import { FormEvent, useState } from 'react'
import { Search } from 'lucide-react'
import { useAuth } from '@/lib/AuthContext'

export default function Navbar() {
  const router = useRouter()
  const { logout } = useAuth()
  const [query, setQuery] = useState('')

  const search = (e: FormEvent) => {
    e.preventDefault()
    router.push(`/cases?q=${encodeURIComponent(query.trim())}`)
  }

  return (
    <header className="fixed top-0 right-0 left-72 h-20 border-b border-white/5 bg-dark-900/50 backdrop-blur-xl z-30 px-8 flex items-center justify-between print:hidden">
      <form onSubmit={search} role="search" className="flex h-10 w-72 items-center gap-3 rounded-full bg-white/5 border border-white/10 px-4 focus-within:border-blue-500/50">
        <Search className="w-4 h-4 text-slate-500" aria-hidden />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search cases"
          placeholder="Search cases"
          className="bg-transparent border-none outline-none text-sm w-full placeholder:text-slate-500"
        />
      </form>
      <button
        onClick={() => { logout(); router.push('/login') }}
        className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-xs font-bold hover:bg-white/10 transition-all active:scale-95"
      >
        Sign out
      </button>
    </header>
  )
}
