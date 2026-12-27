# Running CADVisor in production

Nothing here has been deployed yet. This page describes what is ready, how to
rehearse a release on your own machine, and what is still to decide before the
first real deployment.

## What a deployment consists of

| Part | Image | Notes |
| --- | --- | --- |
| API | `infra/docker/api.prod.Dockerfile` | Runs the migrations, then serves on port 8000 |
| Worker | the same image, another command | Reads drawings, runs analyses, builds reports, runs the scheduled jobs |
| Web app | `infra/docker/web.prod.Dockerfile` | Next.js standalone server on port 3000 |
| PostgreSQL 16 with pgvector | `pgvector/pgvector:pg16` | or a managed database that offers pgvector |
| Redis 7 | `redis:7-alpine` | queue for the worker, sign-in lockouts |
| File storage | MinIO or any S3-compatible service | drawings, regulations, reports |

[`docker-compose.prod.yml`](../docker-compose.prod.yml) runs all of them on one
machine and is the reference for any other host. `infra/deploy/*.toml` are
Railway service definitions for the same images.

Both application images run as unprivileged users, contain no source mounts,
tests or `.env` files (see [`.dockerignore`](../.dockerignore)) and have health checks.

## Rehearsing a release

```bash
scripts/prod_check.sh
```

Builds the production images, starts them as a stack of their own with
throwaway secrets and empty data, and checks that:

- the API is ready (database, Redis and storage answer) and the web app answers
- neither image runs as root, and neither contains an `.env` file
- the API documentation is not public
- sign-up, creating a project and a submission work (so the migrations ran)
- the worker reads an uploaded drawing, and the stored file downloads again

Then it removes the stack and its data. It deploys nothing and does not touch
the development stack. `--keep` leaves it running on http://localhost:3100 to
look at; `--down` removes it. CI runs the same script on every pull request.

It does not call a hosted model, so analyses are not exercised.

## Settings

[`.env.production.example`](../.env.production.example) lists every setting
with what it is for. Keep the filled-in file out of the repository.

### What the API checks at startup

With `ENVIRONMENT=production` the API refuses to start when:

- `DEBUG` or `SQL_ECHO` is on
- `JWT_SECRET` or `SESSION_SECRET` is shorter than 32 characters, a placeholder, or the two are equal
- `CORS_ORIGINS` contains `*`, localhost or an http address
- `FRONTEND_URL` is localhost or http (it goes into emailed links)
- the storage credentials are missing or the MinIO defaults

It starts, but logs a warning, when `ALLOWED_HOSTS` is `*`, email is off,
billing is the mock provider, or the purge of deleted files is off.

## Health

| Address | Says | Use it for |
| --- | --- | --- |
| `GET /health` | the process is up | restarting a hung container |
| `GET /health/ready` | database, Redis and storage answer; 503 and which one otherwise | load balancers, uptime monitoring |

Neither reveals why something is down; the reason is in the API log. Every
request is logged with an id that is also returned as `X-Request-ID`.

There is no metrics endpoint and no error-tracking service wired in yet.

## Releasing a new version

1. `scripts/backup.sh` (below).
2. Build and start the new images. The API runs `alembic upgrade head` before
   it serves; migrations so far only add to the schema.
3. Restart the worker: it does not pick up new code on its own.
4. Check `/health/ready`.

To go back, start the previous images. A migration that the old code cannot
live with has to be reversed first with `alembic downgrade <revision>`.

After changing how regulations are split or embedded, run
`python scripts/rechunk_kb.py` or `python scripts/reembed_kb.py` in the API
container (see [analysis-grounding.md](analysis-grounding.md)).

## Backups

```bash
scripts/backup.sh [folder]              # database dump + every stored file + checksums
scripts/verify_backup.sh <backup>       # restores into a scratch database and compares
scripts/restore.sh <backup> --replace-everything
```

- A backup is `database.dump` (pg_dump custom format), `storage.tar` and
  `SHA256SUMS`, in a folder only its owner can read. It contains everything
  the product knows: store it encrypted and off the machine.
- `verify_backup.sh` proves the dump restores, without touching live data.
  Run it after each backup; a backup that was never restored is a hope.
- `restore.sh` replaces the database and asks for its name to be typed first.
  Stop the API and the worker before running it.
- The scripts find the containers by name (`DB_CONTAINER`, `API_CONTAINER`).
  With a managed database, use its own point-in-time recovery and keep
  `storage.tar`, or turn on versioning in the storage service.

Put `scripts/backup_scheduled.sh` on the host's clock: it takes a backup,
verifies it, copies it elsewhere if `BACKUP_COPY_CMD` is set, removes backups
older than `BACKUP_KEEP_DAYS`, and writes `LAST_OK` for monitoring. See
[launch-hardening.md](launch-hardening.md#backups).

## Deleted data

Deleting a file, submission or project hides it and keeps the data. With
`PURGE_DELETED_FILES=true` a daily job (03:15 UTC) removes the stored copy of
files deleted more than `SOFT_DELETE_RETENTION_DAYS` ago. The database row
(name, size, SHA-256) stays so an old analysis can still name the file it
read, and the removal is written to the audit trail.

```bash
python -m app.tasks.maintenance            # what would be removed; changes nothing
python -m app.tasks.maintenance --purge    # remove it now
```

The scheduled jobs run on the worker started with `--beat`. Run exactly one such worker.
Besides the purge, it runs `fail_stuck_work` every 15 minutes, which marks as
failed the analyses a dead worker left "running".

## Behind a proxy

The API is started with `--proxy-headers`. Set `FORWARDED_ALLOW_IPS` to the
proxy's address, otherwise the audit trail records the proxy and not the
visitor. Terminate TLS at the proxy; the containers speak http to each other.

## Before the first real deployment

- **Billing**: the mock provider takes no payment (roadmap point 7).
- **Email**: an SMTP account, and `SMTP_FROM` on a domain you control.
- **The sign-in page pre-fills a test account** for convenience during
  development. Remove it before the product is reachable by anyone else.
- **Run the dependency audits again** (`npm audit --omit=dev`, `pip-audit`):
  the packages were upgraded on 26 December 2026 and one `pillow` advisory
  had no fix then. See [launch-hardening.md](launch-hardening.md#dependency-audit-and-upgrade-26-december-2026).
- **Scheduled backups**: put `scripts/backup_scheduled.sh` in cron and decide
  where the copies go (`BACKUP_COPY_CMD`).
- **Monitoring**: point a monitor at `/health/ready` and `/health/worker`,
  set `ERROR_WEBHOOK_URL`, and alert on the age of the backup's `LAST_OK`.
  There is no error-tracking service or metrics endpoint.
- **Antivirus**: run a ClamAV daemon and set `ENABLE_FILE_SCANNING=true`.
- **API image size**: about 1.6 GB, mostly CAD and PDF libraries.
