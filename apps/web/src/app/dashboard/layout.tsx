import type { Metadata } from 'next'
import { getMessages } from '@/lib/i18n/server'
import { messages } from './messages'

export function generateMetadata(): Metadata {
  const m = getMessages(messages)
  return { title: m.metaTitle, description: m.metaDescription }
}

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return children
}
