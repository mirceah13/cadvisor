'use client'

import { useEffect, useState, useCallback } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { RefreshCw } from 'lucide-react'
import { dashboardApi, HealthResponse, ServiceHealth } from '@/lib/api-client'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './system-status.messages'

const POLL_INTERVAL_MS = 30_000

function statusColor(status: ServiceHealth['status']) {
  switch (status) {
    case 'healthy': return 'bg-success'
    case 'degraded': return 'bg-chart-5'
    case 'unavailable': return 'bg-destructive'
  }
}

function statusTextColor(status: ServiceHealth['status']) {
  switch (status) {
    case 'healthy': return 'text-success '
    case 'degraded': return 'text-warning '
    case 'unavailable': return 'text-destructive'
  }
}

export function SystemStatus() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)
  const m = useMessages(messages)
  const fmt = useFormat()

  const fetch = useCallback(async () => {
    try {
      const data = await dashboardApi.getHealth()
      setHealth(data)
      setCheckedAt(new Date())
    } catch {
      // Keep last known state on error; don't flash nulls
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetch()
    const id = setInterval(fetch, POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [fetch])

  // Placeholder services while loading (matches expected list)
  const services: ServiceHealth[] = health?.services ?? [
    { name: 'API Service', status: 'healthy' },
    { name: 'Database', status: 'healthy' },
    { name: 'AI Analysis', status: 'healthy' },
    { name: 'File Storage', status: 'healthy' },
  ]

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-semibold">{m.title}</CardTitle>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 w-6 p-0 text-muted-foreground"
            onClick={fetch}
            disabled={loading}
          >
            <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-2 pt-0">
        {services.map((svc) => (
          <div key={svc.name} className="flex items-center justify-between py-1" title={svc.message ?? undefined}>
            <div className="flex items-center gap-2">
              <div className={`h-1.5 w-1.5 rounded-full shrink-0 ${loading ? 'bg-muted animate-pulse' : statusColor(svc.status)}`} />
              <span className="text-sm text-muted-foreground">{m.serviceNames[svc.name] ?? svc.name}</span>
            </div>
            <div className="flex items-center gap-2">
              {svc.latency_ms != null && !loading && (
                <span className="text-xs text-muted-foreground/60">{svc.latency_ms}ms</span>
              )}
              <span className={`text-xs font-medium ${loading ? 'text-muted-foreground' : statusTextColor(svc.status)}`}>
                {loading ? '…' : m.status[svc.status]}
              </span>
            </div>
          </div>
        ))}
        {checkedAt && (
          <p className="text-xs text-muted-foreground/50 pt-1">
            {m.checked(fmt.ago(checkedAt))}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
