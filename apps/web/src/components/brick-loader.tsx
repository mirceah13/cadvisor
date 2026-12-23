import { cn } from '@/lib/utils'

/**
 * Three pieces dropping into a stack. Used wherever the old design span a
 * circle. `size` scales the whole stack.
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
  const scale = size === 'sm' ? 'scale-50' : size === 'lg' ? 'scale-125' : ''
  return (
    <div role="status" aria-label={label} className={cn('inline-flex flex-col items-center', className)}>
      <div className={cn('relative flex h-[52px] w-16 flex-col-reverse items-center', scale)}>
        {/* plate */}
        <span className="block h-2 w-16 rounded-[2px] border border-plate-deep bg-plate" />
        {/* bottom brick, two studs */}
        <span
          className="studs animate-stack relative block h-4 w-14 rounded-[2px] border border-tan-deep bg-tan [--stud-color:var(--tan-deep)] [--stud-count:2] [--stud-inset:7px]"
          style={{ animationDelay: '0ms' }}
        />
        {/* top brick, one stud */}
        <span
          className="studs animate-stack relative mr-5 block h-4 w-8 rounded-[2px] border border-primary-lip bg-primary [--stud-color:var(--primary-lip)] [--stud-count:1] [--stud-inset:8px]"
          style={{ animationDelay: '180ms' }}
        />
      </div>
      <span className="sr-only">{label}</span>
    </div>
  )
}
