# Languages

CADVisor works in English and Romanian. There are two separate choices.

| Choice | Who makes it | What it changes | Where |
| --- | --- | --- | --- |
| Language of the screens | Each person | Menus, buttons, dates and numbers, the emails that person gets, and what the server writes for them at request time (why a run is out of date, how two runs differ, the rule library) | **RO / EN** in the top bar and on the sign-in pages |
| Language of findings and reports | An owner or admin, for the organization | New analyses (rule findings, the facts read from drawings, what the model writes), their PDF reports, and invitation emails | **Team** page |

A new organization starts in the language its owner signed up in. Organizations that existed before this feature stay in English.

## What a change of the organization's language does

- New runs are written in the new language. A run records its language with its other inputs.
- Runs already made keep their findings as written and are marked out of date ("The language of the findings changed after this run"). Run the analysis again to get them in the new language.
- A report is written in the language of the run it reports on. Romanian reports default to A4.
- The change is recorded in the audit trail (`org.language_changed`).

## Findings on screen

A finding written by a rule is shown in the reader's language, whatever language its run was in: the rule's wording exists in both languages, so the same finding is simply worded again when it is read. This also covers runs made before Romanian existed. Nothing stored changes, and a finding a reviewer has edited is shown as edited.

The reasons the server itself wrote on a run (why a check was not assessed, why a model finding was dropped) are shown in the reader's language in the same way.

A finding written by the model is shown as the model wrote it, in the language of its run. The same holds for the requirements the model said it could not assess. To get those in another language, change the organization's language and run the analysis again. The PDF report is always in the language of its run.

## What stays as it is

- Quotes from a regulation are never translated: a finding must quote the regulation word for word.
- Numbers in facts keep a decimal point and their unit ("0.80 m") in both languages, because code compares them with the limits quoted from the regulation.
- Rule numbers, versions and severities are the same in both languages. Rule wording is not part of a rule's version, so adding a language does not make runs out of date.
- API error messages (`detail`), the rule book change history and text people typed (names, notes) are not translated.

## For developers

**Web** (`apps/web/src/lib/i18n`). No library. Text lives next to the screen that shows it, one typed bundle per area:

```ts
export const messages = defineMessages({
  en: { title: 'Projects', files: (n: number) => plural(n, 'file', 'files') },
  ro: { title: 'Proiecte', files: (n: number) => pluralRo(n, 'fișier', 'fișiere') },
})
```

Both languages must have the same shape, so a missing key does not compile. Client components use `useMessages(messages)`, `useFormat()` and `useLang()`; server components use `getMessages`, `getFormat` and `getLang` from `@/lib/i18n/server`. The choice is kept in the `cadvisor_lang` cookie (first visit: the browser's language) and sent to the API as `Accept-Language`.

**API** (`services/api/app/core/i18n.py`). The English sentence in the code is the key: `tr("Page {number}", number=3)`. Romanian is in the `RO` dictionary in the same file. The language is set per request from `Accept-Language`, and per analysis run or report from the run's recorded language. `tests/test_i18n.py` fails if a sentence passed to `tr` has no Romanian, or if a translation names different values.

**Rules.** Romanian wording for a rule book is in `app/rules/books/wording/<book>.ro.json` (the book's title and change history, and the title, description and recommendation per rule). The library refuses to load if a rule or a change is not worded, or a rule's wording names different values. On the Rules page, the names of the values a rule fills in (`[label]`, `[width]`) and of its thresholds are in `app/rules/messages.ts` in the web app.

**Adding a sentence:** write it in English through `tr(...)` (API) or in both halves of a bundle (web), and add the Romanian. **Adding a language:** add it to `LANGS` in `lib/i18n/core.ts` and `LANGUAGES` in `app/core/i18n.py`, then a dictionary, a rule wording file, email texts in `app/core/email.py`, and the second half of each bundle.

## Not verified yet

The model has not been run live in Romanian, and the evaluation set (`docs/model-strategy.md`) has only been scored in English. The Romanian instructions and the checks on the model's answer are covered by tests with a scripted model.
