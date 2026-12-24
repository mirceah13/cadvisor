'use client'

import { cn } from '@/lib/utils'
import { useMessages } from '@/lib/i18n'
import { messages } from './brick-loader.messages'
import { LoaderScene } from '@/components/landing/brick-scene'

/**
 * Three pieces dropping into a stack, in 3D. Used wherever the old design
 * spun a circle. `size` scales the whole stack.
 */
export function BrickLoader({
  className,
  size = 'md',
  label,
}: {
  className?: string
  size?: 'sm' | 'md' | 'lg'
  label?: string
}) {
  const m = useMessages(messages)
  const text = label ?? m.loading
  return (
    <div role="status" aria-label={text} className={cn('inline-flex flex-col items-center', className)}>
      <LoaderScene size={size} />
      <span className="sr-only">{text}</span>
    </div>
  )
}
