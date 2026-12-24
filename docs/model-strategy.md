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

**Rules** must report exactly the rule ids listed, repeats included.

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
```

`--live` calls the hosted model once per case that has model expectations, and
searches the knowledge base of the organization with the most regulations
(`--org` picks another). It spends on the model account: the result prints the
tokens and the cost. Results are saved under `evals/results/` (not committed).
The exit code is 1 when a case fails, or when `--compare` finds something worse.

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

- The cases are small synthetic plans. They pin down the rules well; they say
  less about how the model reads a large real project. Cases made from reviewed
  real projects are the next step.
- Only two cases say what the model must find (`narrow-stair`,
  `school-narrow-routes`), three findings in all. Their answers were written
  from the clauses named in each case's `about` and should be confirmed by a
  person who knows the regulation; more are needed before a model is switched
  on their evidence.
- All cases are fire safety, the only check with regulations in the knowledge
  base today.
- The model's answer can differ between two runs of the same case. `--repeat`
  shows how much.
- Costs are list prices; discounts and cached input are not modelled.
