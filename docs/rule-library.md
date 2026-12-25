# The rule library

The built-in checks are rules in a rulebook, not thresholds typed into code.
A finding names the rule and the version that produced it, so a report can be
explained after the rules have changed.

## What a rule is

Rulebooks live in `services/api/app/rules/books/*.json`. A rule has:

| Field | Meaning |
|---|---|
| `id` | Never changes, for example `RO-FIRE-110` |
| `version` | A whole number that goes up whenever anything about the rule changes |
| `basis` | `regulation`: rests on a clause, named and quoted. `practice`: a house rule |
| `citation` | For `regulation` only: the clause and a quote from it |
| `severity` | `critical`, `warning` or `info`. Only a `regulation` rule may be `critical` |
| `params` | The thresholds the check uses |
| `title`, `description`, `recommendation` | The wording of the finding; `{names}` are filled in by the check |
| `evaluator` | The Python check that reads the drawing for this rule |
| `status` | `active` or `retired`. A retired rule reports nothing but stays in the book |

The rulebook has its own version (`1.2.3`), a release date and a change history.
The code that reads a drawing stays in Python (`fire_safety_analyzer.py`); what
it reports, how severely and on what authority comes from the book.

## What a finding records

`evidence.rule` on a rule finding holds the rule's id and version, the rulebook
and its version, the basis and the citation. For a cited rule, `citation.verified`
says whether the quote was found, word for word, in the organization's knowledge
base, and `citation.source` names the document. The run's coverage lists the
rulebook versions used. The app shows all of this under each finding and on the
Rules page (`GET /api/v1/rules`).

## Changing a rule

1. Edit the rule and raise its `version`.
2. Raise the rulebook's `version` and add an entry at the top of `changelog`.
3. Run `docker compose exec api python scripts/rules_lock.py`.

`rules.lock.json` holds a fingerprint of every released rule. The tests fail
when a rule changed under the same version, when a released rule was removed
instead of retired, or when rules changed under the same rulebook version. The
script refuses to record such a state.

## The fire rulebook

`ro-fire-p118`, for P 118-1/2025. Version 1.0.0:

- RO-FIRE-001 to 040 are the checks that used to be written into the fire
  analyzer. They are house rules. Their earlier references to sections and
  tables of the regulation were removed because they did not match its text,
  and four of them went from critical to warning.
- RO-FIRE-101, 102, 110 and 111 rest on clauses: the limit for a single escape
  route, the clear width of one flow unit and the clear height of an escape
  route. They use the declared building details and the door sizes read from
  the drawing. RO-FIRE-112 reports a declared door tag that is not on the plan.

Version 1.1.0 added nine rules that quote a clause, so 13 of the 25 rules now
rest on the regulation:

| Rule | Reports | Clause | Reads |
| --- | --- | --- | --- |
| RO-FIRE-103 | One escape route in a tall building (critical) | Art. 2.5.3.1. (3) | declared height and exits |
| RO-FIRE-113 | How many flow units the declared escape doors give (info) | Art. 2.5.11.1. (2) | door tags and widths |
| RO-FIRE-114 | An escape stair narrower than one flow unit | Art. 2.5.15.1.1. (1) | measured flight width, declared escape stairs |
| RO-FIRE-120 to 123 | A noted travel distance over the table for offices, housing, shops, hotels | Tables 60, 56, 64, 80 | the note on the plan, the stability level and use |
| RO-FIRE-131 | The building counts as a tall building (info) | definition, over 28 m | declared height |
| RO-FIRE-140 | Built area over the limit for one fire compartment | Art. 3.1.2.6., Table 41 | built area and stability level in the building data |

Version 1.2.0 added two rules on lengths measured on the plan's geometry
(see [plan-geometry.md](plan-geometry.md)): RO-FIRE-125, a measured escape
length over the table's limit (Art. 2.5.14.1. (1)), and RO-FIRE-126, a room
with one way out and a walk to it longer than the dead-end length
(Art. 2.5.14.1. (2)). 15 of the 27 rules now rest on the regulation.

A second rulebook, `ro-access-np051` 1.0.0, holds eight accessibility rules
that quote NP 051-2012; see [accessibility.md](accessibility.md). The library
now has 35 rules in two rulebooks.

Each rulebook groups its rules by subject (`topics`: an id, a title and the
ids of its rules; the Romanian titles are in the wording file). Every rule is
in exactly one subject, or the book does not load. The Rules page lists the
rules under these subjects, with a search box and filters by severity and by
what a rule rests on; `/rules#RO-ACC-100` opens that rule.

These rules report only what the facts settle. Where a fact is missing the
rule is silent, and where it is ambiguous the rule takes the reading that
favours the design:

- A travel distance is read only from a note that says what it is
  ("Lungime de evacuare = 23 m"). With one exit declared the one-direction
  limit applies; with the number of exits unknown, only a distance over the
  two-direction limit is reported.
- The stability level comes from the building data table, as "Nivel de
  stabilitate la incendiu" or the earlier "Grad de rezistenta la foc". The use
  comes from the declared building use or the "Destinatia" row, matched on
  the keywords listed in the rule.
- A stair is judged only when the submitter counts at least as many escape
  stairs as are drawn, so that every drawn stair is an escape stair.
- With the number of storeys unknown, the larger area limit applies.

## Limits

- Rules are shipped with the application. An organization cannot yet switch a
  rule off or change a threshold for itself.
- A door tag gives the nominal size, so RO-FIRE-110 and 111 catch doors that
  are too small even nominally; a door at the limit still needs its clear
  opening checked.
- The increases the notes to the tables allow (25% on travel distances, 25 to
  100% on areas, for detection, sprinklers and smoke control) are not applied:
  the finding names the note and leaves the judgement to the reviewer.
- Uses other than offices, housing, shops and hotels have no travel distance
  rule yet, noted or measured.
- RO-FIRE-126 trusts the doors it found: a second door that is not drawn on a
  door layer makes it report a room that is in fact fine.
- RO-FIRE-113 counts flow units; it does not yet say how many are needed,
  because the capacity of one flow depends on the building use.
- A drawing uploaded before version 1.1.0 has no travel distance notes on
  record until it is read again.
- Only the fire check has rules. The other checks are model-only.
