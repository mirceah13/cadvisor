'use client'

import Link from 'next/link'
import type { ReactNode } from 'react'
import { useMessages } from '@/lib/i18n'
import { legal } from '@/app/privacy/messages'

export interface Section {
  title: string
  body: ReactNode[]
}

/** A public page of plain text: the privacy notice and the terms of use. */
export function LegalPage({
  title,
  updated,
  intro,
  sections,
  draft = true,
}: {
  title: string
  updated?: string
  intro: string
  sections: Section[]
  /** The privacy notice and the terms are drafts until a lawyer has read them; the help page is not. */
  draft?: boolean
}) {
  const m = useMessages(legal)
  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-12 sm:px-6">
      <p className="mb-8 text-sm">
        <Link href="/" className="font-semibold underline underline-offset-4">
          CADVisor
        </Link>
      </p>
      <h1 className="font-display text-3xl font-bold tracking-tight">{title}</h1>
      {updated && <p className="mt-2 text-sm text-muted-foreground">{updated}</p>}
      {draft && (
        <p role="note" className="mt-6 rounded-md border bg-card px-4 py-3 text-sm">
          {m.draft}
        </p>
      )}
      <p className="mt-6 text-sm leading-6">{intro}</p>
      {sections.map((section) => (
        <section key={section.title} className="mt-8">
          <h2 className="text-lg font-semibold">{section.title}</h2>
          {section.body.map((part, index) =>
            Array.isArray(part) ? (
              <ul key={index} className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-6">
                {(part as ReactNode[]).map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            ) : (
              <p key={index} className="mt-3 text-sm leading-6">
                {part}
              </p>
            ),
          )}
        </section>
      ))}
      <p className="mt-10 text-sm text-muted-foreground">
        <Link href="/privacy" className="underline underline-offset-2">
          {m.privacyTitle}
        </Link>
        {' · '}
        <Link href="/terms" className="underline underline-offset-2">
          {m.termsTitle}
        </Link>
        {' · '}
        <Link href="/help" className="underline underline-offset-2">
          {m.helpTitle}
        </Link>
        {' · '}
        <Link href="/auth/login" className="underline underline-offset-2">
          {m.signIn}
        </Link>
      </p>
    </main>
  )
}
