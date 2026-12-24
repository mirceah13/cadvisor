/**
 * Languages of the interface. No React here, so server components, client
 * components and plain functions (and their tests) can all use it.
 *
 * Text lives next to the screen that shows it, as one bundle per area:
 *
 *   export const messages = defineMessages({
 *     en: { title: 'Projects', files: (n: number) => plural(n, 'file', 'files') },
 *     ro: { title: 'Proiecte', files: (n: number) => pluralRo(n, 'fișier', 'fișiere') },
 *   })
 *
 * Both languages have the same shape: a key missing from one does not compile.
 */
export type Lang = 'en' | 'ro'

export const LANGS: readonly Lang[] = ['en', 'ro']
export const DEFAULT_LANG: Lang = 'en'
export const LANG_COOKIE = 'cadvisor_lang'
export const LANG_NAMES: Record<Lang, string> = { en: 'English', ro: 'Română' }

/** BCP 47 tags for dates and numbers: day before month in both. */
export const LOCALES: Record<Lang, string> = { en: 'en-GB', ro: 'ro-RO' }

export function isLang(value: unknown): value is Lang {
  return value === 'en' || value === 'ro'
}

/** The first language of an Accept-Language header that we have, else English. */
export function detectLang(acceptLanguage: string | null | undefined): Lang {
  for (const part of (acceptLanguage ?? '').split(',')) {
    const tag = part.split(';')[0].trim().toLowerCase().slice(0, 2)
    if (isLang(tag)) return tag
  }
  return DEFAULT_LANG
}

export type Bundle<T> = Record<Lang, T>

export function defineMessages<T>(bundle: { en: T; ro: T }): Bundle<T> {
  return bundle
}

export function pick<T>(bundle: Bundle<T>, lang: Lang): T {
  return bundle[lang] ?? bundle[DEFAULT_LANG]
}

/** "1 file", "3 files" */
export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

/**
 * Romanian counts: "1 fișier", "2 fișiere", "20 de fișiere", "101 fișiere".
 * From 20 up, unless the last two digits are 01 to 19, the noun takes "de".
 */
export function pluralRo(n: number, one: string, many: string): string {
  if (n === 1) return `${n} ${one}`
  const tail = Math.abs(n) % 100
  if (n === 0 || (tail >= 1 && tail <= 19)) return `${n} ${many}`
  return `${n} de ${many}`
}

type DateInput = string | number | Date | null | undefined

function asDate(value: DateInput): Date | null {
  if (value === null || value === undefined || value === '') return null
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export interface Formatter {
  /** 24 Dec 2026 / 24 dec. 2026 */
  date(value: DateInput): string
  /** 24 Dec 2026, 14:05 */
  dateTime(value: DateInput): string
  /** 14:05 */
  time(value: DateInput): string
  /** 1,234.5 / 1.234,5 */
  number(value: number, options?: Intl.NumberFormatOptions): string
  /** 3 hours ago / acum 3 ore */
  ago(value: DateInput): string
  /** 8.0 MB */
  bytes(value: number | null | undefined): string
}

export function formatter(lang: Lang): Formatter {
  const locale = LOCALES[lang]
  const number = (value: number, options?: Intl.NumberFormatOptions) =>
    new Intl.NumberFormat(locale, options).format(value)
  return {
    date: (value) => {
      const d = asDate(value)
      return d ? d.toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' }) : '—'
    },
    dateTime: (value) => {
      const d = asDate(value)
      return d
        ? d.toLocaleString(locale, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
        : '—'
    },
    time: (value) => {
      const d = asDate(value)
      return d ? d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }) : '—'
    },
    number,
    ago: (value) => {
      const d = asDate(value)
      if (!d) return '—'
      const seconds = Math.round((d.getTime() - Date.now()) / 1000)
      const relative = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
      const steps: [Intl.RelativeTimeFormatUnit, number][] = [
        ['year', 31536000], ['month', 2592000], ['day', 86400], ['hour', 3600], ['minute', 60],
      ]
      for (const [unit, size] of steps) {
        if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit)
      }
      return lang === 'ro' ? 'chiar acum' : 'just now'
    },
    bytes: (value) => {
      if (value === null || value === undefined) return '—'
      const units = ['B', 'KB', 'MB', 'GB']
      let size = value
      let unit = 0
      while (size >= 1024 && unit < units.length - 1) {
        size /= 1024
        unit += 1
      }
      return `${number(size, { maximumFractionDigits: unit === 0 ? 0 : 1 })} ${units[unit]}`
    },
  }
}
