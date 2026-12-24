import { defineMessages, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'Rule library',
    description:
      'The built-in checks, each with its version and what it rests on. Every finding names the rule and version that produced it.',
    version: (version: number | string) => `version ${version}`,
    versionHeading: (version: number | string) => `Version ${version}`,
    basedOnRegulation: 'Based on the regulation',
    houseRule: 'House rule',
    retired: 'Retired',
    quote: (text: string) => `“${text}”`,
    citationFound: (clause: string, source?: string) => `${clause} · found in ${source ?? 'your knowledge base'}`,
    citationMissing: (clause: string) => `${clause} · not found in your knowledge base`,
    practiceNote: 'A rule of good practice, not a clause of the regulation. It can raise a warning at most.',
    thresholds: 'Thresholds:',
    loadFailed: 'The rule library could not be loaded. Try again shortly.',
    summary: (regulation: string, released: string, total: number, cited: number) =>
      `${regulation} · released ${released} · ${total} rules, ${cited} based on the regulation and ${total - cited} house rules`,
    changeHistory: 'Change history',
  },
  ro: {
    title: 'Biblioteca de reguli',
    description:
      'Verificările incluse, fiecare cu versiunea ei și cu temeiul pe care se sprijină. Fiecare constatare indică regula și versiunea care au produs-o.',
    version: (version: number | string) => `versiunea ${version}`,
    versionHeading: (version: number | string) => `Versiunea ${version}`,
    basedOnRegulation: 'Bazată pe normativ',
    houseRule: 'Regulă de bună practică',
    retired: 'Retrasă',
    quote: (text: string) => `„${text}”`,
    citationFound: (clause: string, source?: string) => `${clause} · găsit în ${source ?? 'normativele tale'}`,
    citationMissing: (clause: string) => `${clause} · negăsit în normativele tale`,
    practiceNote: 'O regulă de bună practică, nu un articol din normativ. Poate genera cel mult un avertisment.',
    thresholds: 'Praguri:',
    loadFailed: 'Biblioteca de reguli nu a putut fi încărcată. Încearcă din nou în scurt timp.',
    summary: (regulation: string, released: string, total: number, cited: number) =>
      `${regulation} · publicat la ${released} · ${pluralRo(total, 'regulă', 'reguli')}: ${cited} ${cited === 1 ? 'bazată' : 'bazate'} pe normativ și ${total - cited} de bună practică`,
    changeHistory: 'Istoric modificări',
  },
})
