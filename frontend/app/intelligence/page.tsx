'use client'

import { ReactNode, useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { Loader2, RefreshCw } from 'lucide-react'
import ProtectedRoute from '@/components/ProtectedRoute'
import { api, errorText } from '@/lib/api'

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 })
const plain = (s: string) => s.replace(/_/g, ' ')

export default function IntelligencePage() {
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)

  const load = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      setData((await api.get('/risk/intelligence/cross-case')).data.intelligence)
    } catch (e) {
      setError(errorText(e, 'The analysis could not be loaded.'))
    }
    setBusy(false)
  }, [])
  useEffect(() => { load() }, [load])

  return (
    <ProtectedRoute>
      <div className="max-w-6xl mx-auto space-y-8 animate-fade-in">
        <header className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <h1 className="text-3xl font-bold font-outfit">Links between cases</h1>
            <p className="text-slate-400 mt-1 max-w-2xl">Counted from the transaction checks behind every current report. {data && `${data.total_reports_analyzed} reports included.`}</p>
          </div>
          <button onClick={load} disabled={busy} className="px-4 py-2.5 rounded-xl bg-white/5 border border-white/10 text-sm hover:bg-white/10 flex items-center gap-2 disabled:opacity-50">
            <RefreshCw className="w-4 h-4" />Refresh
          </button>
        </header>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {!data && busy && <Loader2 className="w-8 h-8 text-blue-500 animate-spin mx-auto" />}
        {data && <>
          <Section title="What to do next" empty="Nothing needs attention." items={data.recommendations}>
            {(r: any) => <li key={r.category} className="py-4"><p className="font-semibold">{r.finding}</p><p className="text-sm text-slate-400 mt-1">{r.action}</p></li>}
          </Section>

          <Section title="Shared counterparties" note="The same party in the suspicious transactions of more than one customer. Everyday shops and payroll are left out." empty="No counterparty appears for two customers." items={data.shared_counterparties}>
            {(s: any) => <li key={s.counterparty} className="py-4 grid gap-1 sm:grid-cols-[14rem_1fr_auto]">
              <span className="font-semibold">{s.counterparty}</span>
              <span className="text-sm text-slate-400">{s.customers.join(', ')}</span>
              <span className="text-sm sm:text-right">{s.transactions} transactions, {number.format(s.amount)}</span>
            </li>}
          </Section>

          <div className="grid gap-8 lg:grid-cols-2 items-start">
            <Section title="Customers with several cases" empty="No customer has more than one case." items={data.network_risks}>
              {(r: any) => <li key={r.customer_id} className="py-4"><p className="font-semibold">{r.customer_name}</p><p className="text-sm text-slate-400 mt-1 break-words">{r.linked_cases.join(', ')}</p></li>}
            </Section>

            <Section title="Reports showing the same patterns" empty="No two reports share the same set of patterns." items={data.pattern_clusters}>
              {(c: any) => <li key={c.patterns.join()} className="py-4">
                <p className="font-semibold first-letter:uppercase">{c.patterns.map(plain).join(', ')}</p>
                <p className="text-sm mt-1 flex flex-wrap gap-x-3">{c.sars.map((s: any) => <Link key={s.id} href={`/sar/${s.id}`} className="text-blue-400 hover:underline">{s.case_ref}</Link>)}</p>
              </li>}
            </Section>

            <Section title="Rising and falling patterns" note="The last 30 days against the 30 before, once a pattern has five or more reports." empty="No clear change." items={data.drift_alerts}>
              {(d: any) => <li key={d.typology} className="py-4">
                <p className="font-semibold first-letter:uppercase">{plain(d.typology)} went from {d.previous_count} to {d.recent_count}</p>
                <p className="text-sm text-slate-400 mt-1">{d.recommendation}</p>
              </li>}
            </Section>

            <Section title="Watched terms" note="Words such as crypto, mixer and mule that came up in two or more reports in the last 30 days." empty="None came up more than once." items={data.emerging_typologies}>
              {(t: any) => <li key={t.pattern_keyword} className="py-4 flex justify-between"><span className="font-semibold capitalize">{t.pattern_keyword}</span><span className="text-sm text-slate-400">{t.frequency} reports</span></li>}
            </Section>
          </div>
        </>}
      </div>
    </ProtectedRoute>
  )
}

function Section({ title, note, empty, items, children }: { title: string; note?: string; empty: string; items: any[]; children: (item: any) => ReactNode }) {
  return (
    <section className="glass-card p-8">
      <h2 className="text-xl font-bold font-outfit">{title}</h2>
      {note && <p className="text-sm text-slate-400 mt-1">{note}</p>}
      <ul className="mt-3 divide-y divide-white/5">{items.length ? items.map(children) : <li className="py-4 text-slate-400">{empty}</li>}</ul>
    </section>
  )
}
