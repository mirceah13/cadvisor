# Launch hardening

What protects the product once strangers can reach it, how to tell when it
breaks, and what was measured. Written with point 10 of the roadmap; what is
still open is in [tech-debt.md](tech-debt.md).

Code: `app/core/hardening.py`, `app/services/upload_safety.py`,
`app/core/errors.py`, `app/tasks/maintenance.py` (`fail_stuck`),
`apps/web/src/proxy.ts`. Tests: `tests/test_api_hardening.py`.

## Security

### Response headers

Every API answer carries `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a
`Content-Security-Policy` that allows nothing (the API serves JSON and files,
never pages), and `Cache-Control: no-store` unless the route set its own.
`Strict-Transport-Security` is added in production.

Every web page carries `nosniff`, `X-Frame-Options: SAMEORIGIN`,
`Referrer-Policy`, `Permissions-Policy` and `frame-ancestors 'self'`, set in
the middleware. A full Content-Security-Policy for the pages is not in place:
it needs a nonce on every script Next.js writes.

### Request size

A request that is not an upload may be at most `MAX_JSON_BODY_BYTES` (1 MB).
Larger ones get 413 before the body is read. Uploads keep their own limit,
`MAX_UPLOAD_SIZE_BYTES`, and the plan's.

### Uploads

A file is kept only if:

1. its extension is one the product reads (as before);
2. its first bytes fit that extension: a PDF starts with `%PDF-`, a DWG with
   `AC10xx`, a DXF is text with a `SECTION` or the binary DXF marker, and so
   on (`upload_safety.matches_type`). A program renamed `plan.pdf` gets 415;
3. when `ENABLE_FILE_SCANNING=true`, a ClamAV daemon at
   `CLAMAV_HOST:CLAMAV_PORT` finds it clean. An infected file gets 422 with
   the signature's name. If the scanner cannot be reached the upload is
   refused with 503: an unreachable scanner must not become a way in.

Both upload routes do this, including the one where the browser puts the
file in storage itself: the object is read back and removed if refused. The
outcome is recorded on the file (`scan_status`: `clean` or `not_scanned`).

Scanning is off by default and no ClamAV container is part of the stack yet.
The check was tested against a stand-in that speaks clamd's protocol, not
against a real ClamAV.

### Limits per person

Plan limits cap a month. These cap a minute, per signed-in person, for work
that costs money or worker time (`hardening.throttle`):

| Action | A minute |
|---|---|
| Start or repeat an analysis | 10 |
| Upload a file | 60 |
| Retry reading a file | 10 |
| Add or re-index a regulation | 10 |
| Search the regulations | 60 |
| Generate a report | 20 |
| Export the organization | 3 |

Over the limit: 429 with `Retry-After: 60`. `THROTTLE_FACTOR` scales them
all. The counters are in Redis; if Redis is down the request goes through.
Sign-in, sign-up and password routes were already limited per address.

### Who may do what

Unchanged, and already tested for every route: `tests/test_api_access.py`
(every route needs a sign-in or is public on purpose; every write needs a
role) and `tests/test_api_isolation.py` (no organization reaches another's
data by id).

### Secrets and settings

The API refuses to start in production with development settings
(`refuse_insecure_production`). At startup it also warns about choices an
operator should have made on purpose; new ones: file scanning off, no error
webhook, purge off.

### Dependency audit and upgrade (26 December 2026)

Run with `npm audit --omit=dev` in the web container and `pip-audit` on the
API container's installed versions. Before: critical advisories in Next.js
14.2.35 (the last release of the 14 line) and 161 advisories in 15 Python
packages. **After the upgrade: `npm audit` finds nothing; `pip-audit` finds
one advisory, in `pillow` 13.0.0 (GHSA-rr9w-vmjp-9cg9), which has no fixed
release yet.** Run both again before launch.

What changed:

- **Web:** Next.js 14 → 16.5.3 and React 18 → 19, with `next-auth`,
  `next-themes` and `lucide-react` moved to releases that support them.
  Next.js 16 needs Node 20.9 or later (the images use Node 20). It builds
  with Turbopack, reads cookies and headers asynchronously
  (`lib/i18n/server.ts` and its three callers), and calls the middleware
  file `proxy.ts`. `next lint` no longer exists and no lint rules were ever
  configured here, so `eslint` and its config package were removed, as were
  the unused `@testing-library` packages. Next.js telemetry and the
  `AGENTS.md` it writes on start are switched off.
- **API:** `fastapi` 0.109 → 0.168 (Starlette 1.x), `pydantic` 2.14,
  `python-multipart`, `requests`, `pillow`, `lxml`, `python-dotenv` and the
  test tools to current releases. `python-jose` (two advisories without a
  fix) is replaced by `PyJWT`; tokens are unchanged, so nobody is signed
  out. `ujson`, `PyPDF2`, `pypdf` and `jinja2` were listed but imported
  nowhere and are gone.
- The new FastAPI keeps an included router as one entry instead of listing
  its routes, so the tests that walk every route (`tests/test_api_access.py`)
  now open those entries, and the error report names the request path with
  its ids replaced by `{id}` (`errors.without_ids`).

Checked after the upgrade: API tests, the bare pass, typecheck, web tests, a
production build of the web app, and a signed-in walk through every page in
Romanian. Not checked: the production images (CI builds them for this
change) and the Playwright tests, which this repository has none of.

## Knowing when it breaks

- **Unhandled errors** in a request or a background task go through
  `errors.report`: logged in full with a reference (the request or task id),
  and announced to `ERROR_WEBHOOK_URL` when set (a chat webhook taking
  `{"text": ...}`). The announcement names the kind of error and the place in
  the code, never the error's text, which can hold people's data. The same
  error is announced once in ten minutes. The person who hit it sees the
  reference on the error page.
- **`GET /health`**: the process is up. **`GET /health/ready`**: database,
  Redis and storage answer. **`GET /health/worker`** (new): a background
  worker answers, and how many tasks wait; 503 when none does.
- **Stuck work.** A worker that dies mid-task leaves an analysis "running"
  for ever. Every 15 minutes `fail_stuck_work` marks as failed any analysis
  older than `STUCK_WORK_MINUTES` (90; a task is stopped after 60) and any
  regulation indexing older than twice that, so it can be started again.
  Runs on the worker started with `--beat`.
- **Backups**: alert when `LAST_OK` is older than a day and a half (below).

What to watch, in short: `/health/ready` and `/health/worker` from outside,
the error webhook, the age of `LAST_OK`, and the spending alerts of OpenAI,
Jina, Autodesk and Stripe on their own sites.

There is no error-tracking service (Sentry or similar) and no metrics
endpoint. Both need a package; add them with the dependency upgrade.

## Outside services

Each already had a timeout and a way to fail that the person sees:

| Service | Timeout | When it fails |
|---|---|---|
| OpenAI, model | 300 s, 2 tries by the client | The analysis keeps the rule findings and says the model did not answer |
| OpenAI, embeddings | 60 s, 5 tries | Indexing the regulation fails; it can be re-indexed |
| Jina, figures | 30–60 s, waits on 429 | Figures are skipped; text search still works |
| Autodesk, DWG retry | 30–300 s per step | The file shows why it was not read |
| Stripe | 20 s | The subscription page says payment is unavailable |
| Email | 10 s | Logged; the action itself succeeds |

Background tasks retry once to three times and stop after an hour.

## Load

`scripts/load_test.py` signs in as one throwaway account and has N threads
read the most-opened screens. On a development laptop (one API process with
auto-reload, everything in Docker), 26 December 2026:

    20 people for 20s: 6746 requests, 337 a second, none failed
    median 48–83 ms, 95th percentile 62–110 ms per route

This says the read paths have no obvious bottleneck. It is not a capacity
figure for production hardware, and it does not exercise analyses, which
queue on the worker (`CELERY_WORKERS`).

## Backups

`scripts/backup_scheduled.sh` is the one to put on a clock. It takes a
backup, proves it restores (`verify_backup.sh`), optionally hands it to
`BACKUP_COPY_CMD` to be copied elsewhere, removes backups older than
`BACKUP_KEEP_DAYS` (14), and writes `LAST_OK`. Any failure stops it before
`LAST_OK` is touched and before anything old is removed.

    30 2 * * *  cd /srv/cadvisor && scripts/backup_scheduled.sh /var/backups/cadvisor >> /var/log/cadvisor-backup.log 2>&1

Tried on the development stack on 26 December 2026: 161 MB, 19 tables and
1906 stored files, restored into a scratch database with matching row
counts, an old backup folder removed, an unrelated folder left alone.
`restore.sh` itself (which replaces the live database) was not run.

## Accessibility and small screens

- The top bar fits at every width in both languages: the links have a row
  of their own below 1280 px, the sign-out and help buttons are icons with
  a name for screen readers, a phone shows the mark without the name.
- A "Skip to content" link is the first stop for a keyboard.
- Every signed-in page, the legal pages and the help page were measured at
  375 px wide in Romanian: none scrolls sideways.

Not done: a screen-reader pass, a contrast audit, and keyboard-only use of
the drawing viewer.

## Help

`/help`, public, in both languages, linked from the top bar: getting
started, reading findings, review, reports, regulations and rules, roles,
plans, account and data, and what to do when something goes wrong.
