'use client'

import { useSession } from 'next-auth/react'
import { cn } from '@/lib/utils'
import { LANGS, LANG_NAMES, useLang, useMessages, type Lang } from '@/lib/i18n'
import { common } from '@/lib/i18n/common'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

/**
 * RO | EN. The choice is kept in a cookie, and for a signed-in person also on
 * their account, so emails arrive in the same language.
 */
export function LanguageSwitcher({ className, tone = 'default' }: { className?: string; tone?: 'default' | 'plate' }) {
  const { lang, setLang } = useLang()
  const m = useMessages(common)
  const { data: session } = useSession()

  const choose = (next: Lang) => {
    if (next === lang) return
    setLang(next)
    const token = session?.user?.accessToken
    if (token) {
      // Best effort: the interface has already changed
      fetch(`${API_URL}/api/v1/auth/me/language`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ language: next }),
      }).catch(() => {})
    }
  }

  return (
    <div role="group" aria-label={m.language.label} className={cn('flex items-center text-xs font-semibold', className)}>
      {LANGS.map((code, i) => (
        <span key={code} className="flex items-center">
          {i > 0 && <span aria-hidden className="opacity-40">|</span>}
          <button
            type="button"
            lang={code}
            title={LANG_NAMES[code]}
            aria-pressed={code === lang}
            onClick={() => choose(code)}
            className={cn(
              'rounded-[4px] px-1.5 py-1 uppercase transition-opacity',
              tone === 'plate' ? 'text-plate-foreground focus-visible:outline-plate-foreground' : 'text-foreground',
              code === lang ? 'opacity-100 underline underline-offset-4' : 'opacity-55 hover:opacity-100'
            )}
          >
            {code}
            <span className="sr-only"> ({LANG_NAMES[code]})</span>
          </button>
        </span>
      ))}
    </div>
  )
}
