# Audit trail and versioning

CADVisor's output is a claim that a drawing was checked against a regulation.
This is what makes that claim answerable later: who did what, what each
analysis was given, and nothing silently disappearing.

## What is recorded

Every change is written to `audit_logs` in the same transaction as the change
itself, so there is never one without the other.

| Area | Actions |
| --- | --- |
| Account | registered, signed in, wrong password, locked out, email confirmed, reset link requested, password reset, password changed, switched organization |
| Team | invited, invitation cancelled, joined, role changed, suspended, restored, removed |
| Projects and submissions | created, edited (old and new value of each field, including each declared building detail), deleted |
| Files | uploaded and removed (with the file's SHA-256), drawing read again |
| Analyses | started, finished (findings, checks, rule book versions, cost), failed, run deleted (how many findings went with it and how many were already reviewed) |
| Findings | reviewed: status or severity before and after, the comment, the rewritten statement |
| Reports | generated: which run, the SHA-256 of the PDF that left the product, and whether it was viewed on screen or downloaded |
| Regulations | added, deleted, read again |
| Plan | changed, cancelled |

Each record holds the time, the person's email as it was then (kept even if the
account later changes), the action, what it was about, the address and browser
the request came from, and the details above. Passwords and tokens are never
written. A wrong password is recorded only for an address that has an account.

Records written by the background worker (analysis finished or failed) name the
person who started the run and have no address.

The list of actions and their wording is `ACTIONS` in
[`app/core/audit.py`](../services/api/app/core/audit.py). To record something
new, add it there and call `audit.record(db, "area.action", ...)` before the
handler's commit.

## Records cannot be altered

- The API only reads them. There is no route that writes, edits or deletes one.
- A database trigger (`audit_logs_no_update`) refuses every `UPDATE`.
- Deleting rows is still possible for a database administrator. That is
  deliberate: it is how a retention period, or the removal of an organization,
  is carried out. Restrict it with database permissions in production.

## Who can read it

| Where | Who | What |
| --- | --- | --- |
| Team → Activity (`/settings/activity`), `GET /api/v1/audit` | admins and owners (`org:audit`) | the whole organization, filtered by area, person and date |
| `GET /api/v1/audit/export` | admins and owners | the same as CSV, oldest first |
| History tab of a submission, `GET /api/v1/audit/submissions/{id}` | everyone who can open the submission | that submission's uploads, edits, analyses, reviews and reports, without request addresses |

## What an analysis run was given

Each run stores, in `analysis_runs.config.inputs`:

- the drawings, by name and SHA-256
- the declared building details
- the rule books and their versions
- the regulations in the knowledge base and how many excerpts each had
- a fingerprint of the model's standing instructions

and `started_by`. The run page shows this under "What this run used".

When any of these differs from the submission as it stands, the run is marked
**out of date** with the reasons ("plan.dxf was replaced after this run",
"Rule book p118 changed from version 1.0.0 to 1.1.0"). The comparison is
[`app/grounding/run_record.py`](../services/api/app/grounding/run_record.py).
Runs made before this was added have no record and are never marked.

## Why two runs differ

Each completed run after the first shows "Compared with analysis #N": the
findings that are new, the ones no longer reported, and the reason for each
(`GET /api/v1/analysis/runs/{id}/changes`, optionally `?against=<run id>`).

Findings are matched by what they rest on, not their wording: a rule finding by
its rule and drawing, a model finding by the drawing facts it cites. The reason
given is the most specific one the two runs' records support:

- the finding's drawing was not part of the other run
- what the run was given changed (building details, rule book version, regulations, the model's instructions)
- the finding came from the model, whose answers vary from run to run on the same input (and more so when the two runs read different drawings)
- the input was the same and the finding came from a rule, so the product itself changed
- one of the runs predates rule numbers or the record of inputs, and can only be compared loosely

Rule findings are repeatable; model findings are not. The comparison is
[`app/grounding/run_compare.py`](../services/api/app/grounding/run_compare.py).

## Nothing disappears silently

- Deleting a submission now hides it instead of removing it. Its files, runs,
  findings and reviews stay in the database and it returns 404 everywhere.
- Projects and files were already kept this way.
- Deleting an analysis run still removes the run and its findings for good; the
  audit record keeps what was removed.
- Stored file objects are not purged. `SOFT_DELETE_RETENTION_DAYS` is not
  enforced by any job yet.

## One-time links

Password-reset and email-confirmation tokens are stored as SHA-256 hashes, like
invitation tokens already were. A copy of the database does not yield a working
link. The migration hashed the tokens that were outstanding, so links already
sent keep working.

## Deploying

Run `alembic upgrade head` (revision `20261224_audit_trail`) and restart the
worker. Behind a reverse proxy, start the API with forwarded headers trusted
(`uvicorn --proxy-headers --forwarded-allow-ips=<proxy>`), otherwise every
record shows the proxy's address. Sign-ins made through the web app come from
the web server, so they show its address unless it forwards the browser's.
