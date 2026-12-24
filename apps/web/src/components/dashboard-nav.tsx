'use client'

import { useEffect, useRef } from 'react'
import { LoadingLink } from '@/components/loading-link'
import { Logo } from '@/components/logo'
import { usePathname } from 'next/navigation'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { ThemeToggle } from '@/components/theme-toggle'
import { useAuth } from '@/hooks/use-auth'
import { LanguageSwitcher } from '@/components/language-switcher'
import { useMessages } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'
import {
  LogOut,
  User,
} from 'lucide-react'

const navigation = [
  { key: 'dashboard', href: '/dashboard' },
  { key: 'projects', href: '/projects' },
  { key: 'submissions', href: '/submissions' },
  { key: 'knowledgeBase', href: '/knowledge-base' },
  { key: 'rules', href: '/rules' },
  { key: 'reports', href: '/reports' },
  { key: 'team', href: '/settings/team' },
  { key: 'billing', href: '/billing' },
] as const

export function DashboardNav() {
  const pathname = usePathname()
  const { user, signOut } = useAuth()
  const courseRef = useRef<HTMLElement>(null)
  const m = useMessages(common).nav

  // Keep the current page's brick in view in the scrollable course below lg
  useEffect(() => {
    const course = courseRef.current
    const active = course?.querySelector<HTMLElement>('[aria-current="page"]')
    if (!course || !active) return
    const offset =
      active.getBoundingClientRect().left - course.getBoundingClientRect().left
    course.scrollLeft += offset - (course.clientWidth - active.offsetWidth) / 2
  }, [pathname])

  const links = navigation.map((item) => {
    // The activity page hangs off Team: it has no brick of its own on the bar
    const isActive =
      pathname === item.href || pathname.startsWith(item.href + '/') ||
      (item.href === '/settings/team' && pathname.startsWith('/settings/activity'))
    return (
      <LoadingLink
        key={item.key}
        href={item.href}
        aria-current={isActive ? 'page' : undefined}
        className={cn(
          'relative shrink-0 whitespace-nowrap rounded-[4px] border px-3 py-1 text-sm font-semibold transition-[transform,background-color,box-shadow] duration-100 focus-visible:outline-plate-foreground',
          isActive
            ? // the current page is a tan brick seated on the orange plate
              'studs -translate-y-[2px] border-plate-foreground/70 bg-tan text-plate-foreground shadow-[inset_0_1px_0_0_hsl(0_0%_100%/0.55),0_3px_0_0_hsl(var(--plate-foreground)/0.75)] [--stud-color:var(--plate-foreground)/0.75] [--stud-count:1] [--stud-inset:calc(50%-7px)]'
            : 'border-transparent text-plate-foreground/85 hover:border-plate-foreground/30 hover:bg-plate-foreground/10 hover:text-plate-foreground active:translate-y-px'
        )}
      >
        {m[item.key]}
      </LoadingLink>
    )
  })

  const plateButton =
    'text-plate-foreground hover:border-plate-foreground/30 hover:bg-plate-foreground/10 hover:text-plate-foreground focus-visible:outline-plate-foreground'

  return (
    <header className="sticky top-0 z-40 border-b border-plate-foreground/60 bg-plate shadow-[inset_0_1px_0_0_hsl(0_0%_100%/0.35),0_4px_0_0_hsl(var(--plate-deep))]">
      <div className="container flex h-14 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <LoadingLink href="/dashboard" className="flex shrink-0 items-center rounded-[4px] focus-visible:outline-plate-foreground lg:mr-4">
          <Logo width={30} height={30} showText={true} tone="plate" />
        </LoadingLink>
        <nav aria-label={m.main} className="hidden flex-1 items-center gap-1 lg:flex">
          {links}
        </nav>
        <div className="ml-auto flex items-center gap-0.5">
          <LanguageSwitcher tone="plate" className="mr-1" />
          <ThemeToggle className={plateButton} />
          <Button variant="ghost" size="sm" asChild className={cn('max-w-[11rem] gap-2 text-sm', plateButton)}>
            <LoadingLink href="/profile">
              <User className="h-4 w-4" />
              <span className="hidden truncate sm:inline">{user?.name || user?.email}</span>
              <span className="sr-only sm:hidden">{m.profile}</span>
            </LoadingLink>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => signOut()} className={cn('gap-2 text-sm', plateButton)}>
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">{m.signOut}</span>
            <span className="sr-only sm:hidden">{m.signOut}</span>
          </Button>
        </div>
      </div>
      {/* Below lg the links move to their own scrollable course */}
      <nav
        ref={courseRef}
        aria-label={m.main}
        className="no-scrollbar flex items-center gap-1 overflow-x-auto border-t border-plate-foreground/25 bg-plate-deep/25 px-4 pb-1.5 pt-2.5 sm:px-6 lg:hidden"
      >
        {links}
      </nav>
    </header>
  )
}
