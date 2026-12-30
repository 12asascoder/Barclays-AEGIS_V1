'use client'

import React, { Suspense, useEffect, useState } from 'react'
import { casesAPI, errorText, sarAPI } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'
import NewCaseDialog from '@/components/NewCaseDialog'
import Link from 'next/link'
import ProtectedRoute from '@/components/ProtectedRoute'
import { motion, AnimatePresence } from 'framer-motion'
import { 
  Plus, 
  Search, 
  Filter, 
  ChevronRight, 
  FilePlus, 
  Loader2, 
  CheckCircle2,
  Clock,
  AlertCircle,
  Briefcase,
  ShieldCheck
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useRouter, useSearchParams } from 'next/navigation'

export default function CasesPage() {
  return <Suspense><Cases /></Suspense>
}

function Cases() {
  const [cases, setCases] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [generatingSar, setGeneratingSar] = useState<number | null>(null)
  const router = useRouter()
  const searchQuery = useSearchParams().get('q') ?? ''
  const [query, setQuery] = useState(searchQuery)
  const [status, setStatus] = useState('all')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const canEdit = useAuth().user?.role !== 'auditor'

  useEffect(() => setQuery(searchQuery), [searchQuery])

  const shown = cases.filter((c) =>
    (status === 'all' || c.status === status) &&
    [c.case_ref, c.title, c.description, c.customer?.name, c.customer?.customer_id].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  
  useEffect(() => {
    casesAPI.list()
      .then((r) => setCases(r.data))
      .catch((err) => setError(errorText(err, 'Cases could not be loaded.')))
      .finally(() => setLoading(false))
  }, [])

  const handleGenerateSar = async (caseId: number) => {
    setGeneratingSar(caseId)
    try {
      const res = await sarAPI.generate(caseId)
      const newSar = res.data
      router.push(`/sar/${newSar.id}`)
    } catch (error) {
      setError(errorText(error, 'The report could not be generated. Try again.'))
    } finally {
      setGeneratingSar(null)
    }
  }

  return (
    <ProtectedRoute>
      <div className="max-w-6xl mx-auto space-y-8 animate-fade-in">
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold font-outfit">
              Active <span className="premium-gradient-text">Cases</span>
            </h1>
            <p className="text-slate-400 mt-1">Review and manage suspicious activity investigation cases.</p>
          </div>
          {canEdit && <button onClick={() => setCreating(true)} className="glossy-button flex items-center gap-2">
            <Plus className="w-4 h-4" />
            New case
          </button>}
        </div>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {creating && <NewCaseDialog onClose={() => setCreating(false)} onCreated={(c) => router.push(`/cases/${c.id}`)} />}

        {/* Toolbar */}
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="flex-1 relative">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
            <input 
              type="text" 
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search cases"
              placeholder="Search by reference, title or customer" 
              className="w-full bg-white/5 border border-white/10 rounded-xl py-2.5 pl-11 pr-4 text-sm focus:border-blue-500/50 outline-none transition-all"
            />
          </div>
          <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status" className="px-4 py-2.5 bg-dark-800 border border-white/10 rounded-xl text-sm font-medium">
            <option value="all">All statuses</option>
            <option value="open">Open</option>
            <option value="assigned">Assigned</option>
            <option value="in_review">In review</option>
            <option value="escalated">Escalated</option>
            <option value="closed">Closed</option>
          </select>
        </div>

        {/* Case List */}
        <div className="space-y-4">
          {loading ? (
             <div className="py-20 flex justify-center">
                <Loader2 className="w-8 h-8 text-blue-500 animate-spin" />
             </div>
          ) : (
            <AnimatePresence>
              {shown.map((c, index) => (
                <motion.div 
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: Math.min(index, 10) * 0.05 }}
                  key={c.id} 
                  className="glass-card p-6 flex flex-col md:flex-row md:items-center gap-6 group hover:bg-white/[0.03]"
                >
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20 uppercase tracking-widest leading-none">
                         {c.case_ref}
                      </span>
                      <StatusBadge status={c.status} />
                    </div>
                    <h3 className="text-xl font-bold font-outfit mb-1">{c.title}</h3>
                    <p className="text-sm text-slate-500 line-clamp-1">{c.description}</p>
                  </div>

                  <div className="flex items-center gap-12 text-slate-400 text-xs">
                    <div className="flex flex-col">
                      <span className="stat-label">Customer</span>
                      <span className="text-white font-medium mt-0.5">{c.customer?.name || 'Not linked'}</span>
                    </div>
                    <div className="flex flex-col">
                      <span className="stat-label">Assignee</span>
                      <span className="text-white font-medium mt-0.5">{c.assigned_to ? `User ${c.assigned_to}` : 'Unassigned'}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    {canEdit && <button 
                      onClick={() => handleGenerateSar(c.id)}
                      disabled={generatingSar !== null}
                      className={cn(
                        "px-5 py-2.5 rounded-xl font-bold text-xs flex items-center gap-2 transition-all active:scale-95 disabled:opacity-50",
                        "bg-white/5 border border-white/10 text-white hover:bg-blue-600 hover:border-blue-500"
                      )}
                    >
                      {generatingSar === c.id ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <FilePlus className="w-4 h-4" />
                      )}
                      GENERATE SAR
                    </button>}
                    <Link href={`/cases/${c.id}`} aria-label={`Open ${c.case_ref}`} className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-400 hover:text-white transition-all">
                      <ChevronRight className="w-5 h-5" />
                    </Link>
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          )}

          {!loading && shown.length === 0 && (
            <div className="glass-card p-20 text-center space-y-4">
              <div className="w-16 h-16 bg-white/5 rounded-full flex items-center justify-center mx-auto mb-6">
                <Briefcase className="w-8 h-8 text-slate-600" />
              </div>
              <h3 className="text-xl font-bold font-outfit">{cases.length ? 'No matching cases' : 'No cases yet'}</h3>
              <p className="text-slate-500">{cases.length ? 'Try a different search or status.' : 'Create a case to start an investigation.'}</p>
              {canEdit && !cases.length && <button onClick={() => setCreating(true)} className="glossy-button mx-auto">New case</button>}
            </div>
          )}
        </div>

        {/* Intelligence Processing Overlay */}
        <AnimatePresence>
          {generatingSar !== null && (
            <motion.div 
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-xl"
            >
              <div className="max-w-md w-full p-8 text-center space-y-8">
                <div className="relative">
                  <div className="w-24 h-24 border-4 border-blue-500/20 border-t-blue-500 rounded-full animate-spin mx-auto" />
                  <ShieldCheck className="w-10 h-10 text-blue-500 absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2" />
                </div>
                <div>
                  <h2 className="text-2xl font-bold font-outfit mb-2">Intelligence Synthesis</h2>
                  <p className="text-slate-400 text-sm">AEGIS is cross-referencing transactional forensics with regulatory benchmarks...</p>
                </div>
                <div className="space-y-3">
                  <div className="flex justify-between text-[10px] font-bold uppercase tracking-widest text-slate-500">
                    <span>Forensic Analysis</span>
                    <span className="text-blue-400">Processing</span>
                  </div>
                  <div className="h-1 bg-white/5 rounded-full overflow-hidden">
                    <motion.div 
                      initial={{ width: 0 }}
                      animate={{ width: "100%" }}
                      transition={{ duration: 2, repeat: Infinity }}
                      className="h-full bg-blue-500"
                    />
                  </div>
                </div>
                <div className="pt-4 flex items-center justify-center gap-2 text-[10px] font-bold text-slate-500 uppercase tracking-tighter">
                  <Loader2 className="w-3 h-3 animate-spin" />
                  Securing intelligence stream...
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </ProtectedRoute>
  )
}

function StatusBadge({ status }: { status: string }) {
  const normalizedStatus = status?.toLowerCase()
  if (normalizedStatus === 'assigned' || normalizedStatus === 'open') {
     return <span className="flex items-center gap-1.5 text-[10px] font-bold text-blue-400 uppercase tracking-widest bg-blue-400/5 px-2 py-0.5 rounded border border-blue-400/20"><Clock className="w-3 h-3" /> {status?.replace('_', ' ')}</span>
  }
  if (normalizedStatus === 'closed' || normalizedStatus === 'completed') {
     return <span className="flex items-center gap-1.5 text-[10px] font-bold text-emerald-400 uppercase tracking-widest bg-emerald-400/5 px-2 py-0.5 rounded border border-emerald-400/20"><CheckCircle2 className="w-3 h-3" /> {status?.replace('_', ' ')}</span>
  }
  return <span className="flex items-center gap-1.5 text-[10px] font-bold text-slate-400 uppercase tracking-widest bg-slate-400/5 px-2 py-0.5 rounded border border-slate-400/20"><AlertCircle className="w-3 h-3" /> {status?.replace('_', ' ')}</span>
}
