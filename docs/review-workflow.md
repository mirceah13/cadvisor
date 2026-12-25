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

## Not built yet

- A regulation pack loaded for every new organization. Regulations are stored
  per organization, so this needs either shared sources the search can read, or
  an indexing run (paid embedding calls) per organization.
- A sample project with a sample drawing.
- A reviewer per finding, mentions, and notifications for comments.
