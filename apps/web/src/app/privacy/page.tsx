'use client'

import { LegalPage } from '@/components/legal-page'
import { useMessages } from '@/lib/i18n'
import { legal } from './messages'

export default function PrivacyPage() {
  const m = useMessages(legal)
  return <LegalPage title={m.privacyTitle} updated={m.updated} intro={m.privacyIntro} sections={m.privacy} />
}
