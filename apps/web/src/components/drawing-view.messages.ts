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
    measured: (rooms: number, area: string, ways: number) =>
      `Measured on the plan: ${plural(rooms, 'room', 'rooms')}, ${area} m² · ${plural(ways, 'way out', 'ways out')} found`,
    longest: (length: string, room: string | null) =>
      room ? `longest walk to a way out ${length} m, from ${room}` : `longest walk to a way out ${length} m`,
    unreached: (n: number) => `${plural(n, 'room', 'rooms')} with no way out found`,
    showRoute: 'Show the route',
    hideRoute: 'Hide the route',
    measuredHint:
      'The walk is measured straight across empty rooms and through the doors drawn on the plan, so the real route is not shorter. A way out that is not drawn as a door is not counted.',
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
    measured: (rooms: number, area: string, ways: number) =>
      `Măsurat pe plan: ${pluralRo(rooms, 'încăpere', 'încăperi')}, ${area} m² · ${pluralRo(ways, 'ieșire găsită', 'ieșiri găsite')}`,
    longest: (length: string, room: string | null) =>
      room ? `cel mai lung traseu până la o ieșire ${length} m, din ${room}` : `cel mai lung traseu până la o ieșire ${length} m`,
    unreached: (n: number) => `${pluralRo(n, 'încăpere', 'încăperi')} fără ieșire găsită`,
    showRoute: 'Arată traseul',
    hideRoute: 'Ascunde traseul',
    measuredHint:
      'Traseul este măsurat în linie dreaptă prin încăperi goale și prin ușile desenate pe plan, deci traseul real nu este mai scurt. O ieșire care nu este desenată ca ușă nu este numărată.',
  },
})
