import { ReactNode } from 'react'
import { LoadingLink } from '@/components/loading-link'
import { Logo } from '@/components/logo'
import { cn } from '@/lib/utils'

/**
 * Frame for the signed-out pages: one ivory piece with studs, seated on the
 * orange plate, on the baseplate background.
 */
export function AuthShell({
  children,
  className,
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4 py-12 sm:px-6 lg:px-8">
      <LoadingLink href="/" className="mb-10 rounded-[4px]">
        <Logo width={38} height={38} showText={true} />
      </LoadingLink>
      <div
        className={cn(
          'brick on-plate studs relative w-full max-w-md animate-snap space-y-8 rounded-lg bg-card p-6 text-card-foreground [--stud-color:var(--tan-deep)] [--stud-count:4] [--stud-inset:24px] sm:p-8',
          className
        )}
      >
        {children}
      </div>
    </div>
  )
}
