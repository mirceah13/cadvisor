# Account lifecycle and data

What a person and an organization can do about their own account and data:
see and end sign-ins, choose notification emails, leave, close an
organization (and change their mind), hand it over, decide how long deleted
things are kept, and take everything out as one archive.

Code: `app/services/account.py` (the rules), `app/api/v1/endpoints/account.py`
(the routes), `app/tasks/maintenance.py` (what is removed for good and when).
Tests: `tests/test_api_account.py`. Migration: `20261231_account_lifecycle`.

## Sessions

Each sign-in (and each sign-up) is a row in `user_sessions`. Its id travels in
both tokens as `sid`.

- `GET /auth/sessions` lists the caller's live sessions, the current one first.
  A session is live while it has not been ended and was seen within a refresh
  token's lifetime.
- `DELETE /auth/sessions/{id}` ends one; `POST /auth/sessions/end-others` ends
  all but the current one.
- Ending a session marks the row and sets a key in Redis. `get_current_user`
  refuses an access token whose session has that key, so the sign-out is
  immediate; `/auth/refresh` refuses a refresh token whose row is ended. If
  Redis is unreachable, an access token lives out its half hour and the
  refresh is still refused.
- Signing out ends the session. Changing the password ends every other
  session; resetting it ends all of them.
- A token issued before sessions existed has no `sid`. It keeps working and
  gets a session at its next refresh.

## Notification emails

`users.notifications` holds `{kind: bool}`; a kind not named is wanted. The
kinds are `reviewer_assigned`, `analysis_finished`, `finding_discussed` and
`review_completed` (`GET` / `PUT /auth/me/notifications`).
`app/services/notifications.py` asks before writing to someone. Emails about
the account itself and about payments are always sent.

## Deleting an account

`POST /auth/me/delete` {password}.

- Refused with 409 while the person is the only owner of an organization that
  has other members: they hand it over or delete it first.
- An organization only they belong to is scheduled for deletion with them.
- Their memberships and sessions are removed. The `users` row stays, because
  findings, decisions, files and the audit trail point at it, but without the
  name, address or password: the address becomes
  `deleted-<id>@deleted.invalid`, the name "Deleted user", `is_active` false.
  The address is then free for a new account.
- Each organization they were in gets an `account.deleted` audit record,
  which keeps the address they had at the time, as every audit record does.
- A confirmation goes to the address they had.

## Deleting and restoring an organization

`POST /organizations/current/delete` {password, name}, owners only. The name
must be typed out.

- The organization is hidden at once (`is_deleted`): nobody's membership of it
  grants access any more (`get_current_membership`), so every token for it
  stops working.
- `purge_after` is set to now + `ORG_DELETION_GRACE_DAYS` (30).
- A paid Stripe subscription is told to stop renewing.
- Every active member gets an email with the date; owners are told they can
  undo it.
- Signing in with the right password to a deleted organization answers 409
  with `detail.code == "organization_deleted"`, the organization's name, the
  date, and `can_restore`. The sign-in page shows this and, for an owner, a
  button.
- `POST /auth/restore-organization` {email, password} restores every deleted
  organization that person owns and that has not been removed yet. It takes
  the credentials itself because nobody can be signed in to a deleted
  organization. It does not sign anyone in.

### Removal for good

`purge_organizations` in `app/tasks/maintenance.py` removes organizations
whose `purge_after` has passed: the stored copy of every file, then the
organization row, and with it everything that belongs to it (every such table
deletes with its organization). People's accounts stay. If a stored file
cannot be removed, the organization is left for the next run.

It runs with the daily file purge, which does nothing unless
`PURGE_DELETED_FILES` is on. By hand:

    python -m app.tasks.maintenance            # what would be removed
    python -m app.tasks.maintenance --purge    # remove it

## Handing over ownership

`POST /organizations/transfer-ownership` {member_id, password}, owners only.
The chosen active member becomes an owner and the caller becomes an admin, in
one step. (An owner can also make someone else an owner from the team page and
stay an owner.)

## Retention

`PATCH /organizations/current` {retention_days}: 7 to 365, or 0 to go back to
the installation's default (`SOFT_DELETE_RETENTION_DAYS`, 90). Owners and
admins. The file purge holds each organization to its own number.
`GET /organizations` returns `retention_days`, `retention_is_default` and
`deletion_wait_days` for the screen.

## Export

`GET /organizations/current/export`, owners and admins (`org:export`). One zip:

- `organization.json`, `projects.json`, `submissions.json`, `files.json`,
  `analysis_runs.json`, `findings.json`, `decisions.json`, `regulations.json`,
  `rulesets.json`, `audit_log.json`: the rows as they are, minus where files
  sit in storage.
- `findings.csv`: the findings as a table.
- `files/<project>/<submission>/<name>`: the drawings and documents;
  `regulations/<name>`: the organization's own regulation files.
- `README.txt`: what is inside, and any file that could not be read.

Deleted submissions and files are left out, and so are rendered PDF reports
(they can be produced again). The export is recorded as `org.exported`.

## Screens

- `/profile`: account details, change password, sessions, notification
  choices, delete account.
- `/settings/organization` (linked from the team page): retention, export,
  hand over ownership, delete the organization.
- `/auth/login`: the deleted-organization notice and the restore button.
- `/privacy` and `/terms`: public, in both languages. **Drafts**, marked as
  such on the page. The privacy notice states what the product does today; if
  the product changes (a new outside service, a different retention), change
  `apps/web/src/app/privacy/messages.ts` with it.

## Not done

Two-step verification, changing one's own name or email address, the real
network address in the session list, and a background job for large exports.
See [tech-debt.md](tech-debt.md).
