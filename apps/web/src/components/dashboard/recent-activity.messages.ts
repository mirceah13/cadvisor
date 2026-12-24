import { defineMessages, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Recent Submissions',
    count: (n: number) => `${n} submission${n !== 1 ? 's' : ''}`,
    loadFailed: 'Failed to load recent activity',
    analyzed: 'Analyzed',
    analyzing: 'Analyzing',
    failed: 'Failed',
    uploaded: 'Uploaded',
    empty: 'No submissions yet',
    emptyHint: 'Upload a CAD file to get started',
    viewAll: 'View all submissions',
  },
  ro: {
    title: 'Documentații recente',
    count: (n: number) => pluralRo(n, 'documentație', 'documentații'),
    loadFailed: 'Activitatea recentă nu a putut fi încărcată',
    analyzed: 'Analizată',
    analyzing: 'Se analizează',
    failed: 'Eșuată',
    uploaded: 'Încărcată',
    empty: 'Nicio documentație încă',
    emptyHint: 'Încarcă un fișier CAD pentru a începe',
    viewAll: 'Vezi toate documentațiile',
  },
})
