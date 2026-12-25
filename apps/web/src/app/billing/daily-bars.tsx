'use client'

import { useState } from 'react'
import { Card } from '@/components/ui/card'
import { useFormat, useMessages } from '@/lib/i18n'
import { messages } from './messages'

export interface Day {
  date: string
  analyses: number
  findings: number
  cost_usd: number
  submissions: number
  files: number
  upload_mb: number
}

type Field = Exclude<keyof Day, 'date'>

/**
 * One measure, one bar per day, oldest on the left. One series, so one colour
 * and no legend; the day under the pointer (or the keyboard focus) is named
 * above the plot, and the same numbers are in a table underneath.
 */
export function DailyBars({
  title,
  series,
  field,
  prefix = '',
  suffix = '',
  decimals = 0,
}: {
  title: string
  series: Day[]
  field: Field
  prefix?: string
  suffix?: string
  decimals?: number
}) {
  const m = useMessages(messages)
  const fmt = useFormat()
  const [at, setAt] = useState<number | null>(null)
  const values = series.map((day) => Number(day[field]) || 0)
  const max = Math.max(...values, 0)
  const show = (value: number) =>
    `${prefix}${fmt.number(value, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${suffix}`
  const total = values.reduce((sum, value) => sum + value, 0)
  const picked = at != null ? series[at] : null

  return (
    <Card className="p-4">
      <div className="flex items-baseline justify-between gap-3">
        <h4 className="text-sm font-semibold">{title}</h4>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {picked ? `${fmt.date(picked.date)}: ${show(values[at as number])}` : m.totalOf(show(total))}
        </p>
      </div>
      {max === 0 ? (
        <p className="flex h-32 items-center justify-center text-sm text-muted-foreground">{m.nothingInRange}</p>
      ) : (
        <>
          <div className="mt-3 flex items-stretch gap-2">
            <div className="flex h-32 flex-col justify-between text-right text-[0.7rem] text-muted-foreground">
              <span>{show(max)}</span>
              <span>{show(0)}</span>
            </div>
            <div
              className="flex h-32 flex-1 items-end gap-[2px] border-b border-l border-border/60 pl-[2px]"
              onMouseLeave={() => setAt(null)}
            >
              {series.map((day, index) => (
                // The whole column is the target, so a short bar is as easy to point at as a tall one
                <button
                  key={day.date}
                  type="button"
                  className="group flex h-full min-w-0 flex-1 items-end focus:outline-none"
                  aria-label={`${fmt.date(day.date)}: ${show(values[index])}`}
                  onMouseEnter={() => setAt(index)}
                  onFocus={() => setAt(index)}
                  onBlur={() => setAt(null)}
                >
                  <span
                    className={`block w-full rounded-t-[3px] bg-plate transition-opacity group-focus-visible:ring-2 group-focus-visible:ring-ring ${
                      at != null && at !== index ? 'opacity-50' : ''
                    }`}
                    style={{ height: values[index] ? `${Math.max((values[index] / max) * 100, 2)}%` : 0 }}
                  />
                </button>
              ))}
            </div>
          </div>
          <div className="ml-10 mt-1 flex justify-between text-[0.7rem] text-muted-foreground">
            <span>{fmt.date(series[0].date)}</span>
            <span>{fmt.date(series[series.length - 1].date)}</span>
          </div>
        </>
      )}
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted-foreground">{m.asTable}</summary>
        <div className="mt-2 max-h-48 overflow-y-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="text-muted-foreground">
                <th className="py-1 font-medium">{m.day}</th>
                <th className="py-1 text-right font-medium">{title}</th>
              </tr>
            </thead>
            <tbody>
              {series
                .filter((_, index) => values[index] > 0)
                .map((day) => (
                  <tr key={day.date} className="border-t">
                    <td className="py-1">{fmt.date(day.date)}</td>
                    <td className="py-1 text-right">{show(Number(day[field]) || 0)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  )
}
