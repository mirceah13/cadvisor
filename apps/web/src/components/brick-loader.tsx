import { cn } from '@/lib/utils'
import { LoaderScene } from '@/components/landing/brick-scene'

/**
 * Three pieces dropping into a stack, in 3D. Used wherever the old design
 * spun a circle. `size` scales the whole stack.
 */
export function BrickLoader({
  className,
  size = 'md',
  label = 'Loading',
}: {
  className?: string
  size?: 'sm' | 'md' | 'lg'
  label?: string
}) {
  return (
    <div role="status" aria-label={label} className={cn('inline-flex flex-col items-center', className)}>
      <LoaderScene size={size} />
      <span className="sr-only">{label}</span>
    </div>
  )
}
