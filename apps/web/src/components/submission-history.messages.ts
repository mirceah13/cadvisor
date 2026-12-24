import { defineMessages } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'History',
    description: 'Who uploaded, changed, analysed and reviewed this submission',
    loadError: 'Could not load the history. Please try again.',
    showing: (shown: number, total: number) => `Showing the latest ${shown} of ${total}.`,
  },
  ro: {
    title: 'Istoric',
    description: 'Cine a încărcat, a modificat, a analizat și a verificat această documentație',
    loadError: 'Istoricul nu a putut fi încărcat. Încearcă din nou.',
    showing: (shown: number, total: number) => `Sunt afișate cele mai recente ${shown} din ${total}.`,
  },
})
