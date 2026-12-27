# Tech debt and deferred work

Things that were put off on purpose and can wait until the product is close
to being shipped and used on real projects. Nothing here blocks development.
Limits of a single feature stay in that feature's guide (the "Limits" section
of each file in `docs/`); this file holds what cuts across features or needs
a decision, money or an outside account.

Last updated: 2026-12-25.

## Regulation figures (Jina)

Figures of a regulation are stored and given an image embedding by Jina
(`jina-clip-v1`), so a text query can find a related figure.

- **Finish NP 051-2012.** 172 figures are stored; 19 have an embedding. Jina
  answered "402 Payment Required" for the other 153. Once the key has
  credit, this sends only the missing ones:

      docker compose exec api python scripts/regulation_pack.py images 6f47a823-a62d-4737-9b5d-9aaaff88716f

  The id is the shared NP 051 in this database; `regulation_pack.py list`
  shows it if it has changed.
- **Figure search is off while the key has no credit.** Jina refuses text
  queries too, so the fire check's figure search returns nothing. The
  analysis still runs and skips that step without saying so in its coverage.
- **Decide how to pay for it.** Jina credit is a one-time pack of tokens, not
  a quota that refills. Before launch: buy a pack and watch the balance, or
  move image embeddings to a provider already in use.
- **Make a refusal visible.** A figure the service refuses is stored without
  an embedding and only a log line records why. The regulation's page should
  say that figures are waiting, and offer to finish them.
- **Figures are not used yet.** The fire check attaches related figures to its
  rule findings, and no screen shows them. The accessibility check does not
  search figures. No check gives a figure to the model. NP 051 gives many of
  its dimensions only in figures, so this is where the value is: show the
  figures on a finding, or have a vision model read each figure once when the
  regulation is indexed.
- **The shared P 118 has no figures.** `share` copies text only. The 470
  figures belong to the organization that uploaded it. Index them into the
  pack with `images <id> <file>` once the above is decided.

## Regulations and their index

- **P 118 is indexed with the old splitter.** Both the shared copy and the
  uploaded one have excerpts of up to 4,171 characters. Indexing them again
  applies the new paragraph splitting; it sends the text for embedding again.
- **The pack lives only in the database.** A new installation starts with an
  empty pack. Before launch there must be a repeatable step that loads the
  shipped regulations, and a place the files are kept (NP 051 is fetched
  from the ministry's site; see `accessibility.md`).
- **Right to redistribute.** Confirm for each regulation in the pack that it
  may be given to every customer.
- **Drawings read before a reader change** lack the newer readings (room
  sizes, ramp slopes, geometry) until they are read again. Decide whether to
  re-read everything at release or on demand.

## Analysis quality

- **The model against NP 051 has not been run.** No analysis and no live
  evaluation has exercised the accessibility model pass, and no evaluation
  case says what it must find.
- **Reviewed real projects are still missing from the evaluation set.** See
  the limits in `model-strategy.md`.
- **Accessibility rules left out:** the entrance door, the size of the adapted
  toilet, the lift cabin, turning spaces. See `accessibility.md`.

## Before the product is shipped

- **Remove the pre-filled login.** The sign-in form is filled in for
  convenience during development.
- **Deploy.** Nothing is deployed. `PRODUCTION.md` holds the rehearsed steps:
  images, release, backups.
- **Build the production images in full.** CI builds them only when a change
  touches what they are made from; run the full build once before release.
- **Billing.** Stripe is built (see [billing.md](billing.md)) but not switched on:
  it needs a Stripe account, its keys and prices in `.env`, and one real test
  payment end to end. `docker-compose.prod.yml` does not pass the `STRIPE_*`
  settings to the API yet (left out so CI would not rebuild the production
  images for it): add them with the release. Prices shown in the app come from
  the code, not from Stripe; make them agree. No trial-ending email yet.
- **Outside services.** The app depends on OpenAI (model and text
  embeddings), Jina (image embeddings) and, for a DWG retry, Autodesk. Each
  needs a production key, a spending limit and an alert before launch.

- **Account lifecycle** (see [account-lifecycle.md](account-lifecycle.md)).
  - The privacy notice and the terms (`/privacy`, `/terms`) are drafts: a
    lawyer has not read them, and the operator's name and contact are missing.
  - Deleted organizations and deleted files are only removed for good when
    `PURGE_DELETED_FILES` is on. Turn it on in production, or the dates the
    app promises are not kept.
  - Two-step verification is not built.
  - A person cannot change their own name or email address.
  - Sessions show the browser but not the network address: sign-in goes
    through the web server, so the API sees that server's address. The web
    server would have to pass the visitor's address on, and the API to
    believe it only from the web server.
  - The export is built while the request waits. For an organization with
    gigabytes of drawings it should become a background job with a download
    link by email.
  - `AUDIT_LOG_RETENTION_DAYS` exists as a setting but nothing enforces it:
    the audit trail is kept as long as the organization exists, which is what
    the privacy notice says. Decide which it should be.
  - Sign-up records agreement to the terms when the web form sends it, but
    the API does not refuse a sign-up without it.

- **Launch hardening** (see [launch-hardening.md](launch-hardening.md)).
  - **Run the dependency audits again before launch.** The packages were
    upgraded on 26 December 2026 (Next.js 16, React 19, FastAPI 0.168,
    PyJWT in place of python-jose). One advisory is left, in `pillow`
    13.0.0, with no fixed release yet; new ones will have appeared by launch.
  - No error-tracking service and no metrics endpoint; errors go to the log
    and to a chat webhook.
  - No ClamAV container in the stack, and the scan was tested against a
    stand-in, not a real ClamAV.
  - The web pages have no full Content-Security-Policy (needs script nonces).
  - `restore.sh` has not been run end to end against a stack.
  - No screen-reader pass, contrast audit, or keyboard-only pass of the
    drawing viewer.
  - Uploads are read into memory whole (up to the 2 GB limit) before being
    stored. Stream them.
  - No database statement timeout: one slow query can hold a connection.
  - The load test covers reads on a laptop; measure on production hardware,
    and measure analyses.
