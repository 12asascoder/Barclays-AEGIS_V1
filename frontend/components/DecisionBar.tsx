'use client'

import { FormEvent, useState } from 'react'
import { errorText, sarAPI } from '@/lib/api'

/** Approve, send back or reject. The last two need a reason. */
export default function DecisionBar({ sarId, onDecided }: { sarId: number; onDecided: () => Promise<void> }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const decision = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement).value
    setBusy(true)
    setError('')
    try {
      await sarAPI.decide(sarId, decision, String(form.get('note')))
      await onDecided()
    } catch (err) {
      setError(errorText(err, 'The decision could not be saved.'))
    }
    setBusy(false)
  }

  const quiet = 'px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 text-sm hover:bg-white/10 disabled:opacity-40'
  return (
    <form onSubmit={submit} aria-label="Decision" className="rounded-2xl border border-blue-500/30 bg-blue-500/5 p-6 space-y-4 print:hidden">
      <label className="block text-sm">Your note (needed to send back or reject)
        <textarea name="note" rows={2} maxLength={2000} className="mt-1 w-full bg-white/5 border border-white/10 rounded-xl py-2.5 px-4 text-sm focus:border-blue-500/50 outline-none" />
      </label>
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      <div className="flex flex-wrap gap-3">
        <button disabled={busy} value="approved" className="glossy-button disabled:opacity-40">Approve</button>
        <button disabled={busy} value="returned" className={quiet}>Send back</button>
        <button disabled={busy} value="rejected" className={quiet}>Reject, don't file</button>
      </div>
    </form>
  )
}
