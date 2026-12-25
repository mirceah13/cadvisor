"""
The sample project: one click gives a new organization a drawing that reads,
building details that are declared, and rule findings worth reviewing.
"""
import pytest

pytest.importorskip("ezdxf")


def make(account, language=None):
    headers = {**account.headers, **({"Accept-Language": language} if language else {})}
    return account.client.post("/api/v1/projects/sample", headers=headers)


def test_one_click_gives_a_project_a_submission_and_a_drawing_that_reads(signup, outside, db):
    from app.models import File
    owner = signup("Atelier Nou")
    made = make(owner)
    assert made.status_code == 201 and made.json()["created"] is True
    project_id, submission_id = made.json()["project_id"], made.json()["submission_id"]

    assert owner.get(f"/api/v1/projects/{project_id}").json()["name"] == "Sample project: small office"
    submission = owner.get(f"/api/v1/submissions/{submission_id}").json()
    assert submission["name"] == "Ground floor plan" and submission["files_count"] == 1
    assert submission["declared"] == {"building_use": "Birouri", "occupants_floor": 60, "exits_floor": 1,
                                      "escape_doors": "U1, U2"}

    outside.run("process_cad_file")
    file = db.query(File).filter(File.submission_id == submission_id).one()
    assert file.filename == "plan-parter-birouri.dxf" and file.scan_status not in ("failed", "error")
    assert "U2" in str(file.parsed_metadata)

    # the checklist has moved on to running the analysis
    steps = owner.get("/api/v1/dashboard/onboarding").json()
    assert steps["next"] in ("regulation", "analysis") and steps["submission_id"] == submission_id


def test_the_sample_yields_the_findings_it_promises(signup, outside):
    """The narrow, low escape door and the single exit are reported by rules, with no model involved."""
    owner = signup("Atelier Nou")
    submission_id = make(owner).json()["submission_id"]
    outside.run("process_cad_file")
    started = owner.post("/api/v1/analysis/start", json={"submission_id": submission_id, "check_types": ["fire_safety"]})
    assert started.status_code == 200, started.text
    outside.run("run_compliance_analysis")
    found = owner.get(f"/api/v1/analysis/submissions/{submission_id}/findings").json()
    rules = {(f["metadata"].get("rule") or {}).get("id") for f in found}
    assert {"RO-FIRE-110", "RO-FIRE-111", "RO-FIRE-102"} <= rules, sorted(r for r in rules if r)


def test_asking_twice_gives_the_same_one_and_a_deleted_one_can_be_made_again(signup, outside):
    owner = signup("Atelier Nou")
    first = make(owner).json()
    again = make(owner)
    assert again.status_code == 200 and again.json() == {**first, "created": False}
    assert len(owner.get("/api/v1/projects").json()) == 1

    assert owner.delete(f"/api/v1/projects/{first['project_id']}").status_code in (200, 204)
    fresh = make(owner)
    assert fresh.status_code == 201 and fresh.json()["project_id"] != first["project_id"]


def test_it_is_written_in_the_readers_language(signup, outside):
    owner = signup("Atelier Nou")
    made = make(owner, "ro").json()
    assert owner.get(f"/api/v1/projects/{made['project_id']}").json()["name"] == "Proiect exemplu: birouri mici"
    assert owner.get(f"/api/v1/submissions/{made['submission_id']}").json()["name"] == "Plan parter"


def test_a_viewer_cannot_make_one_and_each_organization_gets_its_own(signup, member, outside):
    owner, other = signup("Atelier Nou"), signup("Atelier Beta")
    assert make(member(owner, "viewer")).status_code == 403
    mine, theirs = make(owner).json(), make(other).json()
    assert mine["project_id"] != theirs["project_id"]
    assert other.get(f"/api/v1/projects/{mine['project_id']}").status_code == 404


def test_the_committed_drawing_is_the_one_the_plan_describes():
    """app/sample/plan-parter.dxf is built by scripts/build_sample.py; this fails if the two drift apart."""
    import ezdxf
    from app import sample
    doc = ezdxf.readfile(str(sample.DRAWING))
    texts = {e.text for e in doc.modelspace().query("MTEXT")}
    assert set(sample.PLAN["texts"]) <= texts
    blocks = [b.name for b in doc.blocks]
    assert sum(n.startswith("D Marker") for n in blocks) == len(sample.PLAN["doors"])
    assert {layer.dxf.name for layer in doc.layers} >= set(sample.PLAN["layers"])
