'use client'

import { useEffect, useState, useRef, useCallback, useMemo } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { Badge } from '@/components/ui/badge'
import { apiClient } from '@/lib/api-client'
import { useAuth } from '@/hooks/use-auth'
import { Clock, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react'
import { useMessages } from '@/lib/i18n'
import { common, label } from '@/lib/i18n/common'
import { messages } from './analysis-progress.messages'

interface AnalysisProgressProps {
  runId: string
  onComplete?: () => void
  onError?: () => void
}

interface ProgressData {
  status: string
  progress: number
  current_step?: string
  checks_completed: number
  total_checks: number
}

export function AnalysisProgress({ runId, onComplete, onError }: AnalysisProgressProps) {
  const { accessToken } = useAuth()
  const m = useMessages(messages)
  const c = useMessages(common)
  const [progressData, setProgressData] = useState<ProgressData | null>(null)
  const [error, setError] = useState<'failed' | 'fetch' | null>(null)
  const intervalRef = useRef<NodeJS.Timeout | null>(null)
  const isPollingRef = useRef(true)
  const onCompleteRef = useRef(onComplete)
  const onErrorRef = useRef(onError)

  // Update refs when callbacks change without triggering re-render
  useEffect(() => {
    onCompleteRef.current = onComplete
    onErrorRef.current = onError
  }, [onComplete, onError])

  useEffect(() => {
    const fetchProgress = async () => {
      if (!accessToken) return

      try {
        const response: any = await apiClient.get(
          `/analysis/runs/${runId}/progress`,
          { headers: { Authorization: `Bearer ${accessToken}` } }
        )
        
        const data = response.data || response
        
        // Only update state if data has actually changed
        setProgressData((prev) => {
          if (!prev) return data
          
          const hasChanged = 
            prev.status !== data.status || 
            prev.progress !== data.progress || 
            prev.current_step !== data.current_step ||
            prev.checks_completed !== data.checks_completed ||
            prev.total_checks !== data.total_checks
          
          return hasChanged ? data : prev
        })

        // Stop polling if analysis is complete or failed
        if (data.status === 'completed') {
          isPollingRef.current = false
          if (intervalRef.current) {
            clearInterval(intervalRef.current)
            intervalRef.current = null
          }
          onCompleteRef.current?.()
        } else if (data.status === 'failed') {
          isPollingRef.current = false
          if (intervalRef.current) {
            clearInterval(intervalRef.current)
            intervalRef.current = null
          }
          setError('failed')
          onErrorRef.current?.()
        }
      } catch (err) {
        console.error('Failed to fetch progress:', err)
        setError('fetch')
        isPollingRef.current = false
        if (intervalRef.current) {
          clearInterval(intervalRef.current)
          intervalRef.current = null
        }
      }
    }

    // Initial fetch
    fetchProgress()

    // Set up polling interval
    intervalRef.current = setInterval(() => {
      if (isPollingRef.current) {
        fetchProgress()
      }
    }, 2000)

    return () => {
      isPollingRef.current = false
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
    }
  }, [runId, accessToken])

  if (error) {
    return (
      <Card className="border-destructive/40 bg-destructive/10">
        <CardContent className="pt-6">
          <div className="flex items-center gap-2 text-destructive">
            <AlertCircle className="h-5 w-5" />
            <span className="font-medium">{m.errors[error]}</span>
          </div>
        </CardContent>
      </Card>
    )
  }

  if (!progressData) {
    return (
      <Card>
        <CardContent className="pt-6">
          <div className="flex items-center gap-2 text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin" />
            <span>{m.loading}</span>
          </div>
        </CardContent>
      </Card>
    )
  }

  const currentStepName = progressData.current_step 
    ? m.checks[progressData.current_step] || progressData.current_step
    : m.initializing

  return (
    <Card className="on-plate bg-secondary text-secondary-foreground [--lip-color:var(--tan-deep)]">
      <CardHeader className="pb-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg font-semibold text-foreground">{m.title}</CardTitle>
          <Badge variant={progressData.status === 'running' ? 'default' : 'secondary'} className="font-medium">
            {progressData.status === 'running' ? (
              <>
                <Clock className="h-3 w-3 mr-1 animate-pulse" />
                {m.running}
              </>
            ) : progressData.status === 'completed' ? (
              <>
                <CheckCircle2 className="h-3 w-3 mr-1" />
                {m.complete}
              </>
            ) : (
              label(c.status, progressData.status)
            )}
          </Badge>
        </div>
        <CardDescription className="text-foreground font-medium mt-2">
          {progressData.status === 'running' ? (
            m.runningDescription(progressData.checks_completed, progressData.total_checks)
          ) : progressData.status === 'completed' ? (
            m.completedDescription
          ) : (
            m.statusDescription(label(c.status, progressData.status))
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-3">
          <div className="flex items-center justify-between text-sm">
            <span className="text-foreground font-medium">
              {progressData.status === 'running' ? m.currentCheck : m.status}
            </span>
            <span className="font-semibold text-foreground">{currentStepName}</span>
          </div>
          
          <div className="space-y-2">
            <Progress value={progressData.progress} className="h-3" />
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{m.progress}</span>
              <span className="font-display text-lg font-bold tabular text-foreground">{progressData.progress}%</span>
            </div>
          </div>
        </div>

        {progressData.status === 'running' && (
          <div className="flex items-center gap-2 text-sm rounded-md border border-tan-deep bg-card/70 p-3">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            <span className="text-foreground font-medium">{m.analyzing}</span>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
