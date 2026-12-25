'use client'

import { LegalPage } from '@/components/legal-page'
import { useMessages } from '@/lib/i18n'
import { legal } from '@/app/privacy/messages'

export default function TermsPage() {
  const m = useMessages(legal)
  return <LegalPage title={m.termsTitle} updated={m.updated} intro={m.termsIntro} sections={m.terms} />
}
