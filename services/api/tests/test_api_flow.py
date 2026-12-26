"""
The product's main path, through the API as the web app uses it: upload a
drawing, read it, analyse it, review the findings, see them on the drawing and
take the report. Background jobs run in the test; the model's answers are scripted.
"""
import re

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("ezdxf")

RULE = "Art. 1 Latimea libera a usilor de evacuare este de cel putin 0,80 m pentru un flux de evacuare."


@pytest.fixture
def regulation(world, db):
    """One searchable excerpt in the organization's regulations."""
    from app.models import KBChunk
    db.add(KBChunk(knowledge_source_id=world.source_id, org_id=world.org_id, chunk_index=0,
                   chunk_text=RULE, embedding=[0.1] * 768))
    db.commit()


def fact_id(prompt, containing):
    return re.search(rf"\[(E\d+)\][^\n]*{re.escape(containing)}", prompt).group(1)


def narrow_door(prompt, schema):
    """What a careful model would answer: one supported finding, one it made up."""
    door = fact_id(prompt, "Door U2")
    return {
        "findings": [
            {"severity": "critical", "title": "Door U2 is narrower than one escape flow",
             "description": "Door U2 is 0.70 m wide; an escape door needs at least 0.80 m.",
             "evidence_ids": [door], "regulation_id": "R1",
             "regulation_quote": "Latimea libera a usilor de evacuare este de cel putin 0,80 m",
             "recommendation": "Widen door U2 to at least 0.80 m clear."},
            {"severity": "critical", "title": "Stair too steep",
             "description": "The stair does not meet the slope limit.",
             "evidence_ids": [door], "regulation_id": "R1",
             "regulation_quote": "Panta scarilor de evacuare nu depaseste 35 de grade",     # not in the excerpt
             "recommendation": "Redesign the stair."},
        ],
        "not_assessed": [{"topic": "Door swing direction", "reason": "The drawing does not say which way doors open."}],
    }


def analyse(world, outside, answer=None, **body):
    outside.answer = answer
    started = world.owner.post("/api/v1/analysis/start", json={"submission_id": world.submission_id,
                                                               "check_types": ["fire_safety"], **body})
    assert started.status_code == 200, started.text
    result = outside.run("run_compliance_analysis")[0]
    runs = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/runs").json()
    run = next(r for r in runs if r["id"] == result["analysis_run_id"])
    findings = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings",
                               params={"analysis_run_id": run["id"]}).json()
    return run, findings


def test_an_uploaded_drawing_is_read_and_listed(world):
    files = world.owner.get("/api/v1/files", params={"submission_id": world.submission_id})
    assert files.status_code == 200 and "plan-parter.dxf" in files.text
    status = world.owner.get(f"/api/v1/submissions/{world.submission_id}/processing-status")
    assert status.status_code == 200
    download = world.owner.get(f"/api/v1/files/{world.file_id}/download")
    assert download.status_code == 200 and b"SECTION" in download.content      # the same DXF came back

    shown = world.owner.get("/api/v1/drawings", params={"submission_id": world.submission_id}).json()
    assert shown["file_id"] == world.file_id and shown["aspect"] and shown["reason"] is None
    image = world.owner.get(f"/api/v1/drawings/{world.file_id}/image")
    assert image.status_code == 200 and image.headers["content-type"].startswith("image/svg")
    assert image.text.lstrip().startswith("<") and "<svg" in image.text[:400]


def db_scan(file_id):
    from app.core.database import SessionLocal
    from app.models import File
    with SessionLocal() as db:
        return db.get(File, file_id).scan_status


def test_an_upload_must_be_a_file_the_product_reads(world, outside):
    target = {"submission_id": world.submission_id}
    stored = len(outside.bucket.objects)
    for name in ("run.exe", "page.html", "script.dxf.sh", "noextension"):
        bad = world.owner.post("/api/v1/files/upload", files={"file": (name, b"MZ", "application/dxf")}, data=target)
        assert bad.status_code == 415, f"{name}: {bad.status_code}"
    assert len(outside.bucket.objects) == stored                    # nothing refused was kept
    real = {"Plan.DWG": b"AC1027\0\0\0", "notes.pdf": b"%PDF-1.7\n", "memoriu.docx": b"PK\x03\x04rest"}
    for name, content in real.items():
        kept = world.owner.post("/api/v1/files/upload", files={"file": (name, content, "application/octet-stream")}, data=target)
        assert kept.status_code == 200, name
        assert db_scan(kept.json()["id"]) == "not_scanned"          # no scanner is configured here
    # a name cannot climb out of the organization's folder in storage
    sneaky = world.owner.post("/api/v1/files/upload", files={"file": ("../../x.dxf", b"0\nSECTION\n", "application/dxf")}, data=target)
    assert sneaky.status_code == 200 and sneaky.json()["filename"] == "x.dxf"
    assert all(key.startswith(f"orgs/{world.org_id}/uploads/") and ".." not in key for key in outside.bucket.objects)


def test_an_upload_over_the_size_limit_is_refused(world, outside, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 10)
    stored = len(outside.bucket.objects)
    big = world.owner.post("/api/v1/files/upload", files={"file": ("a.dxf", b"0" * 11, "application/dxf")},
                           data={"submission_id": world.submission_id})
    assert big.status_code == 413
    assert len(outside.bucket.objects) == stored


def test_the_accessibility_check_runs_its_rules_on_the_drawing(world, outside, regulation):
    run, findings = analyse(world, outside, check_types=["accessibility"])
    assert run["status"] == "completed"
    access = run["coverage"]["accessibility"]
    assert access["status"] == "assessed" and access["method"] == "rules"
    assert access["rulebooks"][0]["id"] == "ro-access-np051" and "door_sizes" in access["checks_performed"]
    # this organization has no accessibility regulation, so the model part has nothing to quote and says so
    assert access["model_pass"]["status"] == "not_assessed" and access["model_pass"]["action"] == "add_regulation"
    (narrow,) = [f for f in findings if f["category"] == "accessibility"]
    assert narrow["title"] == "Doors narrower than 0.80 m: U2 (0.70 m)" and narrow["severity"] == "warning"
    rule = narrow["metadata"]["rule"]
    assert rule["id"] == "RO-ACC-100" and rule["citation"]["clause"] == "V.4.1. (1)"


def test_an_analysis_keeps_what_the_regulation_supports_and_drops_the_rest(world, outside, regulation):
    run, findings = analyse(world, outside, narrow_door)
    assert run["status"] == "completed"
    coverage = run["coverage"]["fire_safety"]
    assert coverage["status"] == "assessed" and coverage["method"] == "rules_and_model"
    assert coverage["model"] == "test-model" and coverage["usage"]["calls"] == 1
    assert coverage["rule_findings"] >= 1 and coverage["model_findings"] == 1
    assert coverage["rulebooks"][0]["id"] == "ro-fire-p118"
    assert len(coverage["discarded"]) == 1                              # the made-up quote was caught
    assert coverage["not_assessed"][0]["topic"] == "Door swing direction"

    titles = [f["title"] for f in findings]
    assert "Door U2 is narrower than one escape flow" in titles
    assert "Stair too steep" not in titles
    assert run["findings_count"] == len(findings)
    door = next(f for f in findings if f["title"].startswith("Door U2"))
    assert door["severity"] == "critical" and door["status"] == "pending"
    assert "0,80 m" in str(door["metadata"])                            # the quoted regulation text is stored
    assert any(f["metadata"].get("rule", {}).get("id", "").startswith("RO-FIRE-") for f in findings)

    # the model was shown facts and excerpts, never the file or the account
    prompt = outside.prompts[-1]["prompt"]
    assert "Door U2: width 0.70 m" in prompt and RULE in prompt
    assert world.owner.email not in prompt and "Atelier Alfa" not in prompt


def test_a_model_that_is_down_never_looks_like_a_clean_result(world, outside, regulation):
    run, findings = analyse(world, outside, answer=None)
    coverage = run["coverage"]["fire_safety"]
    assert run["status"] == "completed"
    assert coverage["status"] == "assessed" and coverage["findings"] >= 1                 # the rules still ran
    assert len(findings) == coverage["findings"]
    assert coverage["model_pass"] == {"status": "failed", "reason": "No model in tests"}   # and the gap is on record


def test_without_regulations_the_check_says_so(world, outside):
    run, findings = analyse(world, outside, narrow_door)
    coverage = run["coverage"]["fire_safety"]
    assert not outside.prompts                              # nothing to hold the drawing against: the model is not asked
    assert "knowledge base has no regulations" in str(coverage)
    assert all(f["metadata"].get("rule") for f in findings)


def test_findings_are_pinned_on_the_drawing(world, outside, regulation):
    run, findings = analyse(world, outside, narrow_door)
    shown = world.owner.get("/api/v1/drawings", params={"submission_id": world.submission_id,
                                                        "analysis_run_id": run["id"]}).json()
    pinned = {pin["finding_id"]: pin for pin in shown["pins"]}
    door = next(f for f in findings if f["title"].startswith("Door U2"))
    assert door["id"] in pinned, f"the door finding has no pin: {shown['pins']}"
    for pin in pinned.values():
        assert pin["points"] and all(0 <= u <= 1 and 0 <= v <= 1 for u, v in pin["points"])


def test_reviewing_a_finding_needs_a_reviewer_and_is_recorded(world, outside, regulation, member, upgrade, db):
    from app.models import FindingFeedback
    upgrade(world.owner)
    run, findings = analyse(world, outside, narrow_door)
    door = next(f for f in findings if f["title"].startswith("Door U2"))
    contributor, reviewer = member(world.owner, "contributor"), member(world.owner, "reviewer")

    assert contributor.put(f"/api/v1/feedback/findings/{door['id']}/status", json={"status": "accepted"}).status_code == 403
    done = reviewer.put(f"/api/v1/feedback/findings/{door['id']}/status",
                        json={"status": "accepted", "comment": "Confirmed on site."})
    assert done.status_code == 200, done.text
    again = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings",
                            params={"analysis_run_id": run["id"], "status": "accepted"}).json()
    assert [f["id"] for f in again] == [door["id"]]
    record = db.query(FindingFeedback).filter(FindingFeedback.finding_id == door["id"]).all()
    assert len(record) == 1 and record[0].notes == "Confirmed on site."     # who decided what stays on record
    # "modified" must say what the statement becomes
    assert reviewer.put(f"/api/v1/feedback/findings/{door['id']}/status", json={"status": "modified"}).status_code in (400, 422)
    summary = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings/summary").json()
    assert summary["by_status"].get("accepted") == 1


def test_the_report_is_a_pdf_of_a_finished_run(world, outside, regulation, db):
    pytest.importorskip("reportlab")
    from app.models import AnalysisRun
    run, _ = analyse(world, outside, narrow_door)
    report = world.owner.post("/api/v1/reports/generate", json={"analysis_run_id": run["id"], "async_generation": False})
    assert report.status_code == 200, report.text[:300]
    assert report.headers["content-type"] == "application/pdf" and report.content[:5] == b"%PDF-"
    assert len(report.content) > 2000
    assert "Faza_DTAC" in report.headers["content-disposition"]

    db.query(AnalysisRun).filter(AnalysisRun.id == run["id"]).update({"status": "running"})
    db.commit()
    unfinished = world.owner.post("/api/v1/reports/generate", json={"analysis_run_id": run["id"], "async_generation": False})
    assert unfinished.status_code in (400, 409)


def test_deleting_keeps_the_record_but_hides_it(world, outside, regulation, member, upgrade, db):
    from app.models import AnalysisRun, File, Project, Submission
    upgrade(world.owner)
    run, _ = analyse(world, outside, narrow_door)
    contributor = member(world.owner, "contributor")

    assert contributor.delete(f"/api/v1/analysis/runs/{run['id']}").status_code == 403
    assert world.owner.delete(f"/api/v1/analysis/runs/{run['id']}").status_code in (200, 204)
    assert db.query(AnalysisRun).filter(AnalysisRun.id == run["id"]).count() == 0

    assert contributor.delete(f"/api/v1/files/{world.file_id}").status_code in (200, 204)   # part of editing a submission
    assert "plan-parter.dxf" not in world.owner.get("/api/v1/files", params={"submission_id": world.submission_id}).text
    assert world.owner.get(f"/api/v1/files/{world.file_id}/download").status_code == 404
    db.expire_all()
    assert db.query(File).filter(File.id == world.file_id).one().is_deleted is True

    assert world.owner.delete(f"/api/v1/submissions/{world.submission_id}").status_code in (200, 204)
    assert world.owner.get(f"/api/v1/submissions/{world.submission_id}").status_code == 404
    assert world.owner.delete(f"/api/v1/projects/{world.project_id}").status_code in (200, 204)
    assert "Bloc A" not in world.owner.get("/api/v1/projects").text
    db.expire_all()
    assert db.query(Project).filter(Project.id == world.project_id).one().is_deleted is True
    # a submission is kept too, with its files: what was analysed stays answerable
    assert db.query(Submission).filter(Submission.id == world.submission_id).one().is_deleted is True
    assert db.query(File).filter(File.id == world.file_id).one().is_deleted is True


def test_a_deleted_drawing_is_not_analysed(world, outside, regulation):
    assert world.owner.delete(f"/api/v1/files/{world.file_id}").status_code in (200, 204)
    run, findings = analyse(world, outside, narrow_door)
    assert not outside.prompts, "facts from a deleted drawing were sent to the model"
    assert findings == [], f"findings were raised without a drawing: {[f['title'] for f in findings]}"
    coverage = run["coverage"]["fire_safety"]
    assert coverage["status"] == "not_assessed" and "No drawing" in coverage["reason"]


def test_the_declared_details_are_saved_and_used(world, outside, regulation):
    saved = world.owner.put(f"/api/v1/submissions/{world.submission_id}",
                            json={"declared": {"building_use": "birouri", "occupants_floor": 40}})
    assert saved.status_code == 200, saved.text
    assert world.owner.get(f"/api/v1/submissions/{world.submission_id}").json()["declared"]["occupants_floor"] == 40
    analyse(world, outside, narrow_door)
    assert re.search(r"\[E\d+\][^\n]*40", outside.prompts[-1]["prompt"])       # it reaches the model as a fact
    # an unknown field is refused, not silently dropped
    assert world.owner.put(f"/api/v1/submissions/{world.submission_id}",
                           json={"declared": {"occupants": 40}}).status_code == 422


def test_the_rule_library_is_readable_by_every_member(world, member):
    viewer = member(world.owner, "viewer")
    library = viewer.get("/api/v1/rules")
    assert library.status_code == 200
    assert "RO-FIRE-001" in library.text and "ro-fire-p118" in library.text
