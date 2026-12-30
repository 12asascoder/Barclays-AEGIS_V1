'use client'

import { FormEvent, useCallback, useEffect, useState } from 'react'
import ProtectedRoute from '@/components/ProtectedRoute'
import { adminAPI, authAPI, errorText } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'

const field = 'mt-1 w-full bg-white/5 border border-white/10 rounded-xl py-2.5 px-4 text-sm focus:border-blue-500/50 outline-none'

export default function AdminPage() {
  const { user } = useAuth()
  const [users, setUsers] = useState<any[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [resetting, setResetting] = useState<any>(null)

  const load = useCallback(() => adminAPI.listUsers().then((r) => setUsers(r.data)).catch((e) => setError(errorText(e, 'Users could not be loaded.'))), [])
  useEffect(() => { load() }, [load])

  const run = async (action: () => Promise<unknown>, done: string) => {
    setError('')
    setNotice('')
    try {
      await action()
      setNotice(done)
      await load()
      return true
    } catch (e) {
      setError(errorText(e, 'That change could not be saved.'))
      return false
    }
  }

  const add = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const data = Object.fromEntries(new FormData(form))
    if (await run(() => authAPI.register(data), `Account created for ${data.username}`)) form.reset()
  }

  const reset = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const password = String(new FormData(e.currentTarget).get('password'))
    if (await run(() => adminAPI.resetPassword(resetting.id, password), `New password set for ${resetting.username}, who is now signed out`)) setResetting(null)
  }

  return (
    <ProtectedRoute>
      <div className="max-w-6xl mx-auto space-y-8 animate-fade-in">
        <div>
          <h1 className="text-3xl font-bold font-outfit">Users</h1>
          <p className="text-slate-400 mt-1">Accounts are created here; there is no public sign-up. Deactivating someone ends their session at once.</p>
        </div>
        {error && <p role="alert" className="p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">{error}</p>}
        {notice && <p role="status" className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-sm text-emerald-300">{notice}</p>}

        {resetting && (
          <form onSubmit={reset} className="rounded-2xl border border-blue-500/30 bg-blue-500/5 p-6 flex flex-wrap items-end gap-4 text-sm">
            <label className="block flex-1 min-w-60">New password for {resetting.username} (8 or more characters)<input name="password" type="password" required minLength={8} maxLength={72} autoFocus autoComplete="new-password" className={field} /></label>
            <button className="glossy-button">Set password</button>
            <button type="button" onClick={() => setResetting(null)} className="px-5 py-2.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10">Cancel</button>
          </form>
        )}

        <div className="grid gap-8 lg:grid-cols-[1fr_20rem] items-start">
          <div className="rounded-2xl border border-white/10 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-white/5 text-slate-400"><tr><th className="px-6 py-3 font-medium">Name</th><th className="px-6 py-3 font-medium">Role</th><th className="px-6 py-3 font-medium">Status</th><th className="px-6 py-3"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody className="divide-y divide-white/5">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="px-6 py-4"><div className="font-semibold">{u.full_name || u.username}</div><div className="text-slate-500">{u.email}</div></td>
                    <td className="px-6 py-4 capitalize">{u.role}</td>
                    <td className={`px-6 py-4 ${u.is_active ? 'text-emerald-400' : 'text-slate-500'}`}>{u.is_active ? 'Active' : 'Deactivated'}{u.two_step_on && <div className="text-slate-400">Two-step on</div>}</td>
                    <td className="px-6 py-4 text-right">
                      {u.id !== user?.id && u.username !== 'aegis-pipeline' && (<div className="flex justify-end gap-2">
                        <button onClick={() => { setResetting(u); setError(''); setNotice('') }} className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 hover:bg-white/10">Reset password</button>
                        {u.two_step_on && <button onClick={() => run(() => adminAPI.resetTwoStep(u.id), `Two-step sign-in turned off for ${u.username}, who can now sign in with their password alone`)} className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 hover:bg-white/10">Reset two-step</button>}
                        <button onClick={() => run(() => adminAPI.setActive(u.id, !u.is_active), `${u.username} ${u.is_active ? 'deactivated' : 'activated'}`)} className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 hover:bg-white/10">
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </div>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <form onSubmit={add} className="rounded-2xl border border-white/10 p-6 space-y-4 text-sm">
            <h2 className="text-lg font-bold font-outfit">Add a user</h2>
            <label className="block">Full name<input name="full_name" required className={field} /></label>
            <label className="block">Username<input name="username" required minLength={3} autoComplete="off" className={field} /></label>
            <label className="block">Email<input name="email" type="email" required autoComplete="off" className={field} /></label>
            <label className="block">Password (8 or more characters)<input name="password" type="password" required minLength={8} maxLength={72} autoComplete="new-password" className={field} /></label>
            <label className="block">Role
              <select name="role" className={`${field} bg-dark-800`}><option value="analyst">Analyst</option><option value="auditor">Auditor</option><option value="admin">Admin</option></select>
            </label>
            <button className="glossy-button w-full">Create account</button>
          </form>
        </div>
      </div>
    </ProtectedRoute>
  )
}
