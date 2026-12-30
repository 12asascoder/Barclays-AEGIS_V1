'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { ChevronLeft, FilePlus, Loader2 } from 'lucide-react'
import ProtectedRoute from '@/components/ProtectedRoute'
import { casesAPI, DECISIONS, errorText, sarAPI } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 })

export default function CasePage() {
  const id = Number(useParams().id)
  const router = useRouter()
  const { user } = useAuth()
  const [item, setItem] = useState<any>(null)
  const [risk, setRisk] = useState<any>(null)
  const [reports, setReports] = useState<any[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    casesAPI.get(id).then(async ({ data }) => {
      setItem(data)
      const sars = await sarAPI.list()
      setReports(sars.data.filter((s: any) => s.case_id === id))
      if (data.customer) setRisk((await casesAPI.analyze(id)).data.risk_profile)
    }).catch((e) => setError(errorText(e, 'The case could not be loaded.')))
  }, [id])

  const generate = async () => {
    setBusy(true)
    setError('')
    try {
      router.push(`/sar/${(await sarAPI.generate(id)).data.id}`)
    } catch (e) {
      setError(errorText(e, 'The report could not be generated.'))
      setBusy(false)
    }
  }

  const take = async () => {
    setError('')
    try {
      setItem((await casesAPI.take(id)).data)
    } catch (e) {
      setError(errorText(e, 'The case could not be assigned to you.'))
    }
  }

  return (
    <ProtectedRoute>
      <div className="max-w-5xl mx-auto space-y-8 animate-fade-in">
        <Link href="/cases" className="inline-flex items-center gap-1 text-sm text-slate-400 hover:text-white"><ChevronLeft className="w-4 h-4" />All cases</Link>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {!item && !error && <Loader2 className="w-8 h-8 text-blue-500 animate-spin mx-auto" />}
        {item && <>
          <header className="flex flex-wrap items-start justify-between gap-6">
            <div className="max-w-2xl">
              <p className="text-sm text-blue-400">{item.case_ref}, {item.status.replace('_', ' ')}</p>
              <h1 className="text-3xl font-bold font-outfit mt-1">{item.title}</h1>
              <p className="text-slate-400 mt-3">{item.description}</p>
              <p className="text-sm text-slate-400 mt-3">{item.assignee ? `Assigned to ${item.assignee}` : 'Nobody has this case yet'}</p>
            </div>
            {user?.role !== 'auditor' && item.status !== 'closed' && (<div className="flex gap-3">
              {!item.assignee && <button onClick={take} className="px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-sm hover:bg-white/10">Take this case</button>}
              <button onClick={generate} disabled={busy} className="glossy-button flex items-center gap-2 disabled:opacity-50">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <FilePlus className="w-4 h-4" />}Generate report
              </button>
            </div>)}
          </header>

          <section className="glass-card p-8">
            <h2 className="text-xl font-bold font-outfit">Transaction risk</h2>
            {!item.customer && <p className="mt-3 text-slate-400">No customer is linked to this case, so there are no transactions to check.</p>}
            {risk && <>
              <p className="mt-3 text-slate-300">
                {risk.customer_name}: {number.format(risk.total_transactions)} transactions, {number.format(risk.total_volume)} in total.
                Overall risk is <strong>{risk.risk_level.toLowerCase()}</strong> ({Math.round(risk.overall_risk_score * 100)}%).
              </p>
              <ul className="mt-6 divide-y divide-white/5">
                {risk.detections.map((d: any) => (
                  <li key={d.type} className="py-4 grid gap-2 sm:grid-cols-[12rem_1fr_4rem]">
                    <span className="font-semibold capitalize">{d.type.replace(/_/g, ' ')}</span>
                    <span className="text-sm text-slate-400">{d.evidence}. {d.recommendation}.</span>
                    <span className="sm:text-right">{Math.round(d.score * 100)}%</span>
                  </li>
                ))}
                {!risk.detections.length && <li className="py-4 text-slate-400">The checks found nothing unusual.</li>}
              </ul>
            </>}
          </section>

          <section className="glass-card p-8">
            <h2 className="text-xl font-bold font-outfit">Reports</h2>
            <ul className="mt-3 divide-y divide-white/5">
              {reports.map((s) => (
                <li key={s.id}><Link href={`/sar/${s.id}`} className="py-3 flex justify-between gap-4 text-sm hover:text-blue-400"><span className="break-all">{s.sar_ref}</span><span className="text-slate-400">{DECISIONS[s.decision]}</span></Link></li>
              ))}
              {!reports.length && <li className="py-3 text-slate-400">None yet.</li>}
            </ul>
          </section>
        </>}
      </div>
    </ProtectedRoute>
  )
}
