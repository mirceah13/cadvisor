import { cookies, headers } from 'next/headers'
import { detectLang, formatter, isLang, LANG_COOKIE, pick, type Bundle, type Formatter, type Lang } from './core'

/**
 * The language for a server-rendered page: the visitor's choice if they made
 * one, otherwise what their browser asks for.
 */
export async function getLang(): Promise<Lang> {
  const chosen = (await cookies()).get(LANG_COOKIE)?.value
  return isLang(chosen) ? chosen : detectLang((await headers()).get('accept-language'))
}

export async function getMessages<T>(bundle: Bundle<T>): Promise<T> {
  return pick(bundle, await getLang())
}

export async function getFormat(): Promise<Formatter> {
  return formatter(await getLang())
}
