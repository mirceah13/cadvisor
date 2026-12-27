'use client'

import { LegalPage } from '@/components/legal-page'
import { useMessages } from '@/lib/i18n'
import { messages } from './messages'

export default function HelpPage() {
  const m = useMessages(messages)
  return <LegalPage title={m.title} intro={m.intro} sections={m.sections} draft={false} />
}
