# Automated tests

Three layers, all run by CI on every pull request.

| Layer | Where | What it proves | Needs |
|---|---|---|---|
| Pure logic | `services/api/tests/test_*.py` (not `test_api_*`) | Rules, evidence, citation checks, model plan, evaluation scoring | Only `pytest` |
| API | `services/api/tests/test_api_*.py` | Sign-in, roles, plan limits, tenant isolation, upload → analysis → findings → report | The API's requirements and a Postgres server |
| Web | `apps/web/src/__tests__/` | Display and form logic, and that every page is behind the sign-in | `npm ci` |

The evaluation set (`python -m evals`, see [model-strategy.md](model-strategy.md)) is separate: it measures how good the findings are, on built drawings and on real ones, in English and Romanian, and keeps the scores over time. These tests check that the product behaves.

## Running them

```bash
docker exec -w /app cadvisor-api python -m pytest -q
```

```bash
docker exec cadvisor-web npx jest
```

One file or one test: add `tests/test_api_isolation.py` or `-k outsider` to the first command.

## The API tests never touch your data

- They use **their own database**: the application's name with `_test` added (`cadvisor_test`), on the same server. It is dropped, created and built from the migrations at the start of every run, emptied after every test, and dropped at the end. `tests/conftest.py` refuses to run against a database whose name does not end in `_test`. Set `TEST_DATABASE_URL` to use another server, and `KEEP_TEST_DATABASE=1` to keep the database after a run and look inside.
- Everything else outside the process is a stand-in held in memory: object storage, Redis, the task queue, email, embeddings and the model. **No test can reach a hosted model or spend money**; a test that needs a model answer scripts it (`outside.answer = ...`).
- Background jobs do not run by themselves. A test runs the queued ones on the spot with `outside.run("process_cad_file")`, which calls the same code the worker runs.

## What the API tests cover

- **`test_api_smoke.py`**: the migrations, applied to an empty database, produce every table and column the models expect. A model changed without a migration fails here.
- **`test_api_access.py`**: read from the route table, so a new endpoint is covered without a new test.
  - Every route is either on the short public list or needs a sign-in.
  - Every signed-in route that changes something has a role check, or is listed with the reason it needs none.
  - Nothing answers without a token; a viewer is refused by every route that needs a permission; each role is stopped where the permission matrix says.
- **`test_api_isolation.py`**: the owner of a second organization calls every route with the first organization's ids, by path, by request body and by query. Nothing may answer with the other organization's data, and a snapshot of that organization's rows, stored files and queued jobs must be unchanged afterwards.
- **`test_api_auth.py`**: registration, password policy, lockout after five wrong passwords, refresh tokens that work once, email verification, password reset and change, invitations (accept, cancel, expire), suspension, and switching between two organizations.
- **`test_api_limits.py`**: trial limits, an ended trial (read yes, add no), team size, analyses per day, file size, and who may change the plan.
- **`test_api_regulation_pack.py`**: a shared regulation is listed and searched by another organization, cannot be changed through the API, gives way to an organization's own copy, and does not count against the plan.
- **`test_api_sample_project.py`**: the sample project is made in one call, its drawing reads, its analysis reports the problems it was drawn with, and it is one per organization.
- **`test_api_review.py`**: a reviewer is assigned and told by email, findings carry what was decided and said, comments decide nothing, the analysis-finished email reaches the right people once, the first-run checklist follows real state.
- **`test_api_flow.py`**: upload a drawing, read it, analyse it with a scripted model, keep what the regulation supports and drop what it does not, pin findings on the drawing, review them, take the PDF report, delete things.
- **`test_api_audit.py`**: each step leaves an audit record with who did it and the old and new values, records cannot be changed, only admins and owners read the organization's trail, the CSV export, one-time tokens stored hashed, a deleted submission kept but gone from every route, and what a run was given and when it is out of date.
- **`test_run_record.py`** (needs only pytest): the reasons a run counts as out of date.
- **`test_run_compare.py`** (needs only pytest): matching the findings of two runs and the reason given for each difference.

- **`test_production.py`**: production refuses development settings (weak or equal secrets, http or localhost addresses, default storage credentials) and warns about choices left open, `/health/ready` says which dependency is down without saying why, the purge removes only stored files deleted long ago and never one a regulation uses, and the dashboard reports whether a model is configured without calling it.

The production images themselves are checked by `scripts/prod_check.sh` (see [PRODUCTION.md](PRODUCTION.md)), which CI runs as its own job. It takes about five minutes, so it runs only when a change touches what the images are built from (the Dockerfiles and `infra/`, the production compose file, the dependency lists, the rehearsal script or the workflow itself), or when started by hand with **Run workflow** on the CI workflow's page on GitHub. Other changes are not rehearsed until then. A new migration alone does not start it: the API tests already apply every migration to a fresh database, so one that fails only inside the production image is caught at the next rehearsal instead.

Fixtures worth knowing (`tests/conftest.py`): `signup()` registers an owner with a new organization; `member(owner, "viewer")` adds a signed-in member with a role; `world` is an organization with a project, a submission, a parsed drawing, a finished run with findings and a regulation; `upgrade(account)` moves it to a paid plan; `outside` holds the stand-ins and what was sent to them (`emails`, `tasks`, `prompts`, `bucket`).

## Languages

`tests/test_i18n.py` keeps Romanian complete: every sentence the server writes through `tr(...)` has a translation naming the same values, every rule is worded in Romanian, and a whole analysis and its PDF report come out in the organization's language (with a scripted model). On the web, a bundle whose two languages differ in shape does not compile. See [languages.md](languages.md).

## Adding an endpoint

1. Give a write endpoint `Depends(require("<permission>"))`. If it truly needs none, add it to `WRITES_WITHOUT_ROLE_CHECK` in `test_api_access.py` with the reason.
2. If it takes a new kind of id in its path, add that id to `ids` in `test_api_isolation.py` (the test fails and says so until you do). If it takes ids in its body or query, add a line to `attempts` there.
3. A public endpoint goes in `PUBLIC` in `test_api_access.py`; a new section of the web app that needs no sign-in goes in `PUBLIC` in `apps/web/src/__tests__/protected-routes.test.ts`.

## Not covered yet

- The web app in a browser (clicking through pages). Playwright is installed but has no tests; the web tests here cover logic only.
- DWG conversion through LibreDWG and the Autodesk service, OCR, and regulation ingestion from PDF/DOCX.
- The real hosted model: that is the evaluation set's job, run on request because it costs money.
- Report contents beyond "a valid PDF comes back".
