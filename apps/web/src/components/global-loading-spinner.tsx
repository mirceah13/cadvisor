'use client'

import { useEffect, useState, Suspense } from 'react'
import { usePathname, useSearchParams } from 'next/navigation'
import { BrickLoader } from '@/components/brick-loader'

function GlobalLoadingSpinnerInner() {
  const [isLoading, setIsLoading] = useState(false)
  const pathname = usePathname()
  const searchParams = useSearchParams()

  useEffect(() => {
    setIsLoading(false)
  }, [pathname, searchParams])

  // Listen for custom loading events
  useEffect(() => {
    const handleLoadingStart = () => setIsLoading(true)
    const handleLoadingEnd = () => setIsLoading(false)

    window.addEventListener('loadingStart', handleLoadingStart)
    window.addEventListener('loadingEnd', handleLoadingEnd)

    return () => {
      window.removeEventListener('loadingStart', handleLoadingStart)
      window.removeEventListener('loadingEnd', handleLoadingEnd)
    }
  }, [])

  if (!isLoading) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/85 animate-in fade-in duration-150">
      <BrickLoader size="lg" />
    </div>
  )
}

export function GlobalLoadingSpinner() {
  return (
    <Suspense fallback={null}>
      <GlobalLoadingSpinnerInner />
    </Suspense>
  )
}

// Helper function to trigger loading
export const triggerLoading = () => {
  window.dispatchEvent(new Event('loadingStart'))
  // Auto-hide after 10 seconds as fallback
  setTimeout(() => {
    window.dispatchEvent(new Event('loadingEnd'))
  }, 10000)
}

export const stopLoading = () => {
  window.dispatchEvent(new Event('loadingEnd'))
}
