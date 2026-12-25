"""
A revised submission: after a reviewer asks for changes, drawings are replaced
by their revisions and analysed again, and the new run is read against the
review before it.
"""
import pytest

pytest.importorskip("ezdxf")
from tests.conftest import CASE_PLAN                                    # noqa: E402
from tests.test_api_flow import analyse as _analyse, regulation         # noqa: E402,F401

REVIEW = "/api/v1/feedback/runs/{}/review"
NARROW = "RO-ACC-100"           # door U2 is narrower than 0.80 m
RATINGS = "RO-FIRE-032"         # the fire resistance ratings on the plan, which a wider door does not change


def analyse(world, outside):
    """Fixed rules only, so the same drawing always gives the same findings."""
    return _analyse(world, outside, check_types=["fire_safety", "accessibility"])


def revised_plan(tmp_path, name="plan-parter.dxf", **changes):
    """The test plan again, with door U2 widened unless told otherwise."""
    from evals.drawings import build
    doors = [{"tag": "U1", "width": 0.9, "height": 2.1, "count": 2}, {"tag": "U2", "width": 0.9, "height": 2.1}]
    case = {**CASE_PLAN, "name": name, "doors": doors, **changes}
    with open(build(case, str(tmp_path / "revised.dxf")), "rb") as f:
        return f.read()


def upload(account, world, content, name="plan-parter.dxf", **data):
    return account.post("/api/v1/files/upload", files={"file": (name, content, "application/dxf")},
                        data={"submission_id": world.submission_id, **data})


def rule_of(finding):
    return ((finding.get("metadata") or {}).get("rule") or {}).get("id")


def reviewed(world, outside, reviewer, outcome="changes_requested"):
    """A first analysis, reviewed: the narrow door confirmed, one finding dismissed, the rest confirmed."""
    run, findings = analyse(world, outside)
    narrow = next(f for f in findings if rule_of(f) == NARROW)
    dismissed = next(f for f in findings if rule_of(f) == RATINGS)
    for f in findings:
        action = "reject" if f["id"] == dismissed["id"] else "accept"
        note = {"reject": "Not relevant for this building.", "accept": "Measured: too narrow."}[action]
        done = reviewer.post("/api/v1/feedback/feedback", json={"finding_id": f["id"], "action": action, "notes": note})
        assert done.status_code == 201, done.text
    assert reviewer.post(REVIEW.format(run["id"]), json={"outcome": outcome, "note": "Widen door U2."}).status_code == 200
    return run, findings, narrow, dismissed


def submission(world):
    return world.owner.get(f"/api/v1/submissions/{world.submission_id}").json()


def test_a_revision_replaces_a_drawing_and_keeps_the_one_before(world, tmp_path, plan_bytes, db, outside):
    from app.models import AuditLog, File
    again = upload(world.owner, world, plan_bytes, replaces=world.file_id)
    assert again.status_code == 409 and "nothing has changed" in again.json()["detail"]

    new = upload(world.owner, world, revised_plan(tmp_path), "plan-parter rev B.dxf", replaces=world.file_id)
    assert new.status_code in (200, 201), new.text
    assert new.json()["replaces_id"] == world.file_id and new.json()["revision"] == 2
    outside.run("process_cad_file")

    listed = world.owner.get("/api/v1/files", params={"submission_id": world.submission_id}).json()
    assert [(f["filename"], f["revision"]) for f in listed] == [("plan-parter rev B.dxf", 2)]
    old = db.query(File).filter(File.id == world.file_id).one()
    assert old.is_deleted is True and old.deleted_at is not None            # kept, as a deleted file is
    record = db.query(AuditLog).filter(AuditLog.action == "file.replaced").one()
    assert record.details["replaces"] == "plan-parter.dxf" and record.details["revision"] == 2

    third = upload(world.owner, world, revised_plan(tmp_path, stairs=[{"width": 1.4, "tread": 0.3}]), replaces=new.json()["id"])
    assert third.json()["revision"] == 3
    # the file already replaced cannot be replaced again
    assert upload(world.owner, world, revised_plan(tmp_path), replaces=world.file_id).status_code == 404


def test_a_revision_replaces_only_a_file_of_its_own_submission(world, signup, member, tmp_path):
    content = revised_plan(tmp_path)
    other = world.owner.post("/api/v1/submissions", json={"name": "Faza PT", "project_id": world.project_id}).json()
    elsewhere = world.owner.post("/api/v1/files/upload", files={"file": ("plan.dxf", content, "application/dxf")},
                                 data={"submission_id": other["id"], "replaces": world.file_id})
    assert elsewhere.status_code == 400
    assert upload(world.owner, world, content, replaces="not-an-id").status_code == 422
    assert upload(member(world.owner, "viewer"), world, content, replaces=world.file_id).status_code == 403
    stranger = signup("Atelier Beta")
    theirs = stranger.post("/api/v1/projects", json={"name": "Altul"}).json()
    sub = stranger.post("/api/v1/submissions", json={"name": "S", "project_id": theirs["id"]}).json()
    outside_org = stranger.post("/api/v1/files/upload", files={"file": ("plan.dxf", content, "application/dxf")},
                                data={"submission_id": sub["id"], "replaces": world.file_id})
    assert outside_org.status_code == 404
    files = world.owner.get("/api/v1/files", params={"submission_id": world.submission_id}).json()
    assert [f["id"] for f in files] == [world.file_id]                      # nothing was replaced


def test_the_submission_says_what_its_submitter_has_to_do_next(world, outside, regulation, member, tmp_path):
    assert submission(world)["review"] is None
    reviewer = member(world.owner, "reviewer")
    run, *_ = reviewed(world, outside, reviewer)
    state = submission(world)["review"]
    assert state["outcome"] == "changes_requested" and state["note"] == "Widen door U2." and state["by"] == "Reviewer"
    assert (state["next"], state["files_revised"], state["analysed_since"], state["run_id"]) == ("revise", False, False, run["id"])
    listed = world.owner.get("/api/v1/submissions").json()
    assert next(s for s in listed if s["id"] == world.submission_id)["review"]["next"] == "revise"

    upload(world.owner, world, revised_plan(tmp_path), replaces=world.file_id)
    outside.run("process_cad_file")
    assert submission(world)["review"]["next"] == "analyse" and submission(world)["review"]["files_revised"] is True

    analyse(world, outside)
    state = submission(world)["review"]
    assert state["next"] is None and state["analysed_since"] is True and state["outcome"] == "changes_requested"


def test_a_revised_drawing_resolves_what_it_fixed_and_the_rest_is_decided_again(world, outside, regulation, member, tmp_path):
    reviewer = member(world.owner, "reviewer")
    first, before, narrow, dismissed = reviewed(world, outside, reviewer)
    assert world.owner.get(f"/api/v1/analysis/runs/{first['id']}/revision").json() == {"baseline": None}

    new = upload(world.owner, world, revised_plan(tmp_path), "plan-parter rev B.dxf", replaces=world.file_id)
    outside.run("process_cad_file")
    second, after = analyse(world, outside)
    assert NARROW not in {rule_of(f) for f in after}                       # the door was widened

    result = world.owner.get(f"/api/v1/analysis/runs/{second['id']}/revision").json()
    assert result["baseline"]["run_id"] == first["id"] and result["baseline"]["outcome"] == "changes_requested"
    assert result["files"] == [{"name": "plan-parter rev B.dxf", "change": "revised", "was": "plan-parter.dxf"}]
    assert [f["rule"] for f in result["resolved"]] == [NARROW] and result["resolved"][0]["status"] == "accepted"
    assert result["summary"]["resolved_confirmed"] == 1 and result["summary"]["carried"] == 0
    # the drawing has a new name, and its findings are still matched with the earlier ones
    assert [(f["rule"], f["drawing_changed"], f["carried"]) for f in result["dismissed_again"]] == [(RATINGS, True, False)]
    assert result["still_open"] == [] and result["new"] == []

    # on a revised drawing nothing is decided for the reviewer; each finding says what was decided before
    assert {f["status"] for f in after} == {"pending"}
    again = next(f for f in after if rule_of(f) == rule_of(dismissed))
    earlier = again["metadata"]["earlier"]
    assert (earlier["status"], earlier["by"], earlier["note"]) == ("rejected", "Reviewer", "Not relevant for this building.")
    assert earlier["drawing_changed"] is True and earlier["carried"] is False and earlier["finding_id"] == dismissed["id"]
    assert new.json()["revision"] == 2


def test_decisions_made_on_a_drawing_that_has_not_changed_are_carried_over(world, outside, regulation, member, db):
    from app.models import AuditLog
    reviewer = member(world.owner, "reviewer")
    first, before, narrow, dismissed = reviewed(world, outside, reviewer)

    second, after = analyse(world, outside)                                # the same drawing, analysed again
    assert sorted(f["status"] for f in after) == sorted(f["status"] for f in world.owner.get(
        f"/api/v1/analysis/submissions/{world.submission_id}/findings", params={"analysis_run_id": first["id"]}).json())
    carried = next(f for f in after if rule_of(f) == NARROW)
    assert carried["status"] == "accepted" and carried["metadata"]["earlier"]["carried"] is True
    entry = carried["reviews"][-1]
    assert entry["action"] == "accept" and entry["by"] == "Reviewer"
    assert entry["notes"].startswith("Carried over from the review completed on ") and entry["notes"].endswith("Measured: too narrow.")
    assert next(f for f in after if rule_of(f) == rule_of(dismissed))["status"] == "rejected"

    state = world.owner.get(f"/api/v1/analysis/runs/{second['id']}").json()["review"]
    assert state["pending"] == 0 and state["complete"] is False            # the reviewer still completes the review
    result = world.owner.get(f"/api/v1/analysis/runs/{second['id']}/revision").json()
    assert result["summary"]["carried"] == len(after) and result["resolved"] == [] and result["new"] == []
    assert result["files"] == [{"name": "plan-parter.dxf", "change": "unchanged", "was": None}]
    record = db.query(AuditLog).filter(AuditLog.action == "analysis.completed").order_by(AuditLog.created_at.desc()).first()
    assert record.details["against_review"]["carried"] == len(after)

    # a carried decision can be changed like any other
    assert reviewer.put(f"/api/v1/feedback/findings/{carried['id']}/status", json={"status": "pending"}).status_code == 200


def test_a_run_is_measured_against_the_last_completed_review_not_the_last_run(world, outside, regulation, member):
    reviewer = member(world.owner, "reviewer")
    first, *_ = reviewed(world, outside, reviewer)
    second, _ = analyse(world, outside)                                    # never reviewed
    third, after = analyse(world, outside)
    result = world.owner.get(f"/api/v1/analysis/runs/{third['id']}/revision").json()
    assert result["baseline"]["run_id"] == first["id"]
    assert {f["status"] for f in after} <= {"accepted", "rejected"}


def test_the_report_of_a_revision_says_what_it_did_to_the_earlier_findings(world, outside, regulation, member, tmp_path):
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("reportlab")
    reviewer = member(world.owner, "reviewer")
    reviewed(world, outside, reviewer)
    upload(world.owner, world, revised_plan(tmp_path), "plan-parter rev B.dxf", replaces=world.file_id)
    outside.run("process_cad_file")
    second, _ = analyse(world, outside)
    pdf = world.owner.get(f"/api/v1/reports/{second['id']}/download")
    assert pdf.status_code == 200, pdf.text[:300]
    text = " ".join("".join(page.get_text() for page in fitz.open(stream=pdf.content, filetype="pdf")).split())
    for expected in ("Since the previous review", "by Reviewer asked for changes", "Revised, replaces plan-parter.dxf",
                     "Resolved: no longer reported (1)", "Doors narrower than 0.80 m",
                     "Earlier review: Dismissed, reported again after the drawing was revised"):
        assert expected in text, expected


def test_another_organization_cannot_read_a_runs_revision(world, signup):
    assert signup("Atelier Beta").get(f"/api/v1/analysis/runs/{world.run_id}/revision").status_code == 404


def test_a_confirmed_finding_the_revision_did_not_fix_is_still_open(world, outside, regulation, member, tmp_path):
    reviewer = member(world.owner, "reviewer")
    reviewed(world, outside, reviewer)
    unfixed = revised_plan(tmp_path, doors=CASE_PLAN["doors"], stairs=[{"width": 1.4, "tread": 0.3}])   # the door as it was
    upload(world.owner, world, unfixed, replaces=world.file_id)
    outside.run("process_cad_file")
    second, after = analyse(world, outside)

    result = world.owner.get(f"/api/v1/analysis/runs/{second['id']}/revision").json()
    assert [(f["rule"], f["earlier_status"], f["drawing_changed"]) for f in result["still_open"]] == [(NARROW, "accepted", True)]
    assert result["resolved"] == [] and result["summary"]["still_open"] == 1
    again = next(f for f in after if rule_of(f) == NARROW)
    assert again["status"] == "pending" and again["metadata"]["earlier"]["note"] == "Measured: too narrow."
