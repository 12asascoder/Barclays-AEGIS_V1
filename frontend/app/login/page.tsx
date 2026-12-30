'use client'

import React, { useState } from 'react'
import { useAuth } from '@/lib/AuthContext'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { motion } from 'framer-motion'
import { Shield, Lock, User as UserIcon, Loader2, AlertCircle } from 'lucide-react'
import { errorText } from '@/lib/api'
import Scene3D from '@/components/Scene3D'

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [needsCode, setNeedsCode] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const router = useRouter()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      if (await login(username, password, code)) router.push('/dashboard')
      else setNeedsCode(true)
    } catch (err: any) {
      setCode('')
      setError(errorText(err, 'Sign-in failed. Check your username and password.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen relative flex items-center justify-center bg-dark-900 overflow-hidden">
      {/* Dynamic Background */}
      <div className="absolute inset-0 z-0">
        <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-blue-600/10 rounded-full blur-[120px] animate-pulse" />
        <div className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] bg-indigo-600/10 rounded-full blur-[120px] animate-pulse delay-700" />
        <Scene3D kind="shield" dark explode={0.9} className="absolute inset-0 w-full h-full opacity-40" label="" />
      </div>

      <motion.div 
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.5 }}
        className="w-full max-w-md relative z-10 px-6"
      >
        <div className="glass-card p-10 border-white/10 shadow-[0_0_80px_-20px_rgba(59,130,246,0.3)]">
          <div className="text-center mb-10">
            <div className="inline-flex w-16 h-16 items-center justify-center rounded-2xl bg-blue-600 shadow-[0_0_30px_-5px_#3b82f6] mb-6">
              <Shield className="w-8 h-8 text-white" />
            </div>
            <h1 className="text-4xl font-bold font-outfit tracking-tighter">
              AEGIS <span className="premium-gradient-text">Core</span>
            </h1>
            <p className="text-slate-400 mt-2 font-medium">Sign in to your workspace</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">
            {needsCode ? (
              <div className="space-y-2 text-sm">
                <label htmlFor="code" className="block font-semibold">Code from your authenticator app</label>
                <input
                  id="code"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl py-3 px-4 text-lg tracking-widest focus:border-blue-500/50 outline-none"
                  autoComplete="one-time-code"
                  autoFocus
                  required
                  maxLength={40}
                  disabled={loading}
                />
                <p className="text-slate-400">Lost your phone? Enter one of your backup codes, or ask an admin to reset two-step sign-in.</p>
                <button type="button" onClick={() => { setNeedsCode(false); setCode(''); setPassword(''); setError('') }} className="text-blue-400 hover:underline">Use a different account</button>
              </div>
            ) : (<>
            <div className="space-y-2">
              <label className="stat-label flex items-center gap-2">
                <UserIcon className="w-3 h-3" />
                Username
              </label>
              <div className="relative group">
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl py-3 px-4 text-sm focus:border-blue-500/50 outline-none transition-all group-hover:border-white/20"
                  placeholder="Username or email"
                  autoComplete="username"
                  aria-label="Username"
                  required
                  disabled={loading}
                />
              </div>
            </div>

            <div className="space-y-2">
              <label className="stat-label flex items-center gap-2">
                <Lock className="w-3 h-3" />
                Password
              </label>
              <div className="relative group">
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-white/5 border border-white/10 rounded-xl py-3 px-4 text-sm focus:border-blue-500/50 outline-none transition-all group-hover:border-white/20"
                  placeholder="Password"
                  autoComplete="current-password"
                  aria-label="Password"
                  required
                  disabled={loading}
                />
              </div>
            </div>

            </>)}
            <button
              type="submit"
              disabled={loading}
              className="glossy-button w-full flex items-center justify-center gap-3 h-12"
            >
              {loading ? (
                <Loader2 className="w-5 h-5 animate-spin" />
              ) : (
                <>
                  <span className="text-sm font-semibold">Sign in</span>
                </>
              )}
            </button>
          </form>

          {error && (
            <motion.div 
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-6 p-4 rounded-xl bg-red-500/10 border border-red-500/20 flex items-center gap-3 text-red-400"
            >
              <AlertCircle className="w-5 h-5 shrink-0" />
              <p className="text-sm leading-relaxed">{error}</p>
            </motion.div>
          )}
        </div>
        
<p className="mt-8 text-center text-sm text-slate-500"><Link href="/" className="hover:text-white">Back to the product page</Link></p>
      </motion.div>
    </div>
  )
}
