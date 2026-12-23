# How findings are grounded

A finding is only stored when it can be traced to two things: something read
from the drawings, and words in a regulation from the knowledge base.

## The steps of a check

1. **Facts.** `app/grounding/evidence.py` turns the parsed drawing metadata into
   a list of facts (`E1`, `E2`, ...): room labels and heights, fire ratings
   written on the plan, annotated travel distances, stair and door notes. Each
   check sees only the kinds of fact that matter to it. The same drawing
   uploaded as DWG and DXF is counted once.
2. **Regulations.** The knowledge base is searched for the check's topic and
   category. The excerpts become `R1`, `R2`, ...
3. **Fit.** `fit_to_budget` trims both lists to the model's context window
   (`LLM_CONTEXT_WINDOW`, default 4096 tokens), least useful first.
4. **Model.** The model answers in a fixed JSON shape (`schema_for`). It may
   only cite ids it was given and must cite at least one fact per finding.
5. **Validation.** `validate_findings` keeps a finding only if
   - the cited excerpt exists,
   - the quoted words are really in that excerpt (spacing, diacritics and
     ellipses are forgiven; a different number is not),
   - it points at a real fact.
   Everything else is discarded, with the reason recorded.

Fire safety does not use the model: it runs the rule checks in
`fire_safety_analyzer.py`.

## What the run records

`analysis_runs.config.coverage` has one entry per check:

| status | meaning |
|---|---|
| `assessed` | The check ran. Lists facts read, regulations used, findings kept, findings discarded and requirements the model could not judge |
| `not_assessed` | It could not run, with the reason: no regulations for the topic, or nothing relevant read from the drawings |
| `failed` | The model did not answer |

The submission screen shows this as "What was checked", so an empty findings
list is never mistaken for a clean result.

## Confidence

Worked out from the checks (how exactly the quote was found, how close the
excerpt was, how many facts back it), capped at 75%. It says how well a finding
is anchored, not that its reasoning is right.

## Limits

- The validation proves a finding's citation is real. It cannot prove the
  model compared the fact and the rule correctly. That depends on the model.
- With the default local 7B model and a 4096-token window, a check sees about
  20 facts and 2 to 3 excerpts, and most model findings fail validation.
- Tests: `cd services/api && python -m pytest` (no services needed).
