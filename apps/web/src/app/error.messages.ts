import type { ReactNode } from 'react'
import { defineMessages } from '@/lib/i18n/core'

type Wrap = (text: string) => ReactNode

/** The page shown when a screen fails to render. */
export const messages = defineMessages({
  en: {
    subtitle: 'We encountered an error while processing your request.',
    details: 'Error Details',
    unexpected: 'An unexpected error occurred',
    errorId: (id: string) => `Error ID: ${id}`,
    home: 'Return to home',
    login: 'Go to login',
    persists: (link: Wrap): ReactNode[] => ['If this problem persists, please ', link('contact support')],
  },
  ro: {
    subtitle: 'A apărut o eroare la prelucrarea cererii tale.',
    details: 'Detalii despre eroare',
    unexpected: 'A apărut o eroare neașteptată',
    errorId: (id: string) => `Codul erorii: ${id}`,
    home: 'Înapoi la prima pagină',
    login: 'Mergi la autentificare',
    persists: (link: Wrap): ReactNode[] => ['Dacă problema persistă, ', link('scrie echipei de suport')],
  },
})
