'use client'

import { FormEvent, useEffect, useRef, useState } from 'react'
import { casesAPI, errorText } from '@/lib/api'

const field = 'mt-1 w-full bg-white/5 border border-white/10 rounded-xl py-2.5 px-4 text-sm focus:border-blue-500/50 outline-none'

export default function NewCaseDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (c: any) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [customers, setCustomers] = useState<any[]>([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    casesAPI.customers().then((r) => setCustomers(r.data)).catch((e) => setError(errorText(e, 'Customers could not be loaded.')))
  }, [])

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget))
    setSaving(true)
    setError('')
    try {
      const r = await casesAPI.create({ ...f, customer_id: f.customer_id ? Number(f.customer_id) : null })
      onCreated(r.data)
    } catch (err) {
      setError(errorText(err, 'The case could not be created.'))
      setSaving(false)
    }
  }

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="new-case" className="w-full max-w-lg rounded-2xl bg-dark-800 border border-white/10 p-8 text-slate-100 backdrop:bg-black/70">
      <h2 id="new-case" className="text-2xl font-bold font-outfit mb-6">New case</h2>
      <form onSubmit={submit} className="space-y-5">
        <label className="block text-sm">Reference
          <input name="case_ref" required minLength={3} maxLength={150} defaultValue={`CASE-${new Date().toISOString().replace(/\D/g, '').slice(0, 14)}-${Math.random().toString(36).slice(2, 6).toUpperCase()}`} className={field} />
        </label>
        <label className="block text-sm">Title
          <input name="title" required minLength={3} maxLength={300} autoFocus className={field} />
        </label>
        <label className="block text-sm">Customer
          <select name="customer_id" className={`${field} bg-dark-800`}>
            <option value="">Not linked yet</option>
            {customers.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.customer_id})</option>)}
          </select>
        </label>
        <label className="block text-sm">What happened
          <textarea name="description" rows={4} className={field} />
        </label>
        {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className="px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-sm">Cancel</button>
          <button disabled={saving} className="glossy-button disabled:opacity-50">{saving ? 'Creating…' : 'Create case'}</button>
        </div>
      </form>
    </dialog>
  )
}
