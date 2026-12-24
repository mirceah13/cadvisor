import { defineMessages, plural, pluralRo } from '@/lib/i18n/core'

export const messages = defineMessages({
  en: {
    title: 'On the drawing',
    placed: (placed: number, total: number) =>
      `${placed} of ${plural(total, 'finding', 'findings')} ${placed === 1 ? 'has' : 'have'} a place on the plan`,
    planAlt: 'The plan',
    pinLabel: (n: number, title: string) => `Finding ${n}: ${title}`,
    zoomIn: 'Zoom in',
    zoomOut: 'Zoom out',
    showWholePlan: 'Show the whole plan',
    hint: 'Drag to move, double-click or pinch to zoom. A pin carries the number of its finding in the list below.',
    hintUnplaced:
      'Findings without a pin are about the whole building or about something missing, so they have no place on the plan.',
  },
  ro: {
    title: 'Pe planșă',
    placed: (placed: number, total: number) =>
      `${placed} din ${pluralRo(total, 'constatare', 'constatări')} ${placed === 1 ? 'are' : 'au'} un loc pe plan`,
    planAlt: 'Planul',
    pinLabel: (n: number, title: string) => `Constatarea ${n}: ${title}`,
    zoomIn: 'Mărește',
    zoomOut: 'Micșorează',
    showWholePlan: 'Arată tot planul',
    hint: 'Trage pentru a muta; fă dublu clic sau apropie degetele pentru mărire. Fiecare marcaj poartă numărul constatării din lista de mai jos.',
    hintUnplaced:
      'Constatările fără marcaj privesc întreaga clădire sau ceva care lipsește, așa că nu au un loc pe plan.',
  },
})
