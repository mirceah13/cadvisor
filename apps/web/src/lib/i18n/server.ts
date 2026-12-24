import { cookies, headers } from 'next/headers'
import { detectLang, formatter, isLang, LANG_COOKIE, pick, type Bundle, type Formatter, type Lang } from './core'

/**
 * The language for a server-rendered page: the visitor's choice if they made
 * one, otherwise what their browser asks for.
 */
export function getLang(): Lang {
  const chosen = cookies().get(LANG_COOKIE)?.value
  return isLang(chosen) ? chosen : detectLang(headers().get('accept-language'))
}

export function getMessages<T>(bundle: Bundle<T>): T {
  return pick(bundle, getLang())
}

export function getFormat(): Formatter {
  return formatter(getLang())
}
