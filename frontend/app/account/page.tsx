'use client'

import { FormEvent, useCallback, useEffect, useState } from 'react'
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
        <TwoStep />
      </div>
    </ProtectedRoute>
  )
}

function TwoStep() {
  const { startSession } = useAuth()
  const [state, setState] = useState<any>(null)
  const [setup, setSetup] = useState<any>(null)
  const [codes, setCodes] = useState<string[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => authAPI.twoStep().then((r) => setState(r.data)).catch((e) => setError(errorText(e, 'Two-step sign-in could not be loaded.'))), [])
  useEffect(() => { load() }, [load])

  const send = (action: (form: FormData) => Promise<void>) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    setError('')
    setBusy(true)
    try {
      await action(new FormData(form))
      form.reset()
      await load()
    } catch (err) {
      setError(errorText(err, 'That could not be saved.'))
    }
    setBusy(false)
  }
  const start = send(async (f) => setSetup((await authAPI.setUpTwoStep(String(f.get('password')))).data))
  const finish = send(async (f) => {
    const { data } = await authAPI.turnOnTwoStep(String(f.get('code')))
    startSession(data.access_token)
    setCodes(data.backup_codes)
    setSetup(null)
  })
  const stop = send(async (f) => {
    startSession((await authAPI.turnOffTwoStep(String(f.get('password')), String(f.get('code')))).data.access_token)
    setCodes([])
  })

  return (
    <section aria-labelledby="two-step" className="glass-card p-8 space-y-4 text-sm">
      <h2 id="two-step" className="text-xl font-bold font-outfit">Two-step sign-in</h2>
      {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-300">{error}</p>}
      {state?.required && !state.on && <p className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-200">Set this up to use the rest of AEGIS.</p>}

      {codes.length > 0 && (
        <div role="status" className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 space-y-3">
          <p>Two-step sign-in is on. Save these backup codes somewhere safe. Each one signs you in once if you lose your phone, and they are not shown again.</p>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2 font-mono">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}

      {state && !state.on && !setup && (
        <form onSubmit={start} className="space-y-4">
          <p className="text-slate-400">Sign in with a code from an authenticator app as well as your password.</p>
          <label className="block">Your password<input name="password" type="password" required autoComplete="current-password" className={field} /></label>
          <button disabled={busy} className="glossy-button w-full disabled:opacity-50">Set up two-step sign-in</button>
        </form>
      )}

      {setup && (
        <form onSubmit={finish} className="space-y-4">
          <p>In your authenticator app, add an account and choose to enter a setup key:</p>
          <p className="font-mono text-base break-words select-all p-4 rounded-xl bg-white/5">{setup.key.match(/.{4}/g).join(' ')}</p>
          <p className="text-slate-400">On your phone already? <a href={setup.link} className="text-blue-400 hover:underline">Open it in your app</a>.</p>
          <label className="block">Code the app shows<input name="code" inputMode="numeric" required maxLength={7} autoComplete="one-time-code" className={field} /></label>
          <button disabled={busy} className="glossy-button w-full disabled:opacity-50">Turn on</button>
        </form>
      )}

      {state?.on && (<>
        <p className="text-slate-400">On. {state.backup_codes_left} of 10 backup codes left.{state.backup_codes_left < 3 && !state.required ? ' Turn it off and on again for new ones.' : ''}</p>
        {!state.required && (
          <form onSubmit={stop} className="space-y-4">
            <label className="block">Your password<input name="password" type="password" required autoComplete="current-password" className={field} /></label>
            <label className="block">Code from your app, or a backup code<input name="code" required maxLength={40} autoComplete="one-time-code" className={field} /></label>
            <button disabled={busy} className="w-full px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10 disabled:opacity-50">Turn off</button>
          </form>
        )}
      </>)}
    </section>
  )
}
