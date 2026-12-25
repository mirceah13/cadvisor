# Regulation pack

A new organization starts with an empty list of regulations, so its first
analysis has nothing to quote. The pack fixes that: regulations in it are
indexed once for the whole installation and every organization can search them.

## How it works

- A shared regulation is a row in `knowledge_sources` with no organization
  (`org_id IS NULL`); its excerpts have none either.
- One rule decides what an organization can read, `readable_by(org_id)` in
  [`app/services/regulation_pack.py`](../services/api/app/services/regulation_pack.py):
  its own regulations, plus the shared ones. Search, the citation check of the
  rule library, the record of what a run was given, the Regulations list and
  the first-run checklist all use it.
- **An organization's own copy wins.** If it has uploaded a regulation with the
  same title, the shared one is left out for it, so nothing is found or quoted twice.
- Shared regulations are read-only through the API: delete, reprocess and stop
  answer 404 for them. They do not count against a plan's regulation limit.
- On the Regulations page they carry an "Included" badge.

Loading or removing a shared regulation changes what analyses are given, so
earlier runs are marked out of date, as after any change to the regulations.

## Managing the pack

```bash
docker compose exec api python scripts/regulation_pack.py list
```

```bash
docker compose exec api python scripts/regulation_pack.py share <regulation id>
```

```bash
docker compose exec api python scripts/regulation_pack.py load "/path/in/container/file.docx" --title "..." --code "P 118-1/2025"
```

```bash
docker compose exec api python scripts/regulation_pack.py remove <regulation id>
```

- `share` copies a regulation an organization has already indexed (text and
  vectors, not images). Nothing is sent to the embedding model; it is free.
- `load` indexes a `.docx`, `.pdf` or `.txt` from disk. It calls the embedding
  model once per excerpt, which the provider bills. P 118-1/2025 is about
  1,600 excerpts.
- After changing the embedding model, `scripts/reembed_kb.py` re-embeds shared
  excerpts along with everyone else's.

The pack holds P 118-1/2025 (fire safety) and NP 051-2012 (accessibility).

How a PDF regulation is read:

- Its text is kept paragraph by paragraph, so excerpts break between
  paragraphs. A paragraph longer than one excerpt (a table of contents, a
  table) is cut at its lines, then at its sentences.
- A figure put through character recognition gives mostly strokes. Only its
  lines that are mostly words are kept.
- `load` also indexes the file's figures: each is stored and sent to the image
  embedding service (Jina). `--no-images` leaves them out. `share` does not
  copy images.
- `images <regulation id> <file>` indexes the figures of a regulation already
  in the pack. `images <regulation id>` alone sends only the stored figures
  that still have no embedding, for instance after the service refused part
  of a run.

A PDF whose fonts do not name ă, ș and ț is repaired as it is read: the letters
are worked out from the words they appear in. The reading log of the file says
how many were restored.

Only put a regulation in the pack if you may redistribute it to every customer.
