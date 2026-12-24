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

## The first rulebook

`ro-fire-p118` version 1.0.0, for P 118-1/2025:

- RO-FIRE-001 to 040 are the checks that used to be written into the fire
  analyzer. They are house rules. Their earlier references to sections and
  tables of the regulation were removed because they did not match its text,
  and four of them went from critical to warning.
- RO-FIRE-101, 102, 110 and 111 rest on clauses: the limit for a single escape
  route, the clear width of one flow unit and the clear height of an escape
  route. They use the declared building details and the door sizes read from
  the drawing. RO-FIRE-112 reports a declared door tag that is not on the plan.

## Limits

- Rules are shipped with the application. An organization cannot yet switch a
  rule off or change a threshold for itself.
- A door tag gives the nominal size, so RO-FIRE-110 and 111 catch doors that
  are too small even nominally; a door at the limit still needs its clear
  opening checked.
- Only the fire check has rules. The other checks are model-only.
