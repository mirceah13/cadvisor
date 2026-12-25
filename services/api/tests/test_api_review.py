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
