import { defineMessages, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    source: { rule: 'Rule', model: 'Model', check: 'Check' },
    /** `summary` is written by the server */
    comparedWith: (number: number, when: string, summary: string) =>
      `Compared with analysis #${number} (${when}): ${summary}`,
    inputDifferences: 'What was different about the input',
    sameFindings: (n: number | undefined) =>
      n == null ? 'Both runs report the same findings.' : `Both runs report the same ${n} findings.`,
    newInRun: (n: number) => `New in this run (${n})`,
    noLongerReported: (n: number) => `No longer reported (${n})`,
    differentSeverity: (n: number) => `Different severity (${n})`,
  },
  ro: {
    source: { rule: 'Regulă', model: 'Model', check: 'Verificare' },
    comparedWith: (number: number, when: string, summary: string) =>
      `Față de analiza nr. ${number} (${when}): ${summary}`,
    inputDifferences: 'Ce a fost diferit la datele de intrare',
    sameFindings: (n: number | undefined) =>
      n == null
        ? 'Ambele rulări raportează aceleași constatări.'
        : n === 1
          ? 'Ambele rulări raportează aceeași constatare.'
          : `Ambele rulări raportează aceleași ${pluralRo(n, 'constatare', 'constatări')}.`,
    newInRun: (n: number) => `Noi în această rulare (${n})`,
    noLongerReported: (n: number) => `Nu mai sunt raportate (${n})`,
    differentSeverity: (n: number) => `Severitate schimbată (${n})`,
  },
})
