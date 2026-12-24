'use client'

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { DEFAULT_LANG, LANG_COOKIE, formatter, pick, type Bundle, type Formatter, type Lang } from './core'

export * from './core'

interface LanguageState {
  lang: Lang
  setLang: (lang: Lang) => void
}

// Without a provider (a component rendered alone in a test) the language is English
const LanguageContext = createContext<LanguageState>({ lang: DEFAULT_LANG, setLang: () => {} })

export function LanguageProvider({ initial, children }: { initial: Lang; children: ReactNode }) {
  const [lang, setState] = useState<Lang>(initial)
  const router = useRouter()

  const setLang = useCallback((next: Lang) => {
    setState(next)
    document.cookie = `${LANG_COOKIE}=${next}; path=/; max-age=31536000; samesite=lax`
    document.documentElement.lang = next
    router.refresh() // server-rendered text follows the cookie
  }, [router])

  const state = useMemo(() => ({ lang, setLang }), [lang, setLang])
  return <LanguageContext.Provider value={state}>{children}</LanguageContext.Provider>
}

/** The current language and how to change it. */
export function useLang(): LanguageState {
  return useContext(LanguageContext)
}

/** The text of one area in the current language: `const m = useMessages(messages)`. */
export function useMessages<T>(bundle: Bundle<T>): T {
  return pick(bundle, useContext(LanguageContext).lang)
}

/** Dates, numbers and sizes in the current language. */
export function useFormat(): Formatter {
  const { lang } = useContext(LanguageContext)
  return useMemo(() => formatter(lang), [lang])
}
