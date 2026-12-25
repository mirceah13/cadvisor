'use client'

import { useSession, signOut as nextAuthSignOut } from 'next-auth/react'
import { useRouter } from 'next/navigation'

export function useAuth() {
  const { data: session, status } = useSession()
  const router = useRouter()

  const isLoading = status === 'loading'
  const isAuthenticated = status === 'authenticated'
  const user = session?.user

  const signOut = async () => {
    // End the sign-in on the server too, so it leaves the list of sessions and its tokens stop
    const token = session?.user?.accessToken
    if (token) {
      const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
      await fetch(`${api}/api/v1/auth/logout`, { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(
        () => undefined,
      )
    }
    await nextAuthSignOut({ redirect: false })
    router.push('/auth/login')
  }

  return {
    user,
    isLoading,
    isAuthenticated,
    signOut,
    accessToken: user?.accessToken,
    organizationId: user?.organizationId,
    role: user?.role
  }
}
