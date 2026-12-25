"""
The report: what a person hands in. It says how the review ended, what was
checked, where the findings are, and what the reviewer decided on each.
"""
import pytest

fitz = pytest.importorskip("fitz")
pytest.importorskip("reportlab")
pytest.importorskip("app.services.report")

REVIEW = "/api/v1/feedback/runs/{}/review"


def report_text(account, run_id, **params):
    response = account.get(f"/api/v1/reports/{run_id}/download", params=params)
    assert response.status_code == 200, response.text[:300]
    assert response.content[:5] == b"%PDF-"
    pages = fitz.open(stream=response.content, filetype="pdf")
    return " ".join("".join(page.get_text() for page in pages).split()), response, len(pages)


def decide(account, finding_id, action, **more):
    return account.post("/api/v1/feedback/feedback", json={"finding_id": finding_id, "action": action, **more})


def other_finding(world):
    found = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings").json()
    return next(f["id"] for f in found if f["id"] != world.finding_id)


def test_a_report_taken_before_the_review_ends_is_marked_as_a_draft(world):
    text, response, pages = report_text(world.owner, world.run_id)
    assert "attachment" in response.headers["content-disposition"]
    for expected in ("Building Compliance Report", "Atelier Alfa", "Bloc A", "Faza DTAC",
                     "Review not complete", "DRAFT: the review is not complete",
                     "0 confirmed · 0 dismissed · 0 waiting for information · 2 not decided",
                     "What was checked", "Fire safety", "Checked",
                     "1. Escape door U2 is narrower than one flow unit", "Rule RO-FIRE-110, version 1",
                     "Reviewer decision: Not decided", "What this report is", "Date and signature",
                     f"Page 1 of {pages}"):
        assert expected in text, expected
    assert "Review outcome" not in text


def test_a_completed_review_is_stated_first_with_each_decision_and_what_was_said(world, member):
    reviewer, contributor = member(world.owner, "reviewer"), member(world.owner, "contributor")
    decide(reviewer, world.finding_id, "accept", notes="Measured on the plan: 0.70 m.")
    decide(reviewer, other_finding(world), "reject", notes="Ratings are <fine> here.")
    contributor.post(f"/api/v1/feedback/findings/{world.finding_id}/comments", json={"text": "We will widen it."})
    reviewer.post(REVIEW.format(world.run_id), json={"outcome": "changes_requested", "note": "Widen door U2."})

    text, _, _ = report_text(world.owner, world.run_id)
    for expected in ("Review outcome: changes needed", "Reviewed by Reviewer on", "Widen door U2.",
                     "1 confirmed · 1 dismissed · 0 waiting for information · 0 not decided",
                     "Reviewer decision: Confirmed by Reviewer on", "Measured on the plan: 0.70 m.",
                     "Contributor", "We will widen it.",
                     "Dismissed by the reviewer (1)", "Ratings are <fine> here.", "Reviewer: Reviewer"):
        assert expected in text, expected
    assert "DRAFT" not in text and "Review not complete" not in text
    # the dismissed finding is kept for the record, after the ones that stand
    assert text.index("Dismissed by the reviewer (1)") > text.index("1. Escape door U2")
    assert text.index("2. Fire resistance ratings on the plan") > text.index("Dismissed by the reviewer (1)")

    listed = world.owner.get("/api/v1/reports").json()
    assert next(r for r in listed if r["id"] == world.run_id)["review_outcome"] == "changes_requested"
    reviewer.delete(REVIEW.format(world.run_id))
    assert "DRAFT" in report_text(world.owner, world.run_id)[0]
    assert world.owner.get("/api/v1/reports").json()[0]["review_outcome"] is None


def test_the_plan_is_in_the_report_with_the_findings_marked_on_it(world):
    pytest.importorskip("ezdxf")
    text, response, _ = report_text(world.owner, world.run_id)
    assert "Findings on the plan" in text and "The numbers are those of the findings below." in text
    without, smaller, _ = report_text(world.owner, world.run_id, page_size="letter")
    pages = fitz.open(stream=response.content, filetype="pdf")
    assert any(page.get_images() for page in pages)                       # the drawing itself
    letter = fitz.open(stream=smaller.content, filetype="pdf")
    assert round(pages[0].rect.width) == 595 and round(letter[0].rect.width) == 612      # A4 unless letter is asked for


def test_a_report_shown_on_screen_is_served_inline_and_recorded_as_viewed(world, db):
    from app.models import AuditLog
    _, response, _ = report_text(world.owner, world.run_id, inline="true")
    assert response.headers["content-disposition"].startswith("inline;")
    assert response.headers["content-type"] == "application/pdf"
    report_text(world.owner, world.run_id)
    how = [r.details["how"] for r in db.query(AuditLog).filter(AuditLog.action == "report.generated")
           .order_by(AuditLog.created_at).all()]
    assert how == ["viewed", "downloaded"]


def test_a_check_that_was_not_made_is_named_with_its_reason(world, db):
    from sqlalchemy.orm.attributes import flag_modified
    from app.models import AnalysisRun
    run = db.query(AnalysisRun).filter(AnalysisRun.id == world.run_id).one()
    run.config = {**run.config, "coverage": {
        **run.config["coverage"],
        "accessibility": {"status": "not_assessed", "findings": 0,
                          "reason": "The knowledge base has no regulations for this topic."},
        "fire_safety": {**run.config["coverage"]["fire_safety"], "method": "rules_and_model",
                        "not_assessed": [{"topic": "Stair width", "reason": "No stair is dimensioned."}]},
    }}
    flag_modified(run, "config")
    db.commit()
    text, _, _ = report_text(world.owner, world.run_id)
    for expected in ("Accessibility", "Not checked", "The knowledge base has no regulations for this topic.",
                     "Fixed rules, then a language model",
                     "Could not be judged from the drawings", "Stair width: No stair is dimensioned."):
        assert expected in text, expected


def test_the_plans_colours_are_written_on_its_shapes():
    from app.services.report import _inline_styles
    svg = ('<svg><def><style>.C1 {stroke: none; stroke-width: none; fill: #ffffff; fill-opacity: 1.000;}</style>'
           '<style>.C12 {stroke: #cf2942; stroke-width: 310; fill: none;}</style></def>'
           '<path class="C1" d="M0 0"/><path class="C12" d="M1 1"/><path class="C9" d="M2 2"/></svg>')
    out = _inline_styles(svg)
    assert '<path stroke="none" fill="#ffffff" fill-opacity="1.000" d="M0 0"/>' in out
    assert '<path stroke="#cf2942" stroke-width="310" fill="none" d="M1 1"/>' in out
    assert 'class="C9"' in out                         # a class the sheet does not define is left alone
    assert _inline_styles("<svg><path d='M0 0'/></svg>") == "<svg><path d='M0 0'/></svg>"


def test_another_organization_cannot_take_the_report(world, signup):
    stranger = signup("Atelier Beta")
    assert stranger.get(f"/api/v1/reports/{world.run_id}/download").status_code == 404
    assert stranger.get(f"/api/v1/reports/{world.run_id}/download", params={"inline": "true"}).status_code == 404
