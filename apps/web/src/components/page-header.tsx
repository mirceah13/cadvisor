import { ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { MiniScene } from '@/components/landing/brick-scene'

interface PageHeaderProps {
  title: string
  description?: string
  actions?: ReactNode
  className?: string
}

export function PageHeader({ title, description, actions, className }: PageHeaderProps) {
  return (
    <div className={cn('animate-snap', className)}>
      <div className="flex flex-col gap-4 pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex min-w-0 items-end gap-3">
          <div className="hidden sm:block">
            <MiniScene seed={title} />
          </div>
          <div className="min-w-0 space-y-1">
            <h1 className="font-display text-[1.75rem] font-bold leading-tight tracking-tight text-foreground sm:text-3xl">
              {title}
            </h1>
            {description && (
              <p className="text-sm text-muted-foreground">{description}</p>
            )}
          </div>
        </div>
        {actions && (
          <div className="flex flex-wrap items-center gap-2 sm:shrink-0 sm:justify-end">{actions}</div>
        )}
      </div>
      {/* A course of bricks instead of a hairline rule */}
      <div className="course" aria-hidden="true">
        <i className="w-14 bg-plate" />
        <i className="w-8 bg-primary" />
        <i className="w-5 bg-tan-deep" />
        <i className="flex-1 bg-border" />
      </div>
    </div>
  )
}
