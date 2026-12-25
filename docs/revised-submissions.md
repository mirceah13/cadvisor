# Revised submissions

A reviewer asks for changes; the drawings come back revised; the new analysis
is read against that review. This is how a round of changes is uploaded,
checked again and compared.

## The round, step by step

1. A reviewer completes the review of an analysis with **Changes needed**
   (see [review-workflow.md](review-workflow.md)).
2. The submission says so: a banner on its page with the reviewer's note and
   what to do next, and a "Changes needed" badge in the list of submissions.
   `GET /api/v1/submissions/{id}` carries it as `review`:
   `{run_id, outcome, by, at, note, files_revised, analysed_since, next}`.
   `next` is `"revise"` until a drawing differs from what was reviewed, then
   `"analyse"`, then `null` once an analysis was run after the review.
3. Each drawing that changed is **replaced with its revision**: the arrows
   button on the drawing, or `POST /api/v1/files/upload` (or
   `/files/complete-upload`) with `replaces=<file id>`.
4. The analysis is run again. Its page and its report show what the revision
   did to the earlier findings.

## Replacing a drawing

- The file to replace must be a live file of the same submission (404 if it is
  not found or belongs to another organization, 400 if it is on another submission).
- The same bytes again are refused (409): nothing was revised.
- The earlier file is kept exactly as a deleted file is (soft delete, purged by
  the retention job), and stays in the record of the runs that read it.
- The new file points at the one it replaced (`files.replaces_id`, migration
  `20261229_file_revisions`). A file's `revision` is 1 for a first upload, 2
  for the file that replaced it, and so on. The name may change
  (`plan rev B.dxf` replacing `plan.dxf`): it is still the same drawing.
- The audit trail records `file.replaced` with both names and both hashes.

Deleting a drawing and uploading another under the **same name** is also read
as a revision of it. Under a different name, without "replace", it is one
drawing removed and another added, and its findings cannot be matched.

## What a new analysis is compared with

The latest earlier run of the submission whose review was **completed**
(approved or changes needed), not simply the run before. Its id is kept on the
new run as `config.baseline_run_id`. Runs with no completed review before them
show none of this.

Findings are matched as the run comparison matches them
(`app/grounding/run_compare.py`): a rule finding by rule and drawing, a model
finding by the facts it rests on. `app/grounding/revision.py` then sorts them:

| Group | Meaning |
| --- | --- |
| Resolved | Reported in the reviewed run, not dismissed there, and no longer reported |
| Still open | Confirmed in the review and reported again |
| Dismissed before and reported again | Dismissed in the review and reported again |
| New | Not in the reviewed run |

`GET /api/v1/analysis/runs/{run_id}/revision` returns the groups, the numbers,
each drawing as unchanged / revised / added / removed, and the review it was
compared with (`baseline` is null when there is none).

## Which decisions carry over

A decision stands only when what it was made on has not changed:

- **The drawing is the same file, byte for byte** (same SHA-256): a finding
  that was confirmed or dismissed keeps that decision. The new finding gets the
  status and a review entry in the reviewer's name that starts "Carried over
  from the review completed on …" followed by their original note. It can be
  changed like any other decision.
- **The drawing was revised**: nothing is decided for the reviewer. The finding
  is pending and shows what was decided before, by whom and with which note, so
  the reviewer decides again with that in front of them.
- A finding about the building as a whole (no drawing of its own) rests on
  every drawing: its decision carries only when no drawing changed.
- "More information needed" and undecided findings never carry.
- Nothing carries when either run did not record its inputs.

Carrying decisions over never completes a review: the reviewer still completes
it, and the report stays a draft until then.

Each matched finding carries `metadata.earlier`:
`{run_id, finding_id, status, by, note, at, drawing_changed, carried}`.
The `analysis.completed` audit record gains `against_review` with the numbers.

## Where it shows

- **Submission page**: the banner, the "Revision n" badge on a drawing, the
  replace button, and the comparison panel on the Analysis tab.
- **Analysis run page**: the panel "Since the review by … on …" with the
  drawings and the four groups, and on each matched finding a note of the
  earlier decision.
- **Run comparison** ("Compared with analysis #n"): a revision under a new name
  is said to be replaced, not removed and added, and its findings are matched.
- **Report**: a section "Since the previous review" with the drawings, what was
  resolved, what is still open and what is new; each finding that was decided
  before says so.

## Not done yet

- The submission's `status` field is still not moved by reviews or revisions;
  the `review` block is what the screens use.
- Several drawings cannot be replaced in one step, and a drawing cannot be
  split into two or merged.
- The earlier drawing cannot be opened next to its revision, and there is no
  visual difference of two drawings.
- Nobody is told by email that revised drawings were uploaded; the reviewer
  hears about it when the new analysis finishes.
- A model finding is matched by the facts it rests on, so a revised drawing
  that changes those facts makes it "resolved" plus "new" rather than "still open".
