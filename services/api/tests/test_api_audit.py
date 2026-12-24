"""
The audit trail: what people do is recorded with who did it, records cannot be
altered, deleted work is kept, and each analysis says what it was given.
"""
import hashlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("ezdxf")

from tests.conftest import PASSWORD  # noqa: E402
from tests.test_api_auth import login, token_in  # noqa: E402
from tests.test_api_flow import analyse, narrow_door, regulation  # noqa: E402,F401


def trail(account, **params):
    response = account.get("/api/v1/audit", params={"limit": 200, **params})
    assert response.status_code == 200, response.text
    return response.json()["entries"]


def actions(account, **params):
    return [e["action"] for e in trail(account, **params)]


def test_the_main_path_leaves_a_record_of_each_step(world, outside, regulation, member, upgrade, db):
    upgrade(world.owner)
    reviewer = member(world.owner, "reviewer")
    run, findings = analyse(world, outside, narrow_door)
    door = findings[0]
    assert reviewer.put(f"/api/v1/feedback/findings/{door['id']}/status",
                        json={"status": "rejected", "comment": "Not an escape door"}).status_code == 200
    assert world.owner.post("/api/v1/reports/generate",
                            json={"analysis_run_id": run["id"], "async_generation": False}).status_code == 200

    entries = trail(world.owner)
    by_action = {e["action"]: e for e in entries}
    for action in ("auth.registered", "file.uploaded", "analysis.started", "analysis.completed",
                   "finding.reviewed", "report.generated"):
        assert action in by_action, f"{action} missing from {sorted(by_action)}"

    review = by_action["finding.reviewed"]
    assert review["actor"] == reviewer.email and review["resource_id"] == door["id"]
    assert review["details"]["changes"]["status"] == {"from": "pending", "to": "rejected"}
    assert review["details"]["comment"] == "Not an escape door"

    done = by_action["analysis.completed"]
    assert done["actor"] == world.owner.email            # the worker's record names who started the run
    assert done["details"]["findings"] == len(findings)
    assert len(by_action["file.uploaded"]["details"]["sha256"]) == 64
    assert len(by_action["report.generated"]["details"]["sha256"]) == 64
    # where the request came from (the test client has a browser name but no address)
    from app.models import AuditLog
    assert db.query(AuditLog).filter(AuditLog.id == by_action["analysis.started"]["id"]).one().user_agent == "testclient"
    assert db.query(AuditLog).filter(AuditLog.id == done["id"]).one().user_agent is None      # written by the worker


def test_edits_record_the_old_and_the_new_value(world):
    assert world.owner.put(f"/api/v1/submissions/{world.submission_id}",
                           json={"declared": {"exits_floor": 2}}).status_code == 200
    assert world.owner.put(f"/api/v1/submissions/{world.submission_id}",
                           json={"declared": {"exits_floor": 3}}).status_code == 200
    latest = trail(world.owner, action="submission.updated")[0]
    assert latest["details"]["changes"] == {"declared.exits_floor": {"from": 2, "to": 3}}
    # saving the same values again is not an edit
    assert world.owner.put(f"/api/v1/submissions/{world.submission_id}",
                           json={"declared": {"exits_floor": 3}}).status_code == 200
    assert len(trail(world.owner, action="submission.updated")) == 2


def test_team_changes_are_recorded(world, member, upgrade):
    upgrade(world.owner)
    viewer = member(world.owner, "viewer")
    row = next(m for m in world.owner.get("/api/v1/organizations/members").json() if m["email"] == viewer.email)
    assert world.owner.patch(f"/api/v1/organizations/members/{row['id']}", json={"role": "reviewer"}).status_code == 200
    assert world.owner.patch(f"/api/v1/organizations/members/{row['id']}", json={"status": "suspended"}).status_code == 200
    assert world.owner.delete(f"/api/v1/organizations/members/{row['id']}").status_code == 204

    members = trail(world.owner, action="member")
    assert [e["action"] for e in members] == ["member.removed", "member.suspended", "member.role_changed"]
    assert all(e["details"]["member"] == viewer.email for e in members)
    assert members[2]["details"]["changes"]["role"] == {"from": "viewer", "to": "reviewer"}


def test_wrong_passwords_and_password_changes_are_recorded_without_the_password(world, client):
    assert login(client, world.owner.email, "Wrong-pass-9!").status_code == 401
    assert login(client, "nobody@example.com", "Wrong-pass-9!").status_code == 401     # no account, no record
    assert world.owner.post("/api/v1/auth/change-password",
                            json={"current_password": PASSWORD, "new_password": "Other-pass-2!"}).status_code == 204
    auth = trail(world.owner, action="auth")
    assert [e["action"] for e in auth][:2] == ["auth.password_changed", "auth.sign_in_failed"]
    assert "pass" not in str([e["details"] for e in auth]).lower()


def test_a_record_cannot_be_changed(world, db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    assert db.execute(text("SELECT count(*) FROM audit_logs")).scalar() > 0
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE audit_logs SET actor_email = 'someone-else@example.com'"))
    db.rollback()
    assert db.execute(text("SELECT count(*) FROM audit_logs WHERE actor_email = 'someone-else@example.com'")).scalar() == 0


def test_there_is_no_way_to_write_or_remove_records_through_the_api(world):
    entry = trail(world.owner)[0]
    for method in ("post", "put", "patch", "delete"):
        assert world.owner.request(method, "/api/v1/audit").status_code == 405
        assert world.owner.request(method, f"/api/v1/audit/{entry['id']}").status_code in (404, 405)


def test_only_admins_and_owners_read_the_organization_trail(world, member, upgrade, signup):
    upgrade(world.owner)
    for role, allowed in (("viewer", False), ("contributor", False), ("reviewer", False), ("admin", True)):
        person = member(world.owner, role)
        assert person.get("/api/v1/audit").status_code == (200 if allowed else 403), role
        assert person.get("/api/v1/audit/export").status_code == (200 if allowed else 403), role
        # everyone who can open a submission can read its history, without addresses
        history = person.get(f"/api/v1/audit/submissions/{world.submission_id}")
        assert history.status_code == 200, role
        assert history.json()["entries"] and all(e["ip_address"] is None for e in history.json()["entries"])

    stranger = signup("Alt Birou")
    theirs = trail(stranger)
    assert theirs and all(e["actor"] == stranger.email for e in theirs)        # only their own organization
    assert stranger.get(f"/api/v1/audit/submissions/{world.submission_id}").status_code == 404
    assert trail(stranger, submission_id=world.submission_id) == []


def test_the_export_is_a_spreadsheet_that_runs_no_formulas(world, db):
    from app.core import audit
    from app.models import User
    owner = db.query(User).filter(User.email == world.owner.email).one()
    audit.record(db, "project.created", org_id=world.org_id, user=owner, details={"name": '=HYPERLINK("http://x")'})
    audit.record(db, "project.created", org_id=world.org_id, actor_email="=cmd@example.com")
    db.commit()

    export = world.owner.get("/api/v1/audit/export")
    assert export.status_code == 200 and export.headers["content-type"].startswith("text/csv")
    assert "attachment" in export.headers["content-disposition"]
    lines = export.text.splitlines()
    assert lines[0].startswith("when,who,name,action")
    assert len(lines) - 1 == len(trail(world.owner))
    assert "'=cmd@example.com" in export.text
    assert not any(cell.startswith("=") for line in lines for cell in line.split(","))


def test_one_time_tokens_are_stored_hashed(client, signup, outside, db):
    from app.models import User
    account = signup()
    client.post("/api/v1/auth/forgot-password", json={"email": account.email})
    reset = token_in(outside.emails, account.email, "reset-password")
    verify = token_in(outside.emails, account.email, "verify-email")
    user = db.query(User).filter(User.email == account.email).one()
    assert user.password_reset_token == hashlib.sha256(reset.encode()).hexdigest()
    assert user.email_verify_token == hashlib.sha256(verify.encode()).hexdigest()
    # what the database holds does not work as a link
    assert client.post("/api/v1/auth/reset-password",
                       json={"token": user.password_reset_token, "new_password": "Other-pass-2!"}).status_code == 400
    assert client.post("/api/v1/auth/verify-email", json={"token": user.email_verify_token}).status_code == 400


def test_a_deleted_submission_is_kept_but_gone_from_every_screen(world, outside, regulation, db):
    from app.models import AnalysisRun, File, Finding, Submission
    run, findings = analyse(world, outside, narrow_door)
    assert world.owner.delete(f"/api/v1/submissions/{world.submission_id}").status_code in (200, 204)

    s, f, r, g = world.submission_id, world.file_id, run["id"], findings[0]["id"]
    for url in (f"/api/v1/submissions/{s}", f"/api/v1/submissions/{s}/processing-status",
                f"/api/v1/analysis/submissions/{s}/runs", f"/api/v1/analysis/submissions/{s}/findings",
                f"/api/v1/analysis/runs/{r}", f"/api/v1/files/{f}/download", f"/api/v1/drawings/{f}/image",
                f"/api/v1/feedback/findings/{g}/feedback", f"/api/v1/audit/submissions/{s}"):
        assert world.owner.get(url).status_code == 404, url
    assert world.owner.put(f"/api/v1/feedback/findings/{g}/status", json={"status": "accepted"}).status_code == 404
    assert world.owner.post("/api/v1/analysis/start", json={"submission_id": s}).status_code == 404
    assert world.owner.post("/api/v1/reports/generate",
                            json={"analysis_run_id": r, "async_generation": False}).status_code == 404
    assert "Faza DTAC" not in world.owner.get("/api/v1/submissions").text
    assert "Faza DTAC" not in world.owner.get("/api/v1/dashboard/stats").text

    db.expire_all()
    assert db.query(Submission).filter(Submission.id == s).one().is_deleted is True
    assert db.query(File).filter(File.id == f).one().is_deleted is True
    assert db.query(AnalysisRun).filter(AnalysisRun.id == r).count() == 1
    assert db.query(Finding).filter(Finding.analysis_run_id == r).count() == len(findings)

    deleted = trail(world.owner, action="submission.deleted")[0]
    assert deleted["details"] == {"name": "Faza DTAC", "files": 1, "analysis_runs": 2}   # the fixture's run and this one
    assert trail(world.owner, submission_id=s)                 # admins can still read what happened to it


def test_a_teammate_can_edit_a_submission_someone_else_created(world, member, upgrade, signup):
    upgrade(world.owner)
    contributor = member(world.owner, "contributor")
    saved = contributor.put(f"/api/v1/submissions/{world.submission_id}", json={"name": "Faza DTAC rev. B"})
    assert saved.status_code == 200, saved.text
    assert member(world.owner, "viewer").put(f"/api/v1/submissions/{world.submission_id}",
                                             json={"name": "x"}).status_code == 403
    assert signup("Alt Birou").put(f"/api/v1/submissions/{world.submission_id}", json={"name": "x"}).status_code == 404


def test_a_run_says_what_it_was_given_and_when_it_is_out_of_date(world, outside, regulation):
    world.owner.put(f"/api/v1/submissions/{world.submission_id}", json={"declared": {"exits_floor": 2}})
    run, _ = analyse(world, outside, narrow_door)

    assert run["started_by"] == world.owner.email and run["outdated"] == []
    used = run["inputs"]
    assert [f["name"] for f in used["files"]] == ["plan-parter.dxf"] and len(used["files"][0]["sha256"]) == 64
    assert used["declared"]["exits_floor"] == 2
    assert used["rulebooks"] and all(b["version"] for b in used["rulebooks"])
    assert [r["title"] for r in used["regulations"]] == ["P 118 (test)"] and used["regulations"][0]["excerpts"] == 1
    assert used["prompt_version"]

    world.owner.put(f"/api/v1/submissions/{world.submission_id}", json={"declared": {"exits_floor": 1}})
    assert world.owner.delete(f"/api/v1/files/{world.file_id}").status_code in (200, 204)
    again = world.owner.get(f"/api/v1/analysis/runs/{run['id']}").json()
    assert again["outdated"] == ["plan-parter.dxf was removed after this run",
                                 "The building details changed after this run: exits_floor"]
    assert again["inputs"] == used                              # the record itself does not move


def test_deleting_a_run_records_what_went_with_it(world, outside, regulation, upgrade):
    upgrade(world.owner)
    run, findings = analyse(world, outside, narrow_door)
    world.owner.put(f"/api/v1/feedback/findings/{findings[0]['id']}/status", json={"status": "accepted"})
    assert world.owner.delete(f"/api/v1/analysis/runs/{run['id']}").status_code in (200, 204)
    gone = trail(world.owner, action="analysis.run_deleted")[0]
    assert gone["details"]["findings"] == len(findings) and gone["details"]["reviewed"] == 1
    assert gone["details"]["submission"] == "Faza DTAC"


def test_a_run_is_compared_with_the_one_before_it(world, outside, regulation, member, upgrade, signup):
    upgrade(world.owner)
    first, _ = analyse(world, outside, narrow_door)
    # the fixture's run came before it and holds one finding of its own
    changes = world.owner.get(f"/api/v1/analysis/runs/{first['id']}/changes").json()
    assert changes["against"]["id"] == world.run_id

    second, findings = analyse(world, outside, None)                 # the same input, and the model does not answer
    changes = world.owner.get(f"/api/v1/analysis/runs/{second['id']}/changes").json()
    assert changes["against"]["id"] == first["id"] and changes["number"] == changes["against"]["number"] + 1
    assert changes["inputs_known"] is True and changes["input_changes"] == []
    assert changes["new"] == [] and changes["same"] == len(findings)
    gone = changes["gone"]
    assert [f["title"] for f in gone] == ["Door U2 is narrower than one escape flow"]
    assert gone[0]["source"] == "model" and "vary from run to run" in gone[0]["why"]

    # changing what the next run is given is named as the cause
    world.owner.put(f"/api/v1/submissions/{world.submission_id}", json={"declared": {"exits_floor": 1}})
    third, _ = analyse(world, outside, None)
    changes = world.owner.get(f"/api/v1/analysis/runs/{third['id']}/changes").json()
    assert changes["input_changes"] == ["The building details changed between the two runs: exits_floor"]

    # any earlier run can be named; another submission's or organization's cannot
    chosen = world.owner.get(f"/api/v1/analysis/runs/{third['id']}/changes", params={"against": first["id"]}).json()
    assert chosen["against"]["id"] == first["id"]
    assert world.owner.get(f"/api/v1/analysis/runs/{third['id']}/changes",
                           params={"against": third["id"]}).status_code == 400
    assert member(world.owner, "viewer").get(f"/api/v1/analysis/runs/{third['id']}/changes").status_code == 200
    assert signup("Alt Birou").get(f"/api/v1/analysis/runs/{third['id']}/changes").status_code == 404


def test_a_first_run_has_nothing_to_be_compared_with(world):
    assert world.owner.get(f"/api/v1/analysis/runs/{world.run_id}/changes").json() == {
        "run_id": world.run_id, "against": None}
