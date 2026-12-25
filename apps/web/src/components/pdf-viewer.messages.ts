import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    loading: 'Preparing the document…',
    failed: 'The document could not be opened.',
    retry: 'Try again',
    download: 'Download',
    newTab: 'Open in a new tab',
    hint: 'If the document does not appear, your browser cannot show PDFs here: download it instead.',
  },
  ro: {
    loading: 'Se pregătește documentul…',
    failed: 'Documentul nu a putut fi deschis.',
    retry: 'Încearcă din nou',
    download: 'Descarcă',
    newTab: 'Deschide într-o filă nouă',
    hint: 'Dacă documentul nu apare, browserul tău nu poate afișa PDF-uri aici: descarcă-l.',
  },
})
