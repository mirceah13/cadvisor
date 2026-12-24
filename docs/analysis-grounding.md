# How findings are grounded

A finding is only stored when it can be traced to two things: something read
from the drawings, and words in a regulation from the knowledge base.

## The steps of a check

1. **Facts.** `app/grounding/evidence.py` turns the parsed drawing metadata into
   a list of facts (`E1`, `E2`, ...): room labels and heights, fire ratings
   written on the plan, annotated travel distances, stair and door notes. Each
   check sees only the kinds of fact that matter to it. The same drawing
   uploaded as DWG and DXF is counted once.
2. **Regulations.** The knowledge base is searched once per kind of fact the
   check holds, with a query that names the topic and quotes the drawing
   (`retrieval_queries`). The merged excerpts become `R1`, `R2`, ...
3. **Fit.** `fit_to_budget` trims both lists to what the model can hold, least
   useful first. This only bites on a local model.
4. **Model.** The model answers in a fixed JSON shape (`schema_for`) and may
   only cite ids it was given.
5. **Validation.** `validate_findings` keeps a finding only if
   - the cited excerpt exists,
   - the quoted words are really in that excerpt (spacing, diacritics and
     ellipses are forgiven; a different number is not),
   - it points at a real fact,
   - where the quote states one minimum or maximum length and the cited facts
     carry one length, the comparison holds when done in code (`numeric_check`).
     A "violation" whose numbers actually comply is discarded.
   Everything else is discarded, with the reason recorded. A kept finding is
   marked `verified: "numbers"` (comparison confirmed in code) or
   `verified: "citation"` (fact and quote confirmed; the reasoning is the
   model's and needs review).

Fire safety runs both ways. The rule checks in `fire_safety_analyzer.py` run
first; then the model pass above runs against the fire regulations and is told
what the rules already reported, so it only adds what they do not cover. The
coverage record is `method: "rules_and_model"` with `rule_findings` and
`model_findings`. If the model pass cannot run (no regulations, no credit), the
check still counts as assessed by the rules and the reason is kept under
`model_pass`.

## What the run records

`analysis_runs.config.coverage` has one entry per check:

| status | meaning |
|---|---|
| `assessed` | The check ran. Lists facts read, regulations used, findings kept, findings discarded and requirements the model could not judge |
| `not_assessed` | It could not run, with the reason: no regulations for the topic, or nothing relevant read from the drawings |
| `failed` | The model did not answer |

The submission screen shows this as "What was checked", so an empty findings
list is never mistaken for a clean result.

## Sizes read from the drawing

Annotations rarely state a door or stair width. For DXF files,
`app/grounding/dxf_measures.py` reads them from where they actually are:

| what | read from | fact |
|---|---|---|
| Door sizes | door tags placed inside wall blocks (`D Marker ...`: "Ui4", "1.00 x 2.10") | `Door Ui4: width 1.00 m as tagged on the plan, height 2.10, 3 on this drawing` |
| Window sizes | window tags (`W Marker ...`), with sill height | `Window F9: tagged 1.80 x 2.10, sill height 0.90 m` |
| Stairs | the tread lines of a stair block: their common length is the flight width, the short edges the tread depth | `Stair flight width 1.20 m, measured from the treads drawn on the plan` |
| Building data | a known label (fire resistance grade, importance class, areas) and the text to its right on the same row | `Grad de rezistenta la foc: II` |

Each fact carries one length with a unit, so `numeric_check` can compare it
with a limit. Limits of this reader:

- DXF only. A DWG read through Autodesk's service does not get these facts;
  upload the DXF export as well.
- Tags follow ArchiCAD's export naming. Other CAD packages need their own
  patterns added to `dxf_measures.py`.
- A door width is the size on its tag, not a measured clear opening, and no
  door is marked as an evacuation door. Nothing is inferred from wall geometry.
- Stair geometry is skipped when the drawing does not state its units.
- Files parsed before this reader existed must be parsed again to gain the facts.

## What the submitter declares

Regulations size exits, doors and stairs by the number of people using them,
which no plan shows. The Analysis tab has a "Building details" form: building
use, people on the floor and in the building, exits, escape stairs, the door
tags on the escape route, building height and sprinklers. The answers are
stored in `submissions.declared` (migration `20261224_sub_declared`) and
become facts through `declared_facts`:

- the text starts with `Declared:` and the source reads "Declared by the
  submitter", so a finding that rests on one shows it;
- the model is told these were stated, not read, and to say so when a finding
  depends on one;
- an unanswered question produces no fact. Nothing is assumed.

## Finding the sizing rules

A search built from the words on a plan finds the rules about what is drawn.
It does not find the rules that size an escape route, because no plan quotes
them: on P 118 they ranked 30th to 60th for such a search. So when the facts
give something to size, `sizing_queries` adds searches worded like the clauses
and table captions themselves:

| Asked when | Looks for |
|---|---|
| a door or stair width was read, or occupancy was declared | the clear width per flow unit and how the number of flow units is determined |
| occupancy was declared | the people-per-flow tables (civil, and production or storage) and the rule on when one escape route is enough |
| a stair width was read, or occupancy was declared and the plan has stairs | how stair flights are sized |

These come on top of the one search per kind of fact.

## Tables in the knowledge base

A regulation states many of its numbers in tables. `app/grounding/docx_text.py`
reads a Word document in order, so each table stays under its caption; a long
table is cut between rows, with the caption and the header row repeated in
every part; lines of a table of contents are left out. Before this, all tables
were appended after the last paragraph, away from their captions, and could
neither be found nor understood.

Documents indexed before this change must be read again:
`docker compose exec api python scripts/rechunk_kb.py`. It rebuilds the chunks
of every document source, all or nothing per source, and leaves extracted
images alone. PDF sources are read as before; their tables are not treated
specially.

## The model

`LLM_PROVIDER` chooses it. Single checks can run on another model or effort
with `MODEL_PLAN`, and every model check records its tokens and cost: see
[model-strategy.md](model-strategy.md).

| value | what runs | what leaves the server |
|---|---|---|
| `openai` (default) | `OPENAI_MODEL` (default `gpt-6.2-sol`) at `OPENAI_EFFORT` (default `medium`). A check sees up to 150 facts and 20 excerpts | The facts read from the drawings (annotation texts, room names, dimensions; no file or layer names) and the regulation excerpts go to OpenAI's API. The drawing files themselves are not sent. Annotation text can include names from a title block. Needs `OPENAI_API_KEY` in the environment of the API and the worker |
| `anthropic` | `ANTHROPIC_MODEL` (default `claude-opus-5-6`) at `ANTHROPIC_EFFORT`. Same reach | The same data goes to Anthropic's API instead. Needs `ANTHROPIC_API_KEY`. Claude Opus 5.6 requires 30-day data retention; under zero data retention set `ANTHROPIC_MODEL=claude-opus-5-5` |
| `ollama` | `DEFAULT_LLM_MODEL` locally. A check sees about 20 facts and 2 to 3 excerpts in a 4096-token window, and little survives validation | Nothing |

Without credentials a model-backed check ends as `failed` with that reason; it
never passes silently.

## Embeddings

`EMBEDDING_PROVIDER` chooses the model that indexes regulation text and search
queries: `openai` (default, `text-embedding-3-small` shortened to 768
dimensions, multilingual) or `jina` (`jina-embeddings-v2-base-en`, English).
Regulation text and queries are sent to that provider. Vectors from different
models cannot be compared, so after changing it run
`docker compose exec api python scripts/reembed_kb.py`, which replaces every
stored vector or none. Image search in the knowledge base still uses Jina.

## Confidence

90% when the numbers were compared in code and the limit is broken. Otherwise
worked out from the citation (how exactly the quote was found, how close the
excerpt was, how many facts back it), capped at 75%.

## Limits

- Outside the numeric case, validation proves a finding's citation is real,
  not that the model compared fact and rule correctly.
- The numeric check covers lengths only (mm, cm, m), one limit against one
  measurement. Areas, counts and multi-value rules rest on the citation.
- Tests: `cd services/api && python -m pytest` (no services needed).
