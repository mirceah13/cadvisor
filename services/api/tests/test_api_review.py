"""
The review workflow: a reviewer is asked to look at a submission, decides on
each finding, people comment, and the right people hear about it by email.
"""
from tests.test_api_flow import analyse, regulation  # noqa: F401

FINDINGS = "/api/v1/analysis/submissions/{}/findings"


def findings(world, account=None):
    return (account or world.owner).get(FINDINGS.format(world.submission_id), params={"analysis_run_id": world.run_id}).json()


def test_a_finding_carries_what_reviewers_decided_and_said(world, member):
    reviewer = member(world.owner, "reviewer")
    assert findings(world)[0]["reviews"] == []

    asked = reviewer.post("/api/v1/feedback/feedback", json={
        "finding_id": world.finding_id, "action": "needs_info", "notes": "Which door is U2?"})
    assert asked.status_code == 201, asked.text
    answered = world.owner.post(f"/api/v1/feedback/findings/{world.finding_id}/comments", json={"text": "The stair door."})
    assert answered.status_code == 201 and answered.json()["finding_status"] == "needs_info"   # a comment decides nothing
    accepted = reviewer.post("/api/v1/feedback/feedback", json={"finding_id": world.finding_id, "action": "accept"})
    assert accepted.status_code == 201

    finding = next(f for f in findings(world) if f["id"] == world.finding_id)
    assert finding["status"] == "accepted"
    assert [(r["action"], r["notes"]) for r in finding["reviews"]] == [
        ("needs_info", "Which door is U2?"), ("comment", "The stair door."), ("accept", None)]
    assert finding["reviews"][0]["by"] == "Reviewer" and finding["reviews"][1]["by_id"] == world.owner.user["id"]
    assert all(r["at"] for r in finding["reviews"])


def test_who_may_comment_and_who_may_decide(world, member):
    contributor, viewer = member(world.owner, "contributor"), member(world.owner, "viewer")
    comments = f"/api/v1/feedback/findings/{world.finding_id}/comments"
    assert contributor.post(comments, json={"text": "Fixed in revision B."}).status_code == 201
    assert viewer.post(comments, json={"text": "me too"}).status_code == 403
    assert contributor.post(comments, json={"text": "   "}).status_code in (400, 422)
    decide = {"finding_id": world.finding_id, "action": "accept"}
    assert contributor.post("/api/v1/feedback/feedback", json=decide).status_code == 403
    # a comment through the review endpoint needs text too, and is recorded as a comment
    reviewer = member(world.owner, "reviewer")
    assert reviewer.post("/api/v1/feedback/feedback", json={"finding_id": world.finding_id, "action": "comment"}).status_code == 400
    assert next(f for f in findings(world) if f["id"] == world.finding_id)["status"] == "pending"


def test_a_comment_is_in_the_audit_trail(world, db):
    from app.models import AuditLog
    world.owner.post(f"/api/v1/feedback/findings/{world.finding_id}/comments", json={"text": "See sheet A.05."})
    record = db.query(AuditLog).filter(AuditLog.action == "finding.commented").one()
    assert record.details["comment"] == "See sheet A.05." and str(record.resource_id) == world.finding_id


def test_a_reviewer_is_assigned_told_by_email_and_can_find_their_work(world, member, outside, db):
    from app.models import AuditLog
    reviewer, contributor = member(world.owner, "reviewer"), member(world.owner, "contributor")
    url = f"/api/v1/submissions/{world.submission_id}/reviewer"
    assert world.owner.get(f"/api/v1/submissions/{world.submission_id}").json()["reviewer_id"] is None

    # only someone who may review can be asked, and only by someone who may review
    assert world.owner.put(url, json={"reviewer_id": contributor.user["id"]}).status_code == 400
    assert contributor.put(url, json={"reviewer_id": reviewer.user["id"]}).status_code == 403
    assert world.owner.put(url, json={"reviewer_id": "00000000-0000-0000-0000-000000000000"}).status_code == 400

    sent = len(outside.emails)
    assigned = world.owner.put(url, json={"reviewer_id": reviewer.user["id"]})
    assert assigned.status_code == 200 and assigned.json()["reviewer_name"] == "Reviewer"
    assert len(outside.emails) == sent + 1
    mail = outside.emails[-1]
    assert mail["to"] == reviewer.email and "Review requested: Faza DTAC" in mail["subject"]
    assert f"/submissions/{world.submission_id}" in mail["html"] and "Bloc A" in mail["html"]

    shown = world.owner.get(f"/api/v1/submissions/{world.submission_id}").json()
    assert shown["reviewer_id"] == reviewer.user["id"] and shown["reviewer_name"] == "Reviewer"
    assert [s["id"] for s in reviewer.get("/api/v1/submissions", params={"assigned_to_me": True}).json()] == [world.submission_id]
    assert world.owner.get("/api/v1/submissions", params={"assigned_to_me": True}).json() == []
    assert db.query(AuditLog).filter(AuditLog.action == "submission.reviewer_assigned").one().details["reviewer"] == "Reviewer"

    # the same person again, or taking it oneself: no email
    world.owner.put(url, json={"reviewer_id": reviewer.user["id"]})
    reviewer.put(url, json={"reviewer_id": reviewer.user["id"]})
    assert len(outside.emails) == sent + 1
    assert world.owner.put(url, json={"reviewer_id": None}).json() == {"reviewer_id": None, "reviewer_name": None}


def test_the_assignment_email_is_in_the_reviewers_language(world, member, outside):
    reviewer = member(world.owner, "reviewer")
    reviewer.put("/api/v1/auth/me/language", json={"language": "ro"})
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": reviewer.user["id"]})
    assert outside.emails[-1]["subject"] == "Verificare solicitată: Faza DTAC" and 'lang="ro"' in outside.emails[-1]["html"]


def test_whoever_started_a_run_and_the_reviewer_hear_when_it_finishes(world, member, outside, regulation):
    reviewer = member(world.owner, "reviewer")
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": reviewer.user["id"]})
    sent = len(outside.emails)
    run, found = analyse(world, outside)

    mails = outside.emails[sent:]
    assert sorted(m["to"] for m in mails) == sorted([world.owner.email, reviewer.email])
    for mail in mails:
        assert mail["subject"] == "Analysis finished: Faza DTAC"
        assert f"<strong>{len(found)}</strong> findings" in mail["html"]
        assert f"/submissions/{world.submission_id}/analysis/{run['id']}" in mail["html"]


def test_one_person_who_is_both_gets_one_email_and_a_broken_mail_server_breaks_nothing(world, outside, regulation, monkeypatch):
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": world.owner.user["id"]})
    sent = len(outside.emails)
    analyse(world, outside)
    assert [m["to"] for m in outside.emails[sent:]] == [world.owner.email]

    from app.core import email

    async def down(*args, **kwargs):
        raise OSError("mail server down")
    monkeypatch.setattr(email, "send_email", down)
    run, _ = analyse(world, outside)
    assert run["status"] == "completed"


def test_the_first_run_checklist_follows_what_the_organization_has(world, signup, member):
    fresh = signup("Atelier Nou").get("/api/v1/dashboard/onboarding").json()
    assert [s["done"] for s in fresh["steps"]] == [False] * 5 and fresh["next"] == "regulation"
    assert fresh["complete"] is False and fresh["submission_id"] is None and fresh["run_id"] is None

    seeded = world.owner.get("/api/v1/dashboard/onboarding").json()
    done = {s["key"]: s["done"] for s in seeded["steps"]}
    assert done["project"] and done["drawing"] and done["analysis"] and not done["review"]
    assert seeded["submission_id"] == world.submission_id and seeded["run_id"] == world.run_id

    reviewer = member(world.owner, "reviewer")
    reviewer.post("/api/v1/feedback/feedback", json={"finding_id": world.finding_id, "action": "accept"})
    after = world.owner.get("/api/v1/dashboard/onboarding").json()
    assert {s["key"]: s["done"] for s in after["steps"]}["review"] is True
    assert after["complete"] == done["regulation"]          # everything else is done


# --- completing a review -----------------------------------------------------------------------------

REVIEW = "/api/v1/feedback/runs/{}/review"


def decide(account, finding_id, action, **more):
    return account.post("/api/v1/feedback/feedback", json={"finding_id": finding_id, "action": action, **more})


def other_finding(world):
    return next(f["id"] for f in findings(world) if f["id"] != world.finding_id)


def test_a_run_shows_how_far_its_review_is(world, member):
    reviewer = member(world.owner, "reviewer")
    run = world.owner.get(f"/api/v1/analysis/runs/{world.run_id}").json()
    assert run["review"] == {"total": 2, "decided": 0, "pending": 2, "needs_info": 0, "accepted": 0, "rejected": 0,
                             "outcome": None, "complete": False, "can_approve": False, "can_request_changes": False}
    decide(reviewer, world.finding_id, "needs_info", notes="Which door?")
    decide(reviewer, other_finding(world), "reject")
    state = reviewer.get(REVIEW.format(world.run_id)).json()
    assert (state["decided"], state["pending"], state["needs_info"], state["rejected"]) == (1, 0, 1, 1)
    # a finding waiting for information stops an approval, not a request for changes
    assert state["can_approve"] is False and state["can_request_changes"] is True
    listed = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/runs").json()[0]
    assert listed["review"]["needs_info"] == 1


def test_a_review_is_completed_only_when_every_finding_has_a_decision(world, member, db):
    from app.models import AuditLog
    reviewer, contributor = member(world.owner, "reviewer"), member(world.owner, "contributor")
    url = REVIEW.format(world.run_id)
    early = reviewer.post(url, json={"outcome": "changes_requested"})
    assert early.status_code == 409 and "2 finding(s) are still waiting" in early.json()["detail"]
    decide(reviewer, world.finding_id, "accept")
    decide(reviewer, other_finding(world), "reject")
    assert contributor.post(url, json={"outcome": "approved"}).status_code == 403
    assert reviewer.post(url, json={"outcome": "maybe"}).status_code == 409

    done = reviewer.post(url, json={"outcome": "changes_requested", "note": "  Widen door U2.  "})
    assert done.status_code == 200, done.text
    state = done.json()
    assert state["complete"] is True and state["outcome"] == "changes_requested" and state["by"] == "Reviewer"
    assert state["note"] == "Widen door U2." and state["at"]
    assert reviewer.post(url, json={"outcome": "approved"}).status_code == 409           # already complete
    record = db.query(AuditLog).filter(AuditLog.action == "review.completed").one()
    assert record.details["outcome"] == "changes_requested" and record.details["accepted"] == 1
    assert world.owner.get(f"/api/v1/analysis/runs/{world.run_id}").json()["review"]["outcome"] == "changes_requested"


def test_decisions_are_closed_once_the_review_is_complete_and_open_again_when_it_is_reopened(world, member, db):
    from app.models import AuditLog
    reviewer, contributor = member(world.owner, "reviewer"), member(world.owner, "contributor")
    second = other_finding(world)
    decide(reviewer, world.finding_id, "accept")
    decide(reviewer, second, "accept")
    url = REVIEW.format(world.run_id)
    assert reviewer.post(url, json={"outcome": "approved"}).status_code == 200

    closed = decide(reviewer, world.finding_id, "reject")
    assert closed.status_code == 409 and "Reopen" in closed.json()["detail"]
    assert reviewer.put(f"/api/v1/feedback/findings/{second}/status", json={"status": "rejected"}).status_code == 409
    assert reviewer.post("/api/v1/feedback/findings/bulk-update",
                         json={"finding_ids": [second], "status": "rejected"}).status_code == 409
    assert reviewer.patch(f"/api/v1/analysis/findings/{second}", json={"status": "rejected"}).status_code == 409
    # people can still talk about a finding
    assert contributor.post(f"/api/v1/feedback/findings/{second}/comments", json={"text": "Noted."}).status_code == 201
    assert {f["status"] for f in findings(world)} == {"accepted"}

    assert contributor.delete(url).status_code == 403
    reopened = reviewer.delete(url)
    assert reopened.status_code == 200 and reopened.json()["complete"] is False and reopened.json()["outcome"] is None
    assert reviewer.delete(url).status_code == 409
    assert decide(reviewer, world.finding_id, "reject").status_code == 201
    assert db.query(AuditLog).filter(AuditLog.action == "review.reopened").one().details["outcome"] == "approved"


def test_another_organization_cannot_see_or_complete_the_review(world, signup):
    stranger = signup("Atelier Beta")
    url = REVIEW.format(world.run_id)
    assert stranger.get(url).status_code == 404
    assert stranger.post(url, json={"outcome": "approved"}).status_code == 404
    assert stranger.delete(url).status_code == 404


# --- who hears about it -------------------------------------------------------------------------------

def test_a_comment_reaches_the_people_involved_and_not_its_author(world, member, outside):
    reviewer, contributor, viewer = member(world.owner, "reviewer"), member(world.owner, "contributor"), member(world.owner, "viewer")
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": reviewer.user["id"]})
    comments = f"/api/v1/feedback/findings/{world.finding_id}/comments"

    sent = len(outside.emails)
    contributor.post(comments, json={"text": "Door U2 is <b>not</b> on the escape route."})
    mails = outside.emails[sent:]
    # the owner prepared the submission, the reviewer reviews it; the viewer has no part in it
    assert sorted(m["to"] for m in mails) == sorted([world.owner.email, reviewer.email])
    mail = mails[0]
    assert mail["subject"] == "New comment: Faza DTAC" and "Contributor</strong> commented" in mail["html"]
    assert "Escape door U2 is narrower than one flow unit" in mail["html"]
    assert "&lt;b&gt;not&lt;/b&gt;" in mail["html"] and "<b>not</b>" not in mail["html"]
    assert f"/submissions/{world.submission_id}/analysis/{world.run_id}?finding={world.finding_id}" in mail["html"]

    # someone who wrote on the finding hears about what follows
    sent = len(outside.emails)
    world.owner.post(comments, json={"text": "Agreed."})
    assert sorted(m["to"] for m in outside.emails[sent:]) == sorted([contributor.email, reviewer.email])


def test_a_request_for_information_is_sent_as_a_question_and_a_plain_decision_is_not_sent(world, member, outside):
    reviewer = member(world.owner, "reviewer")
    reviewer.put("/api/v1/auth/me/language", json={"language": "ro"})
    world.owner.put("/api/v1/auth/me/language", json={"language": "ro"})
    sent = len(outside.emails)
    decide(reviewer, world.finding_id, "needs_info", notes="Care ușă este U2?")
    (mail,) = outside.emails[sent:]
    assert mail["to"] == world.owner.email and mail["subject"] == "Informații solicitate: Faza DTAC"
    assert "Care ușă este U2?" in mail["html"] and 'lang="ro"' in mail["html"]
    assert "Escape door U2 is narrower than one flow unit" in mail["html"]    # the finding it is about

    sent = len(outside.emails)
    decide(reviewer, world.finding_id, "accept")
    decide(reviewer, other_finding(world), "reject", notes="Not relevant here.")
    assert outside.emails[sent:] == []


def test_the_outcome_of_a_review_is_sent_to_those_who_prepared_the_submission(world, member, outside, monkeypatch):
    reviewer = member(world.owner, "reviewer")
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": reviewer.user["id"]})
    decide(reviewer, world.finding_id, "accept")
    decide(reviewer, other_finding(world), "reject")
    sent = len(outside.emails)
    reviewer.post(REVIEW.format(world.run_id), json={"outcome": "changes_requested", "note": "Widen door U2."})
    (mail,) = outside.emails[sent:]
    assert mail["to"] == world.owner.email and mail["subject"] == "Review complete, changes needed: Faza DTAC"
    assert "Of 2 findings, 1 were confirmed, 1 dismissed and 0 wait for information." in mail["html"]
    assert "Widen door U2." in mail["html"] and f"/analysis/{world.run_id}" in mail["html"]

    # a mail server that is down does not undo the review
    from app.core import email

    async def down(*args, **kwargs):
        raise OSError("mail server down")
    monkeypatch.setattr(email, "send_email", down)
    reviewer.delete(REVIEW.format(world.run_id))
    again = reviewer.post(REVIEW.format(world.run_id), json={"outcome": "approved"})
    assert again.status_code == 200 and again.json()["complete"] is True


def test_a_reviewer_sees_their_queue_with_what_is_waiting_first(world, member):
    reviewer = member(world.owner, "reviewer")
    assert reviewer.get("/api/v1/dashboard/reviews").json() == {"waiting": 0, "reviews": []}
    world.owner.put(f"/api/v1/submissions/{world.submission_id}/reviewer", json={"reviewer_id": reviewer.user["id"]})
    empty = world.owner.post("/api/v1/submissions", json={"name": "Faza PT", "project_id": world.project_id}).json()
    world.owner.put(f"/api/v1/submissions/{empty['id']}/reviewer", json={"reviewer_id": reviewer.user["id"]})

    queue = reviewer.get("/api/v1/dashboard/reviews").json()
    assert queue["waiting"] == 1
    assert [(r["submission"], r["status"]) for r in queue["reviews"]] == [("Faza DTAC", "waiting"), ("Faza PT", "no_analysis")]
    first = queue["reviews"][0]
    assert first["project"] == "Bloc A" and first["run_id"] == world.run_id and first["review"]["pending"] == 2
    assert world.owner.get("/api/v1/dashboard/reviews").json()["reviews"] == []

    decide(reviewer, world.finding_id, "accept")
    decide(reviewer, other_finding(world), "accept")
    reviewer.post(REVIEW.format(world.run_id), json={"outcome": "approved"})
    queue = reviewer.get("/api/v1/dashboard/reviews").json()
    assert queue["waiting"] == 0 and [r["status"] for r in queue["reviews"]] == ["no_analysis", "complete"]
