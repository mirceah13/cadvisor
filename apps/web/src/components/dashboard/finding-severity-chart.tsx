'use client'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { CheckCircle2 } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { triggerLoading } from '@/components/global-loading-spinner'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './finding-severity-chart.messages'

interface FindingSeverityChartProps {
  critical: number
  high: number
  medium: number
  low: number
}

export function FindingSeverityChart({ critical, high, medium, low }: FindingSeverityChartProps) {
  const router = useRouter()
  const m = useMessages(messages)
  const fmt = useFormat()
  const total = critical + high + medium + low

  if (total === 0) {
    return (
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold">{m.title}</CardTitle>
        </CardHeader>
        <CardContent className="pt-0 text-center py-6">
          <CheckCircle2 className="h-8 w-8 mx-auto mb-2 text-success" />
          <p className="text-sm text-muted-foreground">{m.none}</p>
        </CardContent>
      </Card>
    )
  }

  const pct = (n: number) => (n / total) * 100

  const severities = [
    { label: m.critical, key: 'critical', value: critical, bar: 'bg-destructive',    dot: 'bg-destructive',    text: 'text-destructive ' },
    { label: m.high,     key: 'high',     value: high,     bar: 'bg-plate', dot: 'bg-plate', text: 'text-plate-deep dark:text-plate ' },
    { label: m.medium,   key: 'medium',   value: medium,   bar: 'bg-chart-5',  dot: 'bg-chart-5',  text: 'text-warning ' },
    { label: m.low,      key: 'low',      value: low,      bar: 'bg-tan-deep',  dot: 'bg-tan-deep',  text: 'text-muted-foreground ' },
  ]

  const navigate = (severity: string) => {
    triggerLoading()
    router.push(`/submissions?severity=${severity}`)
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-semibold">{m.title}</CardTitle>
      </CardHeader>
      <CardContent className="pt-0 space-y-4">
        {/* Segmented bar — clicking a segment navigates to filtered view */}
        <div className="flex h-5 w-full gap-[2px]">
          {severities.map(({ label, key, value, bar }) =>
            value > 0 ? (
              <button
                key={key}
                className={`${bar} h-full min-w-[6px] cursor-pointer rounded-[2px] border border-brown/30 shadow-[inset_0_1px_0_0_hsl(0_0%_100%/0.35),inset_0_-2px_0_0_hsl(20_60%_12%/0.2)] transition-transform duration-100 hover:-translate-y-0.5 active:translate-y-0`}
                style={{ width: `${pct(value)}%` }}
                title={m.segmentTitle(label, value)}
                onClick={() => navigate(key)}
              />
            ) : null
          )}
        </div>

        {/* Legend rows — each row is clickable */}
        <div className="space-y-1">
          {severities.map(({ label, key, value, dot, text }) => (
            <button
              key={key}
              className="w-full flex items-center justify-between rounded-[4px] px-1.5 py-1 hover:bg-accent transition-colors disabled:pointer-events-none"
              onClick={() => navigate(key)}
              disabled={value === 0}
            >
              <div className="flex items-center gap-2">
                <div className={`h-2 w-2 rounded-full ${dot}`} />
                <span className="text-sm text-muted-foreground">{label}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`text-sm font-semibold ${text}`}>{value}</span>
                <span className="text-xs text-muted-foreground w-10 text-right">{fmt.number(pct(value), { maximumFractionDigits: 0 })}%</span>
              </div>
            </button>
          ))}
        </div>

        <div className="pt-2 border-t flex items-center justify-between">
          <span className="text-xs text-muted-foreground">{m.total}</span>
          <span className="text-sm font-semibold">{fmt.number(total)}</span>
        </div>
      </CardContent>
    </Card>
  )
}
