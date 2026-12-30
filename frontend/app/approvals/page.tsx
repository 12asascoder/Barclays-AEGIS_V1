'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import ProtectedRoute from '@/components/ProtectedRoute'
import { approvalsAPI, errorText } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'

const since = (iso: string) => {
  const hours = Math.floor((Date.now() - new Date(iso + 'Z').getTime()) / 3_600_000)
  return hours < 1 ? 'less than an hour' : hours < 48 ? `${hours} hour${hours === 1 ? '' : 's'}` : `${Math.floor(hours / 24)} days`
}
const quiet = 'px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-sm hover:bg-white/10 disabled:opacity-40'

export default function ApprovalsPage() {
  const { user } = useAuth()
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => approvalsAPI.inbox().then((r) => setData(r.data)).catch((e) => setError(errorText(e, 'Approvals could not be loaded.'))), [])
  useEffect(() => { if (user?.role === 'admin') load() }, [load, user])

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(errorText(e, 'That could not be saved.'))
    }
    await load()
    setBusy(false)
  }

  // One card for each name, with every listed party it resembles
  const parties = Object.values((data?.sanctions ?? []).reduce((all: Record<string, any[]>, m: any) => {
    (all[`${m.customer_id}|${m.name}|${m.is_customer}`] ??= []).push(m)
    return all
  }, {})) as any[][]

  return (
    <ProtectedRoute>
      <div className="max-w-5xl mx-auto space-y-10 animate-fade-in">
        <div>
          <h1 className="text-3xl font-bold font-outfit">Approvals</h1>
          <p className="text-slate-400 mt-1">AEGIS imports, checks and drafts by itself. Whether to file is always your decision.</p>
        </div>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {!data && !error && <p className="text-slate-400">Loading…</p>}

        {data && <>
          {!data.pipeline.running && (
            <p role="alert" className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/20 text-sm text-amber-200">
              {data.pipeline.last_run_at ? `The automatic pipeline last ran ${since(data.pipeline.last_run_at)} ago.` : 'The automatic pipeline has never run.'} New transactions are not being checked. Restart AEGIS: ./start.sh, or ./install.sh if it is installed.
            </p>
          )}
          {data.pipeline.last_error && (
            <div role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300 flex items-start justify-between gap-6">
              <p className="whitespace-pre-line break-words min-w-0">{data.pipeline.last_error}</p>
              <button disabled={busy} onClick={() => run(approvalsAPI.clearError)} className={`${quiet} shrink-0 text-slate-100`}>Mark as handled</button>
            </div>
          )}

          <section aria-labelledby="waiting" className="space-y-4">
            <h2 id="waiting" className="text-xl font-bold font-outfit">Waiting for your decision ({data.pending.length})</h2>
            {!data.pending.length && <p className="text-slate-400">Nothing is waiting. New reports appear here as soon as AEGIS drafts them.</p>}
            <ul className="space-y-3">
              {data.pending.map((s: any) => (
                <li key={s.id} className="rounded-2xl border border-white/10 bg-white/[0.03] p-6 flex flex-wrap items-center justify-between gap-6">
                  <div className="min-w-0 flex-1 basis-80">
                    <h3 className="font-semibold text-lg">{s.customer?.name ?? s.case_title}</h3>
                    <p className="text-sm text-slate-300 mt-1 first-letter:uppercase">{s.typologies.map((t: any) => t.detection_type.replace(/_/g, ' ')).join(', ') || 'No pattern named'}</p>
                    <p className={`text-sm mt-2 ${s.reminders_sent >= data.overdue_after ? 'text-amber-300' : 'text-slate-500'}`}>
                      Waiting {since(s.created_at)}. {s.reminders_sent === 1 ? '1 reminder' : `${s.reminders_sent} reminders`} so far{s.reminders_sent >= data.overdue_after ? '; overdue' : ''}.
                    </p>
                  </div>
                  <Link href={`/sar/${s.id}`} className="glossy-button">Read and decide</Link>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="names" className="space-y-4">
            <div>
              <h2 id="names" className="text-xl font-bold font-outfit">Sanctions list matches ({parties.length})</h2>
              <p className="text-sm text-slate-400 mt-1">{data.sanctions_lists.length
                ? `Names are compared with ${data.sanctions_lists.map((s: any) => `${s.source} (${s.names.toLocaleString()} names, loaded ${since(s.fetched_at)} ago)`).join(', ')}.`
                : 'No sanctions lists are loaded, so names are not being checked. An administrator of this computer can run: backend/venv/bin/python backend/manage.py update-sanctions'}</p>
              {data.sanctions_lists.some((s: any) => Date.now() - new Date(s.fetched_at + 'Z').getTime() > 3 * 86_400_000) && <p role="alert" className="text-sm text-amber-300 mt-1">A list is more than three days old, so recent additions may be missed.</p>}
            </div>
            <ul className="space-y-3">
              {parties.map((group) => (
                <li key={group[0].id} className="rounded-2xl border border-white/10 p-6 space-y-4">
                  <div>
                    <h3 className="font-semibold text-lg">{group[0].name}</h3>
                    <p className="text-sm text-slate-400">{group[0].is_customer ? 'Your customer' : `Dealt with your customer ${group[0].customer}`}. Is this one of the listed parties below?</p>
                  </div>
                  <ul className="divide-y divide-white/5">
                    {group.map((m) => (
                      <li key={m.id} className="py-3 flex flex-wrap items-center justify-between gap-4 text-sm">
                        <div className="min-w-0 flex-1 basis-80">
                          <p className="font-semibold">{m.listed_name}</p>
                          <p className="text-slate-400 break-words">{m.source} list, reference {m.ref}. {(m.score * 100).toFixed(0)}% similar. {m.details}</p>
                        </div>
                        <button disabled={busy} onClick={() => run(() => approvalsAPI.answerSanctions([m.id], true))} className={quiet}>Yes, draft a report</button>
                      </li>
                    ))}
                  </ul>
                  <button disabled={busy} onClick={() => run(() => approvalsAPI.answerSanctions(group.map((m) => m.id), false))} className={quiet}>{group.length === 1 ? 'No, someone else' : 'No, none of these'}</button>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="dismissed" className="space-y-4">
            <div>
              <h2 id="dismissed" className="text-xl font-bold font-outfit">Dismissals to check ({data.spot_checks.length})</h2>
              <p className="text-sm text-slate-400 mt-1">AEGIS didn't think these needed a report. Checking them shows whether it is missing anything.</p>
            </div>
            <ul className="space-y-3">
              {data.spot_checks.map((c: any) => {
                const found = JSON.parse(c.findings)
                return (
                  <li key={c.id} className="rounded-2xl border border-white/10 p-6 flex flex-wrap items-center justify-between gap-6">
                    <div className="min-w-0 flex-1 basis-80">
                      <h3 className="font-semibold">{c.customer.name}</h3>
                      <p className="text-sm text-slate-400 mt-1">
                        {c.transactions} new transactions. {found.length ? found.map((f: any) => f.evidence).join('. ') : 'No pattern found'}.
                        {c.model_score != null && ` The model ranks it above ${(c.model_score * 100).toFixed(0)}% of ordinary accounts.`}
                      </p>
                    </div>
                    <div className="flex gap-3">
                      <button disabled={busy} onClick={() => run(() => approvalsAPI.answerCheck(c.id, true))} className={quiet}>Agree, no report</button>
                      <button disabled={busy} onClick={() => run(() => approvalsAPI.answerCheck(c.id, false))} className={quiet}>Draft a report</button>
                    </div>
                  </li>
                )
              })}
            </ul>
          </section>

          <p className="text-sm text-slate-500">
            Detection model from {data.pipeline.model}. {data.email_reminders ? 'Reminders are also sent by email.' : 'Email reminders are not set up.'}
          </p>
        </>}
      </div>
    </ProtectedRoute>
  )
}
