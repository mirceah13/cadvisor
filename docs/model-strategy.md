# Model strategy and the evaluation set

Two things decide what a model check is worth: which model runs it, and whether
a change to rules, prompts or models made the results better or worse. The
first is a setting. The second is measured, on drawings with known answers.

## Which model runs which check

One model runs every check by default: `LLM_PROVIDER` with `OPENAI_MODEL` and
`OPENAI_EFFORT` (or the Anthropic and Ollama equivalents). `MODEL_PLAN` changes
that for single checks, as JSON of check type to changes:

```
MODEL_PLAN={"fire_safety": {"effort": "high"}, "accessibility": {"model": "gpt-6.1-terra"}}
```

| Key | Meaning |
|---|---|
| a check type (`fire_safety`, `accessibility`, `general_compliance`, ...) | Changes for that check only |
| `default` | Changes for every check; a check's own entry wins |
| `model` | The model name. A `claude-...` or `gpt-...` name also selects the provider |
| `effort` | `low`, `medium`, `high`, `xhigh` or `max` |
| `provider` | `openai`, `anthropic` or `ollama`, when the model name does not say |

A plan with a typing mistake is refused with a message naming the entry, and the
analysis does not start. Without a plan nothing changes. The code is in
`services/api/app/grounding/model_plan.py`.

Embeddings are separate (`EMBEDDING_PROVIDER`, `OPENAI_EMBEDDING_MODEL`).
Changing the embedding model means re-embedding the knowledge base
(`scripts/reembed_kb.py`), so it is not part of the plan.

## What a run records

Each model check stores, in the run's coverage, the model that answered, the
effort, and `usage`: calls, input and output tokens, seconds, and the cost in
US dollars at list price. The run's `config.usage` is the sum over its checks.
The "What was checked" card shows it per check.

Prices are a table in `model_plan.py` (`PRICES`, read on `PRICES_AS_OF`). A model
that is not in the table still runs; its cost is stored as unknown, and a total
that includes it is unknown too, never too low. Update the table when a price
changes or a model is added.

## The evaluation set

`services/api/evals/cases/*.json`. A case describes a small drawing, what the
submitter declared, and the answers:

```json
{
  "id": "narrow-low-escape-door",
  "building": {"floors": 1, "area": 200, "room_count": 3},
  "drawings": [{"name": "plan-parter.dxf", "texts": ["..."], "doors": [{"tag": "U2", "width": 0.7, "height": 2.0}]}],
  "declared": {"occupants_floor": 30, "exits_floor": 2, "escape_doors": "U2, U9"},
  "expect": {
    "rules": ["RO-FIRE-032", "RO-FIRE-110", "RO-FIRE-111", "RO-FIRE-112"],
    "model": {"never": [{"id": "repeats-RO-FIRE-110", "fact": "Door U2", "quote": "80 cm"}]}
  }
}
```

The drawing is built as a DXF (`evals/drawings.py`) with the conventions the
reader understands, then goes through the same parser, rules and model pass as
an upload. Nothing is saved to the database.

### Real drawings

A drawing with a `file` is a real one, read from `evals/drawings/` in place of
being built:

```json
"drawings": [{"name": "campus-floor-1.dwg", "file": "campus-floor-1.dwg"}],
"expect": {
  "rules": ["RO-FIRE-001", "RO-FIRE-010"],
  "read": [{"id": "room-areas-add-up-to-the-printed-total",
            "path": "measures.geometry.floor_area_m2", "near": 1663.3, "within": 5}]
}
```

`expect.read` checks what the reader took from the drawing against figures
known from the drawing itself, such as an area printed on it. Each check names
a `path` into what was read and one of `is`, `near` with `within`, `at_least`
or `at_most`; with `"count": true` the number of entries at the path is
checked. A built drawing follows the reader's conventions by construction, so
only a real one can show that the reader copes with what offices draw.

A DWG is read with the local converter only: an evaluation never sends a
drawing to the Autodesk service. Where the converter is not installed (CI),
the case is skipped, not failed.

**Drawings of your own** go in `evals/private/` (`cases/*.json` and
`drawings/`), which git ignores. They run with the rest and count in the
printed result, and stay out of the baseline and the history, which are shared.

### What is scored

**Rules** must report exactly the rule ids listed, repeats included.

**Wording.** Every rule finding is checked in the language of the run: no
`{value}` left unfilled, and in a Romanian run no title, description or
recommendation that comes out the same as in English. A run in another
language must also report the same rules.

**The model** is held to what can be known for certain:

| In `expect.model` | Meaning |
|---|---|
| `expect` | Findings it must make |
| `never` | Findings it must not make, such as repeating what a rule reported |
| `max_critical` | The most critical findings allowed; `0` on a sound plan |
| `{}` | No expectation; the case is run and measured only |

A matcher fits a finding when every key it gives fits: `fact` (a drawing fact the
finding cites), `quote` (the regulation text it quotes), `text` (its title or
description), `severity`. Patterns are regular expressions, matched without case
or diacritics.

In a Romanian run (`--language ro`) the model writes in Romanian. The cases
still name drawing facts in English: each fact is matched by its English
wording, so the same expectations hold. A finding that reads as English fails
the case.

Besides the expectations, every model pass is measured: findings kept and
discarded by the citation check (the share that survived), findings whose own
numbers contradict them, requirements left open, tokens, cost and time.

### Running it

```
docker compose exec api python -m evals                  # rules only: free, offline, about a second
docker compose exec api python -m evals --live           # also the model pass
docker compose exec api python -m evals --live --plan '{"fire_safety": {"effort": "high"}}' --label high
docker compose exec api python -m evals --live --repeat 3     # three model passes per case, to see stability
docker compose exec api python -m evals --compare evals/results/live.json evals/results/high.json
docker compose exec api python -m evals --language ro    # the same cases, written for a Romanian reader
docker compose exec api python -m evals --record --note "why this run matters"
docker compose exec api python -m evals --history        # the recorded scores over time
```

`--live` calls the hosted model once per case that has model expectations, and
searches the knowledge base of the organization with the most regulations
(`--org` picks another). It spends on the model account: the result prints the
tokens and the cost. Results are saved under `evals/results/` (not committed).
The exit code is 1 when a case fails, or when `--compare` finds something worse.

### Scores over time

`--record` adds one line to `evals/history.jsonl`, which is committed: when
the run was, the rulebook version, the language, how many cases the rules
passed, how many figures were read right, whether the wording was whole, and
for a live run the model, the cases it passed, the share of its findings that
survived checking and the cost. `--history` prints the lines as a table and
marks each run `worse` or `better` against the last run of the same kind, in
the same language, with the same model. Record a run when something that
could move the score has changed: the rules, a prompt, the model, the reader.
Only runs of the whole set are recorded.

The rule answers are also a test: `tests/test_eval_set.py` runs the cases and
compares them with `evals/baseline.json`. After a deliberate change to the rules
or the cases, run `python -m evals --write-baseline` and commit the file.

### Changing the model or a prompt

1. Run `--live --label before` on the current setup.
2. Make the change (for a model or effort, pass it with `--plan`; nothing in the
   configuration needs to change yet).
3. Run `--live --label after` and `--compare` the two.
4. Keep the change only if nothing got worse that matters more than what got
   better. Then set `MODEL_PLAN`, or commit the prompt.

### Adding a case

Copy a case, describe the drawing, and write down the answers from the
regulation and the rulebook, not from what the program prints. A case that fails
is doing its job: the first run of this set failed two cases, and both were
defects in the reader of fire ratings ("REI 60" was also counted as "EI 60", and
a room label such as "Dormitor 2" was taken for a fire resistance legend). The
school case then failed on every model, because the search never fetched the
chapter written for schools; the analysis now also searches by the building's
use (`use_queries` in `app/grounding/evidence.py`).

## Limits

- One shared case is a real drawing; the other 17 are small plans built for
  the test. The real one is a plan with no fire data on it, so it tests the
  reader and the rules' silence more than their judgement. Reviewed real
  projects with known faults, in Romanian, are what is still missing; put
  yours in `evals/private/`.
- The answers of a real case are only as good as what is known about the
  drawing. `expect.read` uses figures printed on the plan; the rules listed
  for a private case are what the library reports until a reviewer confirms
  them.
- The check that a model finding is in the right language counts common
  words. It catches a finding written in the other language, not a stray
  foreign term in a sentence.
- Only two cases say what the model must find (`narrow-stair`,
  `school-narrow-routes`), three findings in all. Their answers were written
  from the clauses named in each case's `about` and should be confirmed by a
  person who knows the regulation; more are needed before a model is switched
  on their evidence.
- The model pass is evaluated for fire safety only. The accessibility rules
  are checked on every case, but no case yet says what the model must find in
  NP 051-2012.
- The model's answer can differ between two runs of the same case. `--repeat`
  shows how much.
- Costs are list prices; discounts and cached input are not modelled.
