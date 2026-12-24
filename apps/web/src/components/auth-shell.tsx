import { ReactNode } from 'react'
import { LoadingLink } from '@/components/loading-link'
import { Logo } from '@/components/logo'
import { cn } from '@/lib/utils'
import { HeroScene } from '@/components/landing/brick-scene'
import { LanguageSwitcher } from '@/components/language-switcher'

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
    <div className="mx-auto grid min-h-screen w-full max-w-6xl items-center gap-6 px-4 py-12 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:px-8">
      {/* wide screens only: the scene is decoration, the form is the page */}
      <section className="hidden lg:block">
        <HeroScene />
      </section>
      <div className="flex flex-col items-center">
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
        <LanguageSwitcher className="mt-6" />
      </div>
    </div>
  )
}
