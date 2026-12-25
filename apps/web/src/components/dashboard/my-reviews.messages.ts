import { defineMessages, plural, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Your reviews',
    waiting: (n: number) => (n === 0 ? 'Nothing is waiting for you' : `${plural(n, 'submission is', 'submissions are')} waiting for your decisions`),
    decided: (done: number, total: number) => `${done} of ${total} findings decided`,
    needsInfo: (n: number) => `${n} waiting for information`,
    noAnalysis: 'No analysis has finished yet',
    readyToComplete: 'Every finding has a decision. Complete the review.',
    approved: 'Approved',
    changesRequested: 'Changes needed',
    open: 'Review',
    view: 'Open',
    showDone: (n: number) => `Show ${plural(n, 'completed review', 'completed reviews')}`,
    hideDone: 'Hide completed reviews',
  },
  ro: {
    title: 'Verificările tale',
    waiting: (n: number) =>
      n === 0
        ? 'Nimic nu te așteaptă'
        : n === 1
          ? '1 documentație așteaptă deciziile tale'
          : `${pluralRo(n, 'documentație', 'documentații')} așteaptă deciziile tale`,
    decided: (done: number, total: number) => `${done} din ${total} constatări au o decizie`,
    needsInfo: (n: number) => `${n} așteaptă informații`,
    noAnalysis: 'Nicio analiză nu s-a încheiat încă',
    readyToComplete: 'Toate constatările au o decizie. Încheie verificarea.',
    approved: 'Aprobat',
    changesRequested: 'Sunt necesare modificări',
    open: 'Verifică',
    view: 'Deschide',
    showDone: (n: number) => `Arată ${pluralRo(n, 'verificare încheiată', 'verificări încheiate')}`,
    hideDone: 'Ascunde verificările încheiate',
  },
})
