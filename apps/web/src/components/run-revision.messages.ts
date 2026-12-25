import { defineMessages, pluralRo } from '@/lib/i18n/core'

const en = {
  heading: (who: string | null, when: string, outcome: string | null) =>
    outcome === 'changes_requested'
      ? `Since the review ${who ? `by ${who} ` : ''}on ${when}, which asked for changes`
      : `Since the review ${who ? `by ${who} ` : ''}on ${when}, which approved the submission`,
  counts: (resolved: number, open: number, fresh: number) =>
    `${resolved} resolved · ${open} still open · ${fresh} new`,
  note: 'The reviewer wrote:',
  drawings: 'Drawings',
  change: { unchanged: 'Unchanged', revised: 'Revised', added: 'Added', removed: 'Removed' } as Record<string, string>,
  replaces: (name: string) => `replaces ${name}`,
  resolved: (n: number) => `Resolved: no longer reported (${n})`,
  stillOpen: (n: number) => `Still open: confirmed before and reported again (${n})`,
  fresh: (n: number) => `New in this revision (${n})`,
  dismissedAgain: (n: number) => `Dismissed before and reported again (${n})`,
  onRevised: 'on a drawing that was revised: to be decided again',
  onUnchanged: 'on a drawing that has not changed',
  carried: (n: number) =>
    n === 1
      ? 'One decision of the earlier review was carried over, because its drawing has not changed.'
      : `${n} decisions of the earlier review were carried over, because their drawings have not changed.`,
  nothingToCompare: 'Both analyses report the same findings.',
  earlier: {
    accepted: 'Confirmed in the earlier review',
    modified: 'Confirmed in the earlier review',
    rejected: 'Dismissed in the earlier review',
    needs_info: 'More information was asked for in the earlier review',
    pending: 'Reported in the earlier review too, and not decided there',
  } as Record<string, string>,
  by: (who: string) => `by ${who}`,
  earlierCarried: 'The drawing has not changed, so the decision was carried over.',
  earlierRevised: 'The drawing was revised and the finding is reported again: decide it again.',
  // the submission page
  changesNeeded: (who: string | null, when: string) =>
    `${who ?? 'The reviewer'} asked for changes on ${when}`,
  nextRevise:
    'Replace each drawing that changed with its revision (the arrow button on the drawing), then run the analysis again.',
  nextAnalyse: 'The drawings were revised. Run the analysis again to see what the revision resolved.',
  seeReview: 'See the review',
  revision: (n: number) => `Revision ${n}`,
  replace: 'Replace with a revision',
  replaced: 'Revision uploaded',
  replacedBody: (name: string) => `${name} was replaced. The earlier drawing is kept in the record.`,
  replaceFailed: 'The revision could not be uploaded',
  listBadge: 'Changes needed',
}

export const messages = defineMessages({
  en,
  ro: {
    heading: (who: string | null, when: string, outcome: string | null) =>
      outcome === 'changes_requested'
        ? `Față de verificarea ${who ? `făcută de ${who} ` : ''}din ${when}, care a cerut modificări`
        : `Față de verificarea ${who ? `făcută de ${who} ` : ''}din ${when}, care a aprobat documentația`,
    counts: (resolved: number, open: number, fresh: number) =>
      `${resolved} rezolvate · ${open} încă deschise · ${fresh} noi`,
    note: 'Verificatorul a scris:',
    drawings: 'Planșe',
    change: { unchanged: 'Neschimbată', revised: 'Revizuită', added: 'Adăugată', removed: 'Eliminată' } as Record<
      string,
      string
    >,
    replaces: (name: string) => `înlocuiește ${name}`,
    resolved: (n: number) => `Rezolvate: nu mai apar (${n})`,
    stillOpen: (n: number) => `Încă deschise: confirmate anterior și semnalate din nou (${n})`,
    fresh: (n: number) => `Noi în această revizie (${n})`,
    dismissedAgain: (n: number) => `Respinse anterior și semnalate din nou (${n})`,
    onRevised: 'pe o planșă care a fost revizuită: de decis din nou',
    onUnchanged: 'pe o planșă care nu s-a schimbat',
    carried: (n: number) =>
      n === 1
        ? 'O decizie din verificarea anterioară a fost preluată, pentru că planșa ei nu s-a schimbat.'
        : `${pluralRo(n, 'decizie', 'decizii')} din verificarea anterioară au fost preluate, pentru că planșele lor nu s-au schimbat.`,
    nothingToCompare: 'Ambele analize raportează aceleași constatări.',
    earlier: {
      accepted: 'Confirmată în verificarea anterioară',
      modified: 'Confirmată în verificarea anterioară',
      rejected: 'Respinsă în verificarea anterioară',
      needs_info: 'În verificarea anterioară s-au cerut informații suplimentare',
      pending: 'Semnalată și în verificarea anterioară, fără o decizie',
    } as Record<string, string>,
    by: (who: string) => `de ${who}`,
    earlierCarried: 'Planșa nu s-a schimbat, așa că decizia a fost preluată.',
    earlierRevised: 'Planșa a fost revizuită și constatarea apare din nou: trebuie decisă din nou.',
    changesNeeded: (who: string | null, when: string) => `${who ?? 'Verificatorul'} a cerut modificări la ${when}`,
    nextRevise:
      'Înlocuiește fiecare planșă modificată cu revizia ei (butonul cu săgeți de pe planșă), apoi rulează din nou analiza.',
    nextAnalyse: 'Planșele au fost revizuite. Rulează din nou analiza ca să vezi ce a rezolvat revizia.',
    seeReview: 'Vezi verificarea',
    revision: (n: number) => `Revizia ${n}`,
    replace: 'Înlocuiește cu o revizie',
    replaced: 'Revizie încărcată',
    replacedBody: (name: string) => `${name} a fost înlocuită. Planșa anterioară rămâne în evidență.`,
    replaceFailed: 'Revizia nu a putut fi încărcată',
    listBadge: 'Modificări cerute',
  } satisfies typeof en,
})
