'use client'
import { useAuth } from '@/lib/AuthContext'
import { usePathname, useRouter } from 'next/navigation'
import { useEffect, ReactNode } from 'react'
import { canOpen } from './Sidebar'

interface ProtectedRouteProps {
  readonly children: ReactNode
}

export default function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated, ready, user } = useAuth()
  const router = useRouter()
  const allowed = canOpen(usePathname(), user?.role)

  useEffect(() => {
    if (ready && !isAuthenticated) {
      router.push('/login')
    } else if (ready && !allowed) {
      router.replace('/dashboard')
    }
  }, [isAuthenticated, allowed, ready, router])

  if (!isAuthenticated || !allowed) {
    return <div>Loading...</div>
  }

  return <>{children}</>
}
