'use client'

import React, { useEffect, useState } from 'react'
import { useParams, useRouter } from 'next/navigation'
import ProtectedRoute from '@/components/ProtectedRoute'
import Link from 'next/link'
import { motion, AnimatePresence } from 'framer-motion'
import { 
  FileText, 
  GraduationCap, 
  ShieldCheck, 
  AlertTriangle, 
  Lightbulb, 
  CheckCircle2, 
  ChevronLeft,
  Loader2,
  Download,
  Share2,
  Printer
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { api, DECISIONS, errorText, sarAPI } from '@/lib/api'
import DecisionBar from '@/components/DecisionBar'
import { useAuth } from '@/lib/AuthContext'
import { downloadFile } from '@/lib/csv'

export default function SARDetailPage() {
  const params = useParams()
  const sarId = params.id
  const router = useRouter()
  const [draft, setDraft] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  
  const [sar, setSar] = useState<any>(null)
  const [simulation, setSimulation] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [simulating, setSimulating] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const { user } = useAuth()

  const save = async () => {
    setSaving(true)
    setError('')
    try {
      router.push(`/sar/${(await sarAPI.revise(Number(sarId), draft!)).data.id}`)
    } catch (e) {
      setError(errorText(e, 'Your changes could not be saved.'))
      globalThis.scrollTo({ top: 0 }) // where the message is
      setSaving(false)
    }
  }

  const copyLink = async () => {
    await navigator.clipboard.writeText(window.location.href)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const downloadPackage = async () => {
    setError('')
    try {
      const r = await sarAPI.package(Number(sarId))
      downloadFile(`${sar.sar_ref}.zip`, r.data, 'application/zip')
    } catch {
      setError('The filing package could not be downloaded.')
    }
  }

  useEffect(() => {
    fetchSARDetails()
  }, [sarId])

  const fetchSARDetails = async () => {
    try {
      const response = await api.get(`/sar/${sarId}`)
      if (response.status === 200) {
        setSar(response.data)
      }
    } catch (error) {
      setError(errorText(error, 'The report could not be loaded.'))
    } finally {
      setLoading(false)
    }
  }

  const runSimulation = async () => {
    setSimulating(true)
    try {
      const response = await api.post(`/risk/sar/${sarId}/simulate`)
      if (response.status === 200) {
        setSimulation(response.data.simulation)
      }
    } catch (error) {
      setError(errorText(error, 'The review could not be run.'))
    } finally {
      setSimulating(false)
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-[calc(100vh-160px)]">
        <Loader2 className="w-10 h-10 text-blue-500 animate-spin" />
        <p className="mt-4 text-slate-400 font-medium">Loading the report</p>
      </div>
    )
  }

  if (!sar) {
    return (
      <ProtectedRoute>
        <div className="max-w-7xl mx-auto px-4 py-20 text-center">
            <AlertTriangle className="w-16 h-16 text-yellow-500 mx-auto mb-6" />
            <h1 className="text-3xl font-bold mb-4">Report not found</h1>
            <p className="text-slate-400 mb-8">{error || 'It may not exist, or you may not have access to it.'}</p>
            <Link href="/sar" className="glossy-button inline-flex items-center gap-2">
              <ChevronLeft className="w-4 h-4" />
              All reports
            </Link>
        </div>
      </ProtectedRoute>
    )
  }

  const editable = user?.role !== 'auditor' && ['pending', 'returned'].includes(sar.decision)

  return (
    <ProtectedRoute>
      <div className="max-w-[1600px] mx-auto space-y-8 animate-fade-in">
        {/* Header Actions */}
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300 print:hidden">{error}</p>}
        <div className="flex items-center justify-between gap-4 print:hidden">
          <Link href="/sar" className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-400 hover:text-white transition-all">
            <ChevronLeft className="w-5 h-5" />
          </Link>
          <div className="flex items-center gap-3">
             <button aria-label="Print" title="Print" onClick={() => window.print()} className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-400 hover:text-blue-400 transition-all"><Printer className="w-5 h-5" /></button>
             <button aria-label="Download" title="Download" onClick={() => downloadFile(`${sar.sar_ref}.txt`, sar.narrative ?? '')} className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-400 hover:text-blue-400 transition-all"><Download className="w-5 h-5" /></button>
             <button aria-label="Copy link" title="Copy link" onClick={copyLink} className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-slate-400 hover:text-blue-400 transition-all">{copied ? <CheckCircle2 className="w-5 h-5 text-emerald-400" /> : <Share2 className="w-5 h-5" />}</button>
             {user?.role === 'admin' && sar.approved && <button onClick={downloadPackage} className="glossy-button">Download filing package</button>}
          </div>
        </div>

        {sar.decided_by_name && (
          <p className="p-4 rounded-xl bg-white/5 border border-white/10 text-sm">
            {DECISIONS[sar.decision]} by {sar.decided_by_name} on {new Date(sar.decided_at + 'Z').toLocaleString()}.{sar.decision_note && ` Note: ${sar.decision_note}`}
          </p>
        )}
        {user?.role === 'admin' && sar.decision === 'pending' && user.id !== sar.created_by && <DecisionBar sarId={sar.id} onDecided={fetchSARDetails} />}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          {/* Document Section */}
          <div className="lg:col-span-8 print:col-span-12 space-y-8">
            <div className="glass-card overflow-hidden">
               <div className="bg-white/5 border-b border-white/10 px-8 py-6 flex items-center justify-between">
                  <div>
                    <h1 className="text-2xl font-bold font-outfit">Report</h1>
                    <p className="text-xs text-slate-500 mt-1 break-all">{sar.sar_ref}</p>
                  </div>
                  <div className="flex gap-3 shrink-0 print:hidden">
                  {editable && draft === null && <button onClick={() => setDraft(sar.narrative ?? '')} className="px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-sm hover:bg-white/10">Edit</button>}
                  {!simulation && (
                    <button
                      onClick={runSimulation}
                      disabled={simulating}
                      className="glossy-button flex items-center gap-2"
                    >
                      {simulating ? <Loader2 className="w-4 h-4 animate-spin" /> : <GraduationCap className="w-4 h-4" />}
                      {simulating ? 'Checking' : 'Check coverage'}
                    </button>
                  )}
                  </div>
               </div>
               
                <article className="p-12 bg-white text-slate-900 min-h-[600px]">
                  <header className="flex justify-between items-start gap-8 mb-10 pb-8 border-b-2 border-slate-900">
                    <div>
                      <div className="flex items-center gap-2 mb-2">
                        <ShieldCheck className="w-7 h-7" />
                        <span className="text-xl font-bold tracking-tight">AEGIS</span>
                      </div>
                      <h2 className="text-lg font-bold">Suspicious activity report</h2>
                    </div>
                    <dl className="text-sm grid grid-cols-[auto_auto] gap-x-4 gap-y-1">
                      <dt className="text-slate-500">Case</dt><dd className="font-medium">{sar.case_ref}</dd>
                      <dt className="text-slate-500">Subject</dt><dd className="font-medium">{sar.customer?.name ?? 'Not linked'}</dd>
                      <dt className="text-slate-500">Date</dt><dd className="font-medium">{new Date(sar.created_at + 'Z').toLocaleDateString(undefined, { dateStyle: 'long' })}</dd>
                      <dt className="text-slate-500">Status</dt><dd className="font-medium">{DECISIONS[sar.decision]}</dd>
                    </dl>
                  </header>
                  {draft === null
                    ? <div className="whitespace-pre-wrap leading-relaxed max-w-prose">{sar.narrative || 'This report has no narrative.'}</div>
                    : <div className="space-y-4">
                        <label className="block text-sm">Saving creates a new version under your name, so someone else has to approve it. Cited transactions are checked against the records.
                          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} rows={28} maxLength={50000} className="mt-3 w-full rounded-lg border border-slate-300 p-4 text-base leading-relaxed" />
                        </label>
                        <div className="flex gap-3">
                          <button onClick={save} disabled={saving || draft.trim() === (sar.narrative ?? '').trim()} className="glossy-button disabled:opacity-40">Save new version</button>
                          <button onClick={() => { setDraft(null); setError('') }} className="px-5 py-2.5 rounded-xl border border-slate-300 text-sm">Cancel</button>
                        </div>
                      </div>}
                </article>
            </div>

            {/* Simulation Results (Expanded) */}
            <AnimatePresence>
              {simulation && (
                <motion.div 
                  initial={{ opacity: 0, y: 30 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="space-y-8"
                >
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                    <div className="glass-card p-6 border-blue-500/20 bg-blue-500/5">
                      <span className="stat-label mb-2 block">Coverage score</span>
                      <div className="text-5xl font-bold font-outfit text-blue-400">
                        {(simulation.overall_defensibility_score * 100).toFixed(0)}%
                      </div>
                      <div className="mt-4 flex items-center gap-2">
                        <span className={cn("px-3 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest", getReadinessBg(simulation.regulatory_readiness))}>
                          {simulation.regulatory_readiness.replace(/_/g, ' ')}
                        </span>
                      </div>
                    </div>

                    <div className="glass-card p-6 flex flex-col items-center justify-center text-center">
                       <span className="stat-label mb-2 block">Coverage grade</span>
                       <div className={cn("text-3xl font-black font-outfit", getGradeColor(simulation.grade))}>
                         {simulation.grade}
                       </div>
                       <p className="text-[10px] font-bold text-slate-500 uppercase mt-4 tracking-tighter">Keyword-based check, not a regulator's verdict</p>
                    </div>

                    <div className="glass-card p-6">
                      <h4 className="text-xs font-bold font-outfit uppercase tracking-widest mb-6 text-slate-400">By requirement</h4>
                      <div className="space-y-4">
                        {Object.entries(simulation.requirement_scores).map(([req, score]: [string, any]) => (
                          <div key={req}>
                            <div className="flex justify-between text-[10px] font-bold uppercase tracking-wider mb-1.5">
                              <span className="text-slate-400">{req.replace(/_/g, ' ')}</span>
                              <span className="text-white">{(score.score * 100).toFixed(0)}%</span>
                            </div>
                            <div className="h-1 bg-white/5 rounded-full overflow-hidden">
                              <motion.div 
                                initial={{ width: 0 }}
                                animate={{ width: `${score.score * 100}%` }}
                                className={cn("h-full", score.score >= 0.8 ? 'bg-emerald-500' : 'bg-blue-500')}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                     <div className="glass-card p-6">
                        <h3 className="text-lg font-bold font-outfit mb-6 flex items-center gap-2">
                          <AlertTriangle className="w-5 h-5 text-red-400" />
                          What is thin
                        </h3>
                        <div className="space-y-4">
                          {simulation.gaps?.map((gap: any, idx: number) => (
                            <div key={idx} className="p-4 rounded-xl bg-white/5 border border-white/5 flex gap-4">
                               <div className={cn("w-1 h-12 rounded-full shrink-0", gap.severity === 'CRITICAL' ? 'bg-red-500' : 'bg-orange-500')} />
                               <div>
                                  <div className="flex items-center gap-2 mb-1">
                                    <span className="text-[10px] font-bold uppercase tracking-tighter text-slate-400">{gap.requirement.replace(/_/g, ' ')}</span>
                                    <span className={cn("text-[8px] font-bold px-1.5 rounded leading-none py-0.5", gap.severity === 'CRITICAL' ? 'bg-red-500 text-white' : 'bg-orange-500 text-black')}>
                                      {gap.severity}
                                    </span>
                                  </div>
                                  <p className="text-sm text-slate-300 font-medium">{gap.gap}. {gap.required_improvement}.</p>
                               </div>
                            </div>
                          ))}
                        </div>
                     </div>

                     <div className="glass-card p-6">
                        <h3 className="text-lg font-bold font-outfit mb-6 flex items-center gap-2">
                          <Lightbulb className="w-5 h-5 text-amber-400" />
                          How to improve it
                        </h3>
                        <div className="space-y-4">
                          {simulation.recommendations?.map((rec: any, idx: number) => (
                            <div key={idx} className="p-4 rounded-xl bg-white/5 border border-white/5 group hover:border-blue-500/30 transition-all">
                               <div className="flex items-start gap-4">
                                  <div className="w-8 h-8 rounded-lg bg-blue-500/10 flex items-center justify-center text-blue-400 shrink-0">
                                    {idx + 1}
                                  </div>
                                  <div>
                                    <p className="text-sm font-semibold text-white mb-1">{rec.action}</p>
                                    <div className="flex items-center gap-2">
                                       <span className="text-[10px] text-slate-500 uppercase font-bold tracking-tighter">Worth</span>
                                       <span className="text-[10px] text-emerald-400 font-bold">{rec.expected_impact}</span>
                                    </div>
                                  </div>
                               </div>
                            </div>
                          ))}
                        </div>
                     </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* Metadata Sidebar */}
          <div className="lg:col-span-4 space-y-8 print:hidden">
            <div className="glass-card p-6 space-y-8">
               <div className="flex items-center justify-between">
                  <h2 className="text-lg font-bold font-outfit">Quality and findings</h2>
               </div>
               
               <div className="space-y-6">
                  {sar.cqi ? <div>
                    <span className="stat-label">Compliance quality index</span>
                    <div className="mt-2 text-4xl font-bold font-outfit premium-gradient-text">{Math.round(sar.cqi.overall_score * 100)}%</div>
                    <div className="grid grid-cols-2 gap-4 mt-4">
                       <ScoreMetric label="Evidence" value={sar.cqi.evidence_coverage} />
                       <ScoreMetric label="Traceability" value={sar.cqi.traceability} />
                       <ScoreMetric label="Finding strength" value={sar.cqi.confidence} />
                       <ScoreMetric label="Completeness" value={sar.cqi.completeness} />
                    </div>
                  </div> : <p className="text-sm text-slate-400">This report has not been scored.</p>}

                  <div className="pt-6 border-t border-white/5 space-y-6">
                     <div>
                       <span className="stat-label">Detected patterns</span>
                       <ul className="mt-3 space-y-2">
                         {sar.typologies.map((t: any) => (
                           <li key={t.detection_type} className="text-sm">
                             <div className="flex justify-between"><span className="capitalize">{t.detection_type.replace(/_/g, ' ')}</span><span className="text-slate-400">{Math.round(t.score * 100)}%</span></div>
                             {t.details && <p className="text-xs text-slate-400 mt-1">{JSON.parse(t.details).evidence}.</p>}
                           </li>
                         ))}
                         {!sar.typologies.length && <li className="text-sm text-slate-400">None found.</li>}
                       </ul>
                     </div>
                     <div>
                       <span className="stat-label">Written by</span>
                       <p className="mt-1 text-sm font-semibold">{sar.author_name}</p>
                     </div>
                  </div>
               </div>
            </div>

            <Link href={`/cases/${sar.case_id}`} className="glass-card p-6 flex items-center justify-between group hover:bg-blue-600/10">
               <div>
                  <h4 className="font-bold opacity-40 text-[10px] uppercase tracking-widest mb-1">Case</h4>
                  <p className="font-semibold text-blue-400 group-hover:text-white transition-colors">Open {sar.case_ref}</p>
               </div>
               <ChevronLeft className="w-5 h-5 text-slate-700 rotate-180" />
            </Link>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  )
}

function ScoreMetric({ label, value }: any) {
  return (
    <div className="bg-white/5 rounded-xl p-3 border border-white/5">
       <div className="text-[9px] font-bold text-slate-500 uppercase tracking-widest mb-1">{label}</div>
       <div className="text-lg font-bold font-outfit">{(value * 100 || 0).toFixed(0)}%</div>
    </div>
  )
}

function getGradeColor(grade: string) {
  if (grade?.startsWith('A')) return 'text-emerald-400 drop-shadow-[0_0_15px_rgba(16,185,129,0.3)]'
  if (grade?.startsWith('B')) return 'text-blue-400 drop-shadow-[0_0_15px_rgba(59,130,246,0.3)]'
  if (grade?.startsWith('C')) return 'text-amber-400 drop-shadow-[0_0_15px_rgba(245,158,11,0.3)]'
  return 'text-red-400 drop-shadow-[0_0_15px_rgba(239,68,68,0.3)]'
}

function getReadinessBg(status: string) {
  if (status === 'READY_TO_FILE') return 'bg-emerald-500 text-black'
  if (status === 'MINOR_REVISIONS_NEEDED') return 'bg-blue-500 text-white'
  if (status === 'SIGNIFICANT_REVISIONS_REQUIRED') return 'bg-amber-500 text-black'
  return 'bg-red-500 text-white'
}
