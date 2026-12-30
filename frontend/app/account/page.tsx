'use client'

import { FormEvent, useState } from 'react'
import ProtectedRoute from '@/components/ProtectedRoute'
import { authAPI, errorText } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'

const field = 'mt-1 w-full bg-white/5 border border-white/10 rounded-xl py-2.5 px-4 text-sm focus:border-blue-500/50 outline-none'

export default function AccountPage() {
  const { user, logout } = useAuth()
  const [error, setError] = useState('')
  const [changed, setChanged] = useState(false)

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    setError('')
    if (form.get('new') !== form.get('again')) return setError('The two new passwords are different.')
    try {
      await authAPI.changePassword(String(form.get('current')), String(form.get('new')))
      setChanged(true)
      setTimeout(() => { logout(); globalThis.location.assign('/login') }, 1500)
    } catch (err) {
      setError(errorText(err, 'The password could not be changed.'))
    }
  }

  return (
    <ProtectedRoute>
      <div className="max-w-md mx-auto space-y-8 animate-fade-in">
        <div>
          <h1 className="text-3xl font-bold font-outfit">Your account</h1>
          <p className="text-slate-400 mt-1">Signed in as {user?.username}. Changing your password signs you out everywhere.</p>
        </div>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {changed && <p role="status" className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-sm text-emerald-300">Password changed. Sign in with the new one.</p>}
        <form onSubmit={submit} className="glass-card p-8 space-y-4 text-sm">
          <label className="block">Current password<input name="current" type="password" required autoComplete="current-password" className={field} /></label>
          <label className="block">New password (8 or more characters)<input name="new" type="password" required minLength={8} maxLength={72} autoComplete="new-password" className={field} /></label>
          <label className="block">New password again<input name="again" type="password" required autoComplete="new-password" className={field} /></label>
          <button disabled={changed} className="glossy-button w-full disabled:opacity-50">Change password</button>
        </form>
      </div>
    </ProtectedRoute>
  )
}
