# Review workflow and first-run checklist

A finding is a suggestion until a person decides on it. This is how that
decision is asked for, made and recorded.

## Who does what

| Role | Decide (accept / reject / ask for information / reopen) | Comment | Assign a reviewer |
| --- | --- | --- | --- |
| owner, admin, reviewer | yes | yes | yes |
| contributor | no | yes | no |
| viewer | no | no | no |

## Assigning a reviewer

`PUT /api/v1/submissions/{id}/reviewer` with `{"reviewer_id": <user id or null>}`.
The person must be an active member who may review findings. They get an email
in their own language, unless they assigned themselves. A submission has one
reviewer (`submissions.reviewer_id`); `GET /api/v1/submissions?assigned_to_me=true`
lists a person's work. The assignment is in the audit trail.

On screen: the bar at the top of an analysis run.

## Deciding and commenting

- `POST /api/v1/feedback/feedback` records a decision and sets the finding's status.
- `POST /api/v1/feedback/findings/{id}/comments` records a note. The status does
  not change, so the people who prepared the submission can answer a reviewer.
- Every finding returned by the findings endpoint carries `reviews`: who did
  what, when, and what they wrote, oldest first.

Decisions and comments are both stored in `finding_feedback` and in the audit trail.

## Emails

| When | To | Language |
| --- | --- | --- |
| A reviewer is assigned | the reviewer | theirs, else the organization's |
| An analysis finishes or fails | whoever started it and the reviewer (once, if the same person) | each person's |

A mail server that is down never fails the analysis or the assignment.
In development, emails land in Mailpit.

## First-run checklist

`GET /api/v1/dashboard/onboarding` reads five steps from what the organization
really has: an indexed regulation, a project, a drawing, a completed analysis,
a decided finding. The dashboard shows them as a checklist with a button for
the next step, until all are done or the person hides it (per browser).

## Sample project

While an organization has no project, the checklist offers **Use a sample
project**. `POST /api/v1/projects/sample` creates a project, a submission with
its building details declared, and uploads the bundled drawing, which is read
like any upload. The text is in the caller's language. An organization has one
sample at a time: asking again returns it, and a deleted one can be made again.
It counts against the plan like any project.

The drawing is an invented office floor (`app/sample/plan-parter.dxf`), drawn
by `scripts/build_sample.py` from the description in `app/sample/__init__.py`.
It has deliberate problems, so the first analysis has something to review: door
U2 is on the escape route and is too narrow and too low (RO-FIRE-110, 111), and
60 people share one exit (RO-FIRE-102).

## Not built yet

- A reviewer per finding, mentions, and notifications for comments.
