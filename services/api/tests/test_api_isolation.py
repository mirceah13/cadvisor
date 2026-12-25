"""
One organization can never read or change another's data.

An outsider (the owner of a second organization, so every role check passes)
calls every route with the first organization's ids. Nothing may answer with
that organization's data, and nothing there may change.
"""
import json
import uuid

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from tests.test_api_access import PUBLIC, routes  # noqa: E402

# A valid body for every write that takes an id in its path, so the request
# reaches the ownership check instead of stopping at validation.
BODIES = {
    ("PUT", "/api/v1/projects/{project_id}"): {"name": "taken over"},
    ("PUT", "/api/v1/submissions/{submission_id}"): {"name": "taken over"},
    ("PATCH", "/api/v1/analysis/findings/{finding_id}"): {"status": "rejected"},
    ("PUT", "/api/v1/feedback/findings/{finding_id}/status"): {"status": "rejected"},
    ("PATCH", "/api/v1/organizations/members/{member_id}"): {"role": "viewer"},
    ("PUT", "/api/v1/submissions/{submission_id}/reviewer"): {"reviewer_id": None},
    ("POST", "/api/v1/feedback/findings/{finding_id}/comments"): {"text": "from outside"},
    ("POST", "/api/v1/feedback/runs/{run_id}/review"): {"outcome": "approved"},
}


def snapshot(db, world):
    """Everything in the first organization an outsider could have changed."""
    from app.models import (AnalysisRun, File, Finding, FindingFeedback, KnowledgeSource, OrgMember,
                            Project, Submission)
    db.expire_all()
    org = uuid.UUID(world.org_id)
    project = db.query(Project).filter(Project.id == world.project_id).one()
    submission = db.query(Submission).filter(Submission.id == world.submission_id).one()
    file = db.query(File).filter(File.id == world.file_id).one()
    finding = db.query(Finding).filter(Finding.id == world.finding_id).one()
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == world.source_id).one()
    return {
        "project": (project.name, project.is_deleted),
        "submission": (submission.name, submission.is_deleted, str(submission.status)),
        "file": (file.is_deleted, file.submission_id),
        "finding": (str(finding.status), finding.statement, str(finding.severity)),
        "source": (source.is_deleted, str(source.status)),
        "members": sorted((str(m.user_id), str(m.role), str(m.status))
                          for m in db.query(OrgMember).filter(OrgMember.org_id == org)),
        "counts": (
            db.query(Project).filter(Project.org_id == org).count(),
            db.query(Submission).filter(Submission.project_id == world.project_id).count(),
            db.query(File).filter(File.org_id == org).count(),
            db.query(AnalysisRun).filter(AnalysisRun.org_id == org).count(),
            db.query(Finding).filter(Finding.analysis_run_id == world.run_id).count(),
            db.query(FindingFeedback).filter(FindingFeedback.finding_id == world.finding_id).count(),
            db.query(KnowledgeSource).filter(KnowledgeSource.org_id == org).count(),
        ),
    }


def leaked(response, world):
    """True if the answer carries anything belonging to the first organization."""
    text = response.text
    secrets = [world.project_id, world.submission_id, world.file_id, world.run_id, world.finding_id,
               world.source_id, world.owner.email, "Bloc A", "Faza DTAC", "plan-parter", "Escape door U2", "P 118 (test)"]
    return [s for s in secrets if s in text]


def test_an_outsider_reaches_nothing_by_id(world, signup, db, outside):
    from app.models import UserSession
    outsider = signup("Atelier Beta")
    invitation = world.owner.post("/api/v1/organizations/invitations", json={"email": "guest@example.com", "role": "viewer"})
    assert invitation.status_code == 201, invitation.text
    ids = {"project_id": world.project_id, "submission_id": world.submission_id, "file_id": world.file_id,
           "run_id": world.run_id, "analysis_run_id": world.run_id, "finding_id": world.finding_id,
           "source_id": world.source_id, "member_id": world.member_id, "invitation_id": invitation.json()["id"],
           "session_id": str(db.query(UserSession).filter(UserSession.user_id == world.owner.user["id"]).first().id)}
    before = snapshot(db, world)
    stored = dict(outside.bucket.objects)
    tasks_before = len(outside.tasks)

    tried = 0
    for route in routes():
        if "{" not in route["path"] or route["key"] in PUBLIC:
            continue
        names = [part[1:-1] for part in route["path"].split("/") if part.startswith("{")]
        if not all(name in ids for name in names):
            assert names in (["limit_type"], ["task_id"]), f"{route['key']}: add its id to this test"
            continue
        path = route["path"]
        for name in names:
            path = path.replace("{" + name + "}", ids[name])
        response = outsider.request(route["method"], path, json=BODIES.get(route["key"]))
        assert response.status_code in (403, 404), (
            f"an outsider got {response.status_code} from {route['method']} {route['path']}: {response.text[:200]}")
        assert not leaked(response, world), f"{route['key']} named another organization's data"
        tried += 1

    assert tried >= 30
    assert snapshot(db, world) == before, "an outsider changed another organization's data"
    assert outside.bucket.objects == stored
    assert len(outside.tasks) == tasks_before, f"an outsider started work: {outside.tasks[tasks_before:]}"


def test_an_outsider_reaches_nothing_by_naming_ids_in_a_request(world, signup, db, outside, plan_bytes):
    outsider = signup("Atelier Beta")
    before = snapshot(db, world)
    tasks_before = len(outside.tasks)
    key = next(iter(outside.bucket.objects))            # the first organization's stored drawing

    attempts = [
        ("POST", "/api/v1/submissions", {"json": {"name": "x", "project_id": world.project_id}}),
        ("POST", "/api/v1/files/upload", {"files": {"file": ("a.dxf", plan_bytes, "application/dxf")},
                                          "data": {"submission_id": world.submission_id}}),
        ("POST", "/api/v1/files/complete-upload", {"json": {"storage_key": key, "filename": "a.dxf",
                                                            "mime_type": "application/dxf", "size": len(plan_bytes)}}),
        ("POST", "/api/v1/analysis/start", {"json": {"submission_id": world.submission_id}}),
        ("POST", "/api/v1/feedback/feedback", {"json": {"finding_id": world.finding_id, "action": "reject"}}),
        ("POST", "/api/v1/feedback/findings/bulk-update", {"json": {"finding_ids": [world.finding_id], "status": "rejected"}}),
        ("POST", "/api/v1/reports/generate", {"json": {"analysis_run_id": world.run_id, "async_generation": False}}),
        ("POST", "/api/v1/reports/batch-generate", {"json": {"analysis_run_ids": [world.run_id]}}),
        ("POST", "/api/v1/kb/sources", {"json": {"title": "x", "source_type": "document", "category": "fire_safety",
                                                 "file_id": world.file_id}}),
        ("POST", "/api/v1/auth/switch-organization", {"json": {"organization_id": world.org_id}}),
        ("GET", f"/api/v1/files?submission_id={world.submission_id}", {}),
        ("GET", f"/api/v1/submissions?project_id={world.project_id}", {}),
        ("GET", f"/api/v1/drawings?submission_id={world.submission_id}", {}),
        ("GET", f"/api/v1/drawings?submission_id={world.submission_id}&file_id={world.file_id}", {}),
        ("GET", f"/api/v1/reports?submission_id={world.submission_id}", {}),
    ]
    for method, path, kwargs in attempts:
        response = outsider.request(method, path, **kwargs)
        assert response.status_code < 500, f"{method} {path}: {response.text[:300]}"
        assert not leaked(response, world), f"{method} {path} named another organization's data: {response.text[:300]}"
        if method == "POST":
            assert response.status_code in (400, 403, 404, 422), (
                f"an outsider got {response.status_code} from {method} {path}: {response.text[:300]}")

    assert snapshot(db, world) == before, "an outsider changed another organization's data"
    assert len(outside.tasks) == tasks_before, f"an outsider started work: {outside.tasks[tasks_before:]}"


def test_lists_and_totals_hold_only_the_callers_own_data(world, signup):
    outsider = signup("Atelier Beta")
    own = outsider.post("/api/v1/projects", json={"name": "Vila B"})
    assert own.status_code in (200, 201)

    seen = 0
    for route in routes():
        if route["method"] != "GET" or "{" in route["path"] or route["key"] in PUBLIC:
            continue
        theirs = outsider.get(route["path"])
        if theirs.status_code == 422:        # needs a query the other test supplies
            continue
        assert theirs.status_code == 200, f"{route['path']}: {theirs.status_code} {theirs.text[:200]}"
        assert not leaked(theirs, world), f"{route['path']} listed another organization's data"
        seen += 1
    assert seen >= 15

    assert "Vila B" in outsider.get("/api/v1/projects").text
    stats = json.dumps(outsider.get("/api/v1/dashboard/stats").json())
    assert "Bloc A" not in stats
    # and the first organization still sees its own
    assert "Bloc A" in world.owner.get("/api/v1/projects").text
    assert "Vila B" not in world.owner.get("/api/v1/projects").text


def test_the_regulation_search_stays_inside_the_organization(world, signup, db):
    from app.models import KBChunk

    db.add(KBChunk(knowledge_source_id=world.source_id, org_id=world.org_id, chunk_index=0,
                   chunk_text="Usile de evacuare au latimea de cel putin 0,90 m.", embedding=[0.1] * 768))
    db.commit()
    outsider = signup("Atelier Beta")
    mine = world.owner.post("/api/v1/kb/search", json={"query": "latimea usilor de evacuare"})
    theirs = outsider.post("/api/v1/kb/search", json={"query": "latimea usilor de evacuare"})
    assert mine.status_code == 200 and theirs.status_code == 200, (mine.text[:300], theirs.text[:300])
    assert "0,90 m" in mine.text
    assert theirs.json()["count"] == 0
