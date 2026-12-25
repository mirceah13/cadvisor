# The report

The report is the PDF of one completed analysis and its review: what a person
hands in. It is made on request from what the database holds at that moment
(`app/services/report.py`), in the language the analysis was run in, on A4
unless `page_size=letter` is asked for.

## What it says, in order

1. **What was reviewed**: organization, project, submission, when the analysis
   ran and who started it, when the report was made.
2. **How the review ended**: approved or changes needed, by whom, when, and the
   reviewer's note. Until a review is completed the box says so, and every page
   is marked **DRAFT** at the top.
3. **Summary**: findings by severity, split by what the reviewer decided
   (confirmed, dismissed, waiting for information, not decided).
4. **What was checked**: each check with whether it was made, how (fixed rules,
   a language model, or both), the rulebook versions and regulations it used,
   and the reason when it was not made. Topics the model could not judge from
   the drawings are listed below the table.
5. **Findings on the plan**: each drawing (up to three) with a numbered pin on
   every finding that has a place on it. The numbers are the findings' numbers.
6. **Findings**: most severe first, each with the rule and its version, the
   place, the facts read from the drawing, the clause or the quoted words of
   the regulation, the recommendation, the reviewer's decision with name, date
   and note, and the comments. A rule that rests on practice and not on a
   clause says so. Dismissed findings come last, kept for the record, without
   their recommendation.
7. **What the run was given**: the files with their size and SHA-256
   fingerprint, the rulebooks and the regulations.
8. **What this report is**: decision support, not a certified review; a check
   that was not made says nothing about compliance.
9. A line for the reviewer's name, date and signature.

Each page has the organization, project and submission in its footer and
"Page 2 of 5".

For a revised submission, a section **Since the previous review** comes after
the coverage table: which drawings were revised, what the revision resolved,
what is still open and what is new. Each finding that was decided in the earlier
review says so. See [revised-submissions.md](revised-submissions.md).

## Getting it

| | |
| --- | --- |
| `GET /api/v1/reports` | one entry per completed analysis, with `review_outcome` (`approved`, `changes_requested` or null) |
| `GET /api/v1/reports/{run_id}/download` | the PDF, to save |
| `GET /api/v1/reports/{run_id}/download?inline=true` | the same PDF, served to be shown on screen |
| `POST /api/v1/reports/generate` | the PDF with options (below), directly or as a background task |

Options of `generate`: `page_size`, `finding_statuses`, `severity_levels`,
`include_summary`, `include_statistics`, `include_metadata`,
`include_findings`, `include_recommendations`, `include_plan`.

Every report made is in the audit trail (`report.generated`) with the SHA-256
of the PDF and `how`: `viewed` or `downloaded`.

## Reading it in the app

A PDF opens in a viewer inside the app (`components/pdf-viewer.tsx`): **View**
on the Reports page, **View report** on an analysis page, and the open button
of an uploaded PDF on a submission. The document is fetched once with the
person's session and shown by the browser's own PDF reader, so search, zoom
and print work as usual; **Download** saves the copy on screen.

## The plan in the report

The plan is the same image the drawing view shows, turned into a picture with
PyMuPDF. That library does not read the style sheet the image keeps its
colours in, so the colours are written onto each shape first
(`_inline_styles`). If a drawing cannot be drawn, or the server has no drawing
tools, the report is made without that section.

## Not built yet

- Browsers that cannot show a PDF inside a page (some phones) get a hint to
  download it; there is no built-in reader for them.
- A regulation's PDF cannot be opened from the Regulations page.
- The organization's logo and a reviewer's attestation number on the report.
- Declared building details are not listed in the report.
